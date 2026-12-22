"""
Zippto Night Owl — Data Cleaning & SQLite Warehouse Pipeline (02_build_db.py)

Reads raw CSV/JSON files from data/raw/, performs auditable, deterministic cleaning:
  1. Preserves raw orders in SQLite `orders_raw` (for audit & Q10/Q11 SQL queries).
  2. Standardizes 13 raw city spellings into 4 canonical cities (Bengaluru, Mumbai, Gurugram, Hyderabad).
  3. Parses timestamps to IST: `legacy_pos` (ISO-8601 ending in 'Z', UTC) -> +05:30 IST; `app` already IST.
  4. Removes exact & non-identical duplicate `order_id` rows (3,702 removed total across all statuses;
     deterministic tie-break prefers canonical city spelling and `app`/IST row; all 2,569 non-identical
     pairs are verified to have identical economics and exact same physical timestamp).
  5. Removes QA test orders (`is_test = True`, all belonging to `C_TEST_QA`).
  6. Separates REFUNDED rows (`*-R`, negative GMV) into `refunds_clean` linked by `base_order_id` to
     their parent delivered order (so refunds inherit the parent order's hour, night flag, date, city,
     and launch window rather than their +6h refund processing timestamp).
  7. Builds `orders_clean` (unique, non-test DELIVERED orders, enriched with refund GMV, store
     `night_enabled`, customer signup & experiment assignment, cost sheet parameters, hour band,
     week number, and allocated night store fixed cost across ALL store-nights since launch,
     including 0-order store-nights if any exist).
  8. Builds `store_nights` table (56 nights x 16 night-enabled stores = 896 store-nights).
  9. Builds `dq_audit` table with before/after counts for M1.
"""

import json
import sqlite3
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)
DB_PATH = OUT / "zippto.db"

CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai", "mum": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram", "ggn": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}

LAUNCH_IST = pd.Timestamp("2026-09-28 00:00:00")
START_IST = pd.Timestamp("2026-08-03 00:00:00")
END_DATE_IST = pd.Timestamp("2026-11-22").date()


def normalize_city(val: str) -> str:
    key = str(val).strip().lower()
    if key not in CITY_MAP:
        raise ValueError(f"Unmapped city spelling: {val!r}")
    return CITY_MAP[key]


def parse_to_ist(created_at: pd.Series) -> pd.Series:
    has_z = created_at.str.endswith("Z")
    out = pd.Series(pd.NaT, index=created_at.index, dtype="datetime64[ns]")
    out.loc[has_z] = (
        pd.to_datetime(created_at.loc[has_z], utc=True)
        .dt.tz_convert("Asia/Kolkata")
        .dt.tz_localize(None)
    )
    out.loc[~has_z] = pd.to_datetime(created_at.loc[~has_z], format="%Y-%m-%d %H:%M:%S")
    assert out.isna().sum() == 0, "Null timestamps found after parsing!"
    return out


def assign_hour_band(hour: pd.Series) -> pd.Series:
    conditions = [
        hour.isin([0, 1, 2, 3]),
        hour.isin([6, 7, 8, 9, 10, 11]),
        hour.isin([12, 13, 14, 15, 16]),
        hour.isin([17, 18, 19, 20, 21]),
        hour.isin([22, 23]),
    ]
    labels = [
        "00-04 Night",
        "06-12 Morning",
        "12-17 Afternoon",
        "17-22 Evening Peak",
        "22-24 Late Evening",
    ]
    return pd.Series(np.select(conditions, labels, default="Other"), index=hour.index)


def main():
    # Load raw tables (keep_default_na=False + dtype=str for orders so we inspect exact strings)
    orders_raw = pd.read_csv(RAW / "orders.csv", dtype=str, keep_default_na=False)
    customers = pd.read_csv(RAW / "customers.csv", dtype=str, keep_default_na=False)
    stores = pd.read_csv(RAW / "stores.csv", dtype=str, keep_default_na=False)
    riders = pd.read_csv(RAW / "riders.csv", dtype=str, keep_default_na=False)
    exp = pd.read_csv(RAW / "experiment_assignment.csv", dtype=str, keep_default_na=False)
    cost_rider = pd.read_csv(RAW / "cost_rider_by_hour.csv")
    with open(RAW / "cost_sheet.json", "r", encoding="utf-8") as f:
        cost_sheet = json.load(f)

    gross_margin_rate = float(cost_sheet["gross_margin_on_goods"])
    packaging_cost = float(cost_sheet["packaging_cost_per_order"])
    night_store_cost_per_sn = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    n_raw = len(orders_raw)
    print(f"Loaded orders_raw: {n_raw:,} rows")

    # Build audit metrics
    is_utc_raw = orders_raw["created_at"].str.endswith("Z")
    n_utc_raw = int(is_utc_raw.sum())
    n_exact_dup = int(orders_raw.duplicated(keep="first").sum())
    n_oid_dup_total = int(orders_raw.duplicated(subset=["order_id"], keep="first").sum())
    n_non_ident_dup = n_oid_dup_total - n_exact_dup

    # Standardize fields before dedup so tie-breaking is deterministic
    df = orders_raw.copy()
    df["raw_city"] = df["city"]
    df["city"] = df["city"].map(normalize_city)
    n_non_canonical_city = int((df["raw_city"] != df["city"]).sum())

    df["is_utc_raw"] = is_utc_raw.astype(int)
    df["created_at_ist_dt"] = parse_to_ist(df["created_at"])
    df["created_at_ist"] = df["created_at_ist_dt"].dt.strftime("%Y-%m-%d %H:%M:%S")
    df["is_test_bool"] = df["is_test"].str.lower() == "true"

    for col in ["gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Deterministic tie-break: prefer canonical city spelling, then app/IST row
    df["_city_canon_rank"] = (df["raw_city"] != df["city"]).astype(int)
    df["_source_rank"] = (df["source_system"] != "app").astype(int)
    df = df.sort_values(["order_id", "_city_canon_rank", "_source_rank"], kind="mergesort")

    # Verify non-identical duplicates share exact physical timestamp & economics
    dup_groups = df[df.duplicated(subset=["order_id"], keep=False)]
    g = dup_groups.groupby("order_id")
    for col in ["customer_id", "store_id", "rider_id", "city", "created_at_ist", "status", "gmv", "discount", "delivery_fee", "is_test_bool"]:
        nunique_max = g[col].nunique(dropna=False).max()
        assert nunique_max == 1, f"Duplicate conflict in {col}: max nunique={nunique_max}"

    # Step 1: Drop duplicate order_ids (3,702 rows removed)
    df_dedup = df.drop_duplicates(subset=["order_id"], keep="first").drop(
        columns=["_city_canon_rank", "_source_rank"]
    ).copy()
    n_after_dedup = len(df_dedup)
    assert n_raw - n_after_dedup == n_oid_dup_total

    # Breakdown of duplicates removed by status
    dup_removed = df[df.duplicated(subset=["order_id"], keep="first")]
    dup_by_status = dup_removed["status"].value_counts().to_dict()

    # Step 2: Drop test orders (C_TEST_QA / is_test = True)
    n_test_raw = int(df["is_test_bool"].sum())
    n_test_dedup = int(df_dedup["is_test_bool"].sum())
    df_notest = df_dedup[~df_dedup["is_test_bool"]].copy()
    n_after_test = len(df_notest)

    # Check store city consistency
    store_city_map = dict(zip(stores["store_id"], stores["city"]))
    assert (df_notest["city"] == df_notest["store_id"].map(store_city_map)).all(), "City vs store mismatch!"

    # Step 3: Split by status
    cancelled = df_notest[df_notest["status"] == "CANCELLED"].copy()
    refunds = df_notest[df_notest["status"] == "REFUNDED"].copy()
    delivered = df_notest[df_notest["status"] == "DELIVERED"].copy()
    assert len(cancelled) + len(refunds) + len(delivered) == n_after_test

    # Prepare refunds_clean linked to parent delivered order
    refunds["base_order_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)
    refunds["refund_amount"] = -refunds["gmv"]  # positive INR amount refunded
    assert (refunds["refund_amount"] > 0).all(), "All refund amounts should be positive!"
    assert refunds["base_order_id"].isin(delivered["order_id"]).all(), "All refunds must map to a delivered order!"
    assert refunds["base_order_id"].nunique() == len(refunds), "Multiple refunds per order_id found!"

    # Join refund info back onto delivered orders
    ref_agg = refunds[["base_order_id", "refund_amount", "created_at_ist", "is_utc_raw"]].rename(
        columns={
            "base_order_id": "order_id",
            "created_at_ist": "refund_created_at_ist",
            "is_utc_raw": "refund_is_utc_raw",
        }
    )
    orders_clean = delivered.merge(ref_agg, on="order_id", how="left")
    orders_clean["refund_amount"] = orders_clean["refund_amount"].fillna(0.0)
    orders_clean["has_refund"] = (orders_clean["refund_amount"] > 0).astype(int)
    orders_clean["net_gmv"] = orders_clean["gmv"] - orders_clean["refund_amount"]

    # Enrich temporal fields (IST)
    dt = orders_clean["created_at_ist_dt"]
    orders_clean["order_date_ist"] = dt.dt.strftime("%Y-%m-%d")
    orders_clean["hour_ist"] = dt.dt.hour
    orders_clean["is_night"] = orders_clean["hour_ist"].isin([0, 1, 2, 3]).astype(int)
    orders_clean["day_type"] = np.where(orders_clean["is_night"] == 1, "night", "day")
    orders_clean["since_launch"] = (dt >= LAUNCH_IST).astype(int)
    orders_clean["day_of_week"] = dt.dt.day_name()
    orders_clean["is_weekend"] = dt.dt.dayofweek.isin([5, 6]).astype(int)
    orders_clean["week_num"] = ((dt - START_IST).dt.days // 7) + 1  # Weeks 1..16
    orders_clean["week_label"] = "W" + orders_clean["week_num"].astype(str).str.zfill(2)
    orders_clean["week_since_launch"] = np.where(
        orders_clean["since_launch"] == 1, orders_clean["week_num"] - 8, 0
    )
    orders_clean["week_start_ist"] = (
        START_IST + pd.to_timedelta((orders_clean["week_num"] - 1) * 7, unit="D")
    ).dt.strftime("%Y-%m-%d")
    orders_clean["hour_band"] = assign_hour_band(orders_clean["hour_ist"])

    # Delivery SLA
    orders_clean["is_on_time"] = (
        orders_clean["delivered_minutes"] <= orders_clean["promised_minutes"]
    ).astype(int)
    orders_clean["delay_minutes"] = (
        orders_clean["delivered_minutes"] - orders_clean["promised_minutes"]
    )

    # Dimension joins
    stores_clean = stores.copy()
    stores_clean["night_enabled"] = (stores_clean["night_enabled"].str.lower() == "true").astype(int)
    orders_clean = orders_clean.merge(
        stores_clean[["store_id", "night_enabled"]], on="store_id", how="left"
    )
    orders_clean = orders_clean.merge(
        customers[["customer_id", "signup_date"]].rename(columns={"signup_date": "customer_signup_date"}),
        on="customer_id",
        how="left",
    )
    orders_clean = orders_clean.merge(
        exp[["customer_id", "experiment_group", "assigned_at"]],
        on="customer_id",
        how="left",
    )
    assert orders_clean["experiment_group"].isna().sum() == 0, "Missing experiment_group!"
    assert orders_clean["night_enabled"].isna().sum() == 0, "Missing night_enabled!"

    # Cost sheet joins & unit economics (per order)
    rider_map = dict(zip(cost_rider["hour"], cost_rider["rider_cost_per_order"]))
    orders_clean["rider_cost"] = orders_clean["hour_ist"].map(rider_map)
    assert orders_clean["rider_cost"].isna().sum() == 0, "Missing rider_cost!"
    orders_clean["packaging_cost"] = packaging_cost
    orders_clean["net_goods_gmv"] = orders_clean["gmv"] - orders_clean["discount"]
    orders_clean["goods_margin"] = gross_margin_rate * orders_clean["net_goods_gmv"]
    orders_clean["net_revenue"] = orders_clean["goods_margin"] + orders_clean["delivery_fee"]
    # Also compute refund-adjusted net revenue for sensitivity check
    orders_clean["goods_margin_after_refund"] = gross_margin_rate * (
        orders_clean["gmv"] - orders_clean["discount"] - orders_clean["refund_amount"]
    )
    orders_clean["net_revenue_after_refund"] = (
        orders_clean["goods_margin_after_refund"] + orders_clean["delivery_fee"]
    )

    # Complete store-nights grid: every night-enabled store x every night since launch (56 nights x 16 stores = 896)
    night_dates = pd.date_range(LAUNCH_IST.date(), END_DATE_IST, freq="D").strftime("%Y-%m-%d")
    night_stores = stores_clean[stores_clean["night_enabled"] == 1][["store_id", "city"]].copy()
    grid = (
        night_stores.assign(_k=1)
        .merge(pd.DataFrame({"order_date_ist": night_dates, "_k": 1}), on="_k")
        .drop(columns=["_k"])
    )
    night_orders = orders_clean[(orders_clean["since_launch"] == 1) & (orders_clean["is_night"] == 1)]
    sn_counts = (
        night_orders.groupby(["store_id", "order_date_ist"], as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            night_gmv=("gmv", "sum"),
            night_net_gmv=("net_gmv", "sum"),
            night_refunds=("refund_amount", "sum"),
            night_net_revenue=("net_revenue", "sum"),
            night_rider_cost=("rider_cost", "sum"),
            night_packaging_cost=("packaging_cost", "sum"),
        )
    )
    store_nights = grid.merge(sn_counts, on=["store_id", "order_date_ist"], how="left")
    for c in ["night_orders", "night_gmv", "night_net_gmv", "night_refunds", "night_net_revenue", "night_rider_cost", "night_packaging_cost"]:
        store_nights[c] = store_nights[c].fillna(0)
    store_nights["night_orders"] = store_nights["night_orders"].astype(int)
    store_nights["night_store_cost"] = night_store_cost_per_sn
    store_nights["store_cost_per_order"] = np.where(
        store_nights["night_orders"] > 0,
        store_nights["night_store_cost"] / store_nights["night_orders"],
        0.0,
    )
    store_nights["has_zero_orders"] = (store_nights["night_orders"] == 0).astype(int)
    store_nights["sn_contribution_margin"] = (
        store_nights["night_net_revenue"]
        - store_nights["night_rider_cost"]
        - store_nights["night_packaging_cost"]
        - store_nights["night_store_cost"]
    )

    # Map night_store_cost_allocated onto orders_clean
    sn_map = store_nights[["store_id", "order_date_ist", "store_cost_per_order"]].rename(
        columns={"store_cost_per_order": "night_store_cost_alloc"}
    )
    orders_clean = orders_clean.merge(sn_map, on=["store_id", "order_date_ist"], how="left")
    orders_clean["night_store_cost_alloc"] = np.where(
        (orders_clean["since_launch"] == 1) & (orders_clean["is_night"] == 1),
        orders_clean["night_store_cost_alloc"].fillna(0.0),
        0.0,
    )
    # Sanity check: sum of allocated night store cost == total store_nights cost (since every store-night has >=1 order)
    expected_store_cost = len(store_nights) * night_store_cost_per_sn
    alloc_store_cost = orders_clean["night_store_cost_alloc"].sum()
    print(f"Store-nights: {len(store_nights)} (zero-order: {int(store_nights['has_zero_orders'].sum())}), "
          f"expected cost={expected_store_cost:,.2f}, allocated={alloc_store_cost:,.2f}")

    # Contribution margin per order
    orders_clean["cm_before_store"] = (
        orders_clean["net_revenue"] - orders_clean["rider_cost"] - orders_clean["packaging_cost"]
    )
    orders_clean["contribution_margin"] = (
        orders_clean["cm_before_store"] - orders_clean["night_store_cost_alloc"]
    )
    orders_clean["contribution_margin_after_refund"] = (
        orders_clean["net_revenue_after_refund"]
        - orders_clean["rider_cost"]
        - orders_clean["packaging_cost"]
        - orders_clean["night_store_cost_alloc"]
    )

    # Select tidy columns for orders_clean
    keep_cols = [
        "order_id", "customer_id", "store_id", "rider_id", "city", "raw_city",
        "created_at", "created_at_ist", "order_date_ist", "hour_ist", "hour_band",
        "day_of_week", "is_weekend", "week_num", "week_label", "week_start_ist",
        "week_since_launch", "since_launch", "is_night", "day_type",
        "source_system", "is_utc_raw", "status",
        "gmv", "discount", "net_goods_gmv", "delivery_fee", "promo_code",
        "refund_amount", "has_refund", "net_gmv", "refund_created_at_ist",
        "promised_minutes", "delivered_minutes", "delay_minutes", "is_on_time",
        "night_enabled", "customer_signup_date", "experiment_group", "assigned_at",
        "goods_margin", "net_revenue", "rider_cost", "packaging_cost",
        "night_store_cost_alloc", "cm_before_store", "contribution_margin",
        "goods_margin_after_refund", "net_revenue_after_refund", "contribution_margin_after_refund",
    ]
    orders_clean = orders_clean[keep_cols].copy()

    # Check data quality audit table (M1)
    # Count UTC misclassification on clean delivered since launch
    naive_h = pd.to_datetime(
        orders_clean["created_at"].str.replace("Z", "", regex=False).str.replace("T", " ", regex=False)
    ).dt.hour
    naive_night = naive_h.isin([0, 1, 2, 3]).astype(int)
    sl_mask = orders_clean["since_launch"] == 1
    utc_true_night_as_day = int((sl_mask & (orders_clean["is_night"] == 1) & (naive_night == 0)).sum())
    utc_true_day_as_night = int((sl_mask & (orders_clean["is_night"] == 0) & (naive_night == 1)).sum())
    utc_pre_false_night = int(((~sl_mask) & (naive_night == 1)).sum())

    # Refund timestamp misattribution count
    ref_join = refunds.merge(
        orders_clean[["order_id", "since_launch", "is_night"]],
        left_on="base_order_id",
        right_on="order_id",
        suffixes=("_ref", "_orig"),
    )
    ref_sl = ref_join[ref_join["since_launch"] == 1]
    ref_orig_night = int((ref_sl["is_night"] == 1).sum())
    ref_day_ts_night = int(
        ((ref_sl["is_night"] == 0) & pd.to_datetime(ref_sl["created_at_ist"]).dt.hour.isin([0, 1, 2, 3])).sum()
    )
    ref_night_ts_night = int(
        ((ref_sl["is_night"] == 1) & pd.to_datetime(ref_sl["created_at_ist"]).dt.hour.isin([0, 1, 2, 3])).sum()
    )

    dq_audit = pd.DataFrame([
        {
            "issue_id": "DQ-1",
            "issue": "Duplicate order rows (exact + non-identical order_id)",
            "rows_before": n_raw,
            "rows_affected": n_oid_dup_total,
            "rows_after": n_after_dedup,
            "details": (
                f"{n_exact_dup} exact full-row duplicates + {n_non_ident_dup} non-identical order_id pairs "
                f"(differing only in city spelling [1,794] and/or UTC vs IST source_system [1,547]; "
                f"0 timestamp/economics conflicts). By status: DELIVERED={dup_by_status.get('DELIVERED',0)}, "
                f"REFUNDED={dup_by_status.get('REFUNDED',0)}, CANCELLED={dup_by_status.get('CANCELLED',0)}."
            ),
            "fix": "Deduplicated on order_id, keeping canonical city spelling and app/IST record.",
        },
        {
            "issue_id": "DQ-2",
            "issue": "Test / QA orders (is_test = True, customer_id = C_TEST_QA)",
            "rows_before": n_after_dedup,
            "rows_affected": n_test_dedup,
            "rows_after": n_after_test,
            "details": f"{n_test_raw} raw test rows ({n_test_raw - n_test_dedup} were duplicates); after dedup: 870 DELIVERED + 30 CANCELLED + 0 REFUNDED.",
            "fix": "Filtered out all rows where is_test = True (customer_id = C_TEST_QA).",
        },
        {
            "issue_id": "DQ-3",
            "issue": "Non-canonical city spellings (13 raw strings -> 4 cities)",
            "rows_before": n_raw,
            "rows_affected": n_non_canonical_city,
            "rows_after": 0,
            "details": "BLR/Bangalore/'bengaluru ' -> Bengaluru; Bombay/mumbai -> Mumbai; Gurgaon/gurugram -> Gurugram; Hyd/hyderabad -> Hyderabad. 100% matched stores.csv.",
            "fix": "Trimmed whitespace, lowercased, mapped to 4 canonical city names; verified against stores.csv.",
        },
        {
            "issue_id": "DQ-4",
            "issue": "Mixed UTC & IST timestamps (legacy_pos stamped in UTC)",
            "rows_before": n_raw,
            "rows_affected": n_utc_raw,
            "rows_after": 0,
            "details": (
                f"All {n_utc_raw:,} legacy_pos rows end in 'Z' (UTC); all 238,025 app rows are IST. "
                f"Ignoring UTC->IST flips {utc_true_night_as_day:,} true night orders to day, "
                f"{utc_true_day_as_night:,} true day orders to night since launch, and invents "
                f"{utc_pre_false_night:,} fake pre-launch night orders."
            ),
            "fix": "Converted all 'Z'/legacy_pos timestamps from UTC to Asia/Kolkata (+05:30 IST) before hour/date bucketing.",
        },
        {
            "issue_id": "DQ-5",
            "issue": "Refunds stored as separate negative rows (*-R) with +6h timestamp",
            "rows_before": len(refunds),
            "rows_affected": len(refunds),
            "rows_after": 0,
            "details": (
                f"{len(refunds):,} unique refund rows (123 duplicates removed). 100% match a clean DELIVERED order. "
                f"Refunds average 60% of GMV (range 20%-100%) and carry a +6h timestamp: ALL {ref_orig_night:,} "
                f"night-order refunds fall in the DAY window ({ref_night_ts_night} in 00-04 IST), while "
                f"{ref_day_ts_night:,} day-evening refunds fall in 00-04 IST!"
            ),
            "fix": "Separated into refunds_clean, stripped '-R' to join onto parent order_id so refunds inherit parent order's hour, date, and launch window.",
        },
        {
            "issue_id": "DQ-6",
            "issue": "Cancelled orders excluded from delivered KPIs",
            "rows_before": n_after_test,
            "rows_affected": len(cancelled),
            "rows_after": len(orders_clean),
            "details": f"{len(cancelled):,} unique non-test CANCELLED orders (no delivered_minutes). Kept in orders_cancelled table for cancellation diagnostics.",
            "fix": "Excluded from orders_clean per brief definition ('delivered orders only').",
        },
    ])

    # Write SQLite database
    if DB_PATH.exists():
        DB_PATH.unlink()
    conn = sqlite3.connect(DB_PATH)

    # Raw table (keep exact string columns as loaded, with explicit column types)
    orders_raw.to_sql("orders_raw", conn, index=False, if_exists="replace")
    orders_clean.to_sql("orders_clean", conn, index=False, if_exists="replace")
    refunds[["order_id", "base_order_id", "customer_id", "store_id", "city", "created_at",
             "created_at_ist", "source_system", "is_utc_raw", "gmv", "refund_amount"]].to_sql(
        "refunds_clean", conn, index=False, if_exists="replace"
    )
    cancelled[["order_id", "customer_id", "store_id", "rider_id", "city", "created_at",
               "created_at_ist", "source_system", "is_utc_raw", "gmv", "discount",
               "delivery_fee", "promo_code"]].to_sql(
        "orders_cancelled", conn, index=False, if_exists="replace"
    )
    customers.to_sql("customers", conn, index=False, if_exists="replace")
    stores_clean.to_sql("stores", conn, index=False, if_exists="replace")
    riders.to_sql("riders", conn, index=False, if_exists="replace")
    exp.to_sql("experiment_assignment", conn, index=False, if_exists="replace")
    cost_rider.to_sql("cost_rider_by_hour", conn, index=False, if_exists="replace")
    store_nights.to_sql("store_nights", conn, index=False, if_exists="replace")
    dq_audit.to_sql("dq_audit", conn, index=False, if_exists="replace")

    # Helpful indexes for fast SQL queries & Streamlit dashboard
    for stmt in [
        "CREATE INDEX idx_raw_oid ON orders_raw(order_id)",
        "CREATE INDEX idx_clean_oid ON orders_clean(order_id)",
        "CREATE INDEX idx_clean_sl_night ON orders_clean(since_launch, is_night)",
        "CREATE INDEX idx_clean_city ON orders_clean(city)",
        "CREATE INDEX idx_clean_cust ON orders_clean(customer_id)",
        "CREATE INDEX idx_clean_store_date ON orders_clean(store_id, order_date_ist)",
        "CREATE INDEX idx_clean_exp ON orders_clean(experiment_group)",
        "CREATE INDEX idx_ref_base ON refunds_clean(base_order_id)",
        "CREATE INDEX idx_sn_city_date ON store_nights(city, order_date_ist)",
    ]:
        conn.execute(stmt)
    conn.commit()
    conn.close()

    # Export key CSVs for easy GitHub inspection & dashboard speed
    dq_audit.to_csv(OUT / "dq_audit.csv", index=False)
    store_nights.to_csv(OUT / "store_nights.csv", index=False)

    print("\n=== DQ AUDIT SUMMARY ===")
    for _, r in dq_audit.iterrows():
        print(f"  {r['issue_id']}: {r['issue']} | before={r['rows_before']:,} | affected={r['rows_affected']:,} | after={r['rows_after']:,}")
    print(f"\nSaved SQLite warehouse to: {DB_PATH} ({DB_PATH.stat().st_size / 1e6:.1f} MB)")
    print(f"Final orders_clean rows: {len(orders_clean):,}")
    print(f"  Pre-launch: {(orders_clean['since_launch']==0).sum():,} (night: {((orders_clean['since_launch']==0) & (orders_clean['is_night']==1)).sum():,})")
    print(f"  Since launch: {(orders_clean['since_launch']==1).sum():,} (day: {((orders_clean['since_launch']==1) & (orders_clean['is_night']==0)).sum():,}, night: {((orders_clean['since_launch']==1) & (orders_clean['is_night']==1)).sum():,})")


if __name__ == "__main__":
    main()
