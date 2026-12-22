import json
from pathlib import Path
import pandas as pd
import numpy as np

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"

orders = pd.read_csv(RAW / "orders.csv", keep_default_na=False)
customers = pd.read_csv(RAW / "customers.csv", keep_default_na=False)
stores = pd.read_csv(RAW / "stores.csv", keep_default_na=False)
riders = pd.read_csv(RAW / "riders.csv", keep_default_na=False)
exp = pd.read_csv(RAW / "experiment_assignment.csv", keep_default_na=False)

print("=== TABLE SHAPES ===")
for name, df in [("orders", orders), ("customers", customers), ("stores", stores), ("riders", riders), ("experiment", exp)]:
    print(f"{name}: {df.shape}")

print("\n=== ORDERS COLUMNS & EMPTY STRINGS ===")
for col in orders.columns:
    n_empty = (orders[col].astype(str).str.strip() == "").sum()
    print(f"  {col}: empty={n_empty}, nunique={orders[col].nunique()}")

print("\n=== DUPLICATES ===")
print("Exact full-row duplicates:", orders.duplicated(keep="first").sum())
print("Exact full-row duplicates (all occurrences):", orders.duplicated(keep=False).sum())
print("Duplicate order_id (keep='first'):", orders.duplicated(subset=["order_id"], keep="first").sum())
print("Duplicate order_id vs exact dup diff:", orders.duplicated(subset=["order_id"], keep="first").sum() - orders.duplicated(keep="first").sum())

dup_oid = orders[orders.duplicated(subset=["order_id"], keep=False)].sort_values("order_id")
if len(dup_oid) > 0:
    print("Duplicate order_id breakdown by status:")
    print(dup_oid["status"].value_counts())
    print("Duplicate order_id breakdown by is_test:")
    print(dup_oid["is_test"].value_counts())
    # Check if any dup order_id has non-identical rows (vectorized!)
    exact_dups = orders.duplicated(subset=list(orders.columns), keep="first").sum()
    oid_dups = orders.duplicated(subset=["order_id"], keep="first").sum()
    print(f"Vectorized exact_dups={exact_dups}, oid_dups={oid_dups}, diff(non-identical)={oid_dups - exact_dups}")
    if oid_dups > exact_dups:
        dedup_all = orders.drop_duplicates()
        diff_rows = dedup_all[dedup_all.duplicated(subset=["order_id"], keep=False)].sort_values("order_id")
        print(f"Total order_ids with non-identical duplicate rows: {diff_rows['order_id'].nunique()}")
        print(diff_rows.head(10).to_string())
    # Check dup counts distribution
    print("Duplicate multiplicity distribution (order_id):")
    print(dup_oid.groupby("order_id").size().value_counts().sort_index())

print("\n=== STATUS VALUES ===")
print(orders["status"].value_counts(dropna=False))

print("\n=== IS_TEST VALUES ===")
print(orders["is_test"].value_counts(dropna=False))
print("is_test vs status:")
print(pd.crosstab(orders["is_test"], orders["status"], margins=True))
print("Test orders by customer_id sample:")
print(orders[orders["is_test"] == "True"][["order_id", "customer_id", "store_id", "city", "created_at", "status", "gmv"]].head(10))
print("Test orders unique customer_ids:", orders[orders["is_test"] == "True"]["customer_id"].nunique())
print("Any customer_id matching TEST pattern?", orders["customer_id"].str.contains("test", case=False, na=False).sum())
print("Any order_id matching TEST pattern?", orders["order_id"].str.contains("test", case=False, na=False).sum())
print("Orders with customer_id not in customers.csv:", (~orders["customer_id"].isin(customers["customer_id"])).sum())
if (~orders["customer_id"].isin(customers["customer_id"])).sum() > 0:
    missing_cust = orders[~orders["customer_id"].isin(customers["customer_id"])]
    print("Missing customer_id breakdown by is_test/status:")
    print(pd.crosstab(missing_cust["is_test"], missing_cust["status"], margins=True))
    print(missing_cust["customer_id"].value_counts().head(10))

print("\n=== CITY VALUES (RAW) ===")
print(orders["city"].value_counts(dropna=False).to_string())

print("\n=== SOURCE_SYSTEM & TIMESTAMP PATTERNS ===")
print(orders["source_system"].value_counts(dropna=False))
has_z = orders["created_at"].str.endswith("Z")
has_t = orders["created_at"].str.contains("T")
has_plus = orders["created_at"].str.contains(r"\+")
print("Cross-tab source_system vs endsWith('Z'):")
print(pd.crosstab(orders["source_system"], has_z, margins=True))
print("Cross-tab source_system vs contains('T'):")
print(pd.crosstab(orders["source_system"], has_t, margins=True))
print("Any '+' timezone offset:", has_plus.sum())
# Check regex format of created_at
orders["ts_pattern"] = orders["created_at"].str.replace(r"\d", "D", regex=True)
print("Timestamp format patterns:")
print(orders["ts_pattern"].value_counts().head(20))

# Check UTC rows that are also duplicates or test or refunded!
print("\nUTC (endsWith Z) cross-tab with status:")
print(pd.crosstab(has_z, orders["status"], margins=True))
print("UTC (endsWith Z) cross-tab with is_test:")
print(pd.crosstab(has_z, orders["is_test"], margins=True))
print("UTC (endsWith Z) cross-tab with duplicated(order_id):")
print(pd.crosstab(has_z, orders.duplicated(subset=["order_id"], keep="first"), margins=True))

print("\n=== STORE / RIDER / CUSTOMER / EXP INTEGRITY ===")
print("Stores in orders not in stores.csv:", (~orders["store_id"].isin(stores["store_id"])).sum())
print("Riders in orders not in riders.csv:", (~orders["rider_id"].isin(riders["rider_id"])).sum())
print("Customers in customers.csv not in exp:", (~customers["customer_id"].isin(exp["customer_id"])).sum())
print("Customers in exp not in customers.csv:", (~exp["customer_id"].isin(customers["customer_id"])).sum())
print("Duplicate customer_id in customers:", customers.duplicated("customer_id").sum())
print("Duplicate customer_id in exp:", exp.duplicated("customer_id").sum())
print("Duplicate store_id in stores:", stores.duplicated("store_id").sum())
print("Duplicate rider_id in riders:", riders.duplicated("rider_id").sum())
print("Exp groups:", exp["experiment_group"].value_counts().to_dict())
print("Exp assigned_at:", exp["assigned_at"].value_counts().to_dict())
print("Customers city:", customers["city"].value_counts().to_dict())
print("Stores city x night_enabled:")
print(pd.crosstab(stores["city"], stores["night_enabled"], margins=True))

# Check if city in orders ever disagrees with store city after normalizing
def norm_city(s):
    m = {
        "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
        "mumbai": "Mumbai", "bombay": "Mumbai", "mum": "Mumbai",
        "gurugram": "Gurugram", "gurgaon": "Gurugram", "ggn": "Gurugram",
        "hyderabad": "Hyderabad", "hyd": "Hyderabad", "hyderbad": "Hyderabad",
    }
    k = str(s).strip().lower()
    return m.get(k, f"UNMAPPED:{repr(s)}")

orders["city_norm"] = orders["city"].map(norm_city)
unmapped = orders[orders["city_norm"].str.startswith("UNMAPPED")]
print("\nUnmapped cities:", unmapped["city"].value_counts().to_dict())
store_city_map = dict(zip(stores["store_id"], stores["city"]))
orders["store_city"] = orders["store_id"].map(store_city_map)
mismatch = orders[orders["city_norm"] != orders["store_city"]]
print("City vs store_city mismatch count:", len(mismatch))
if len(mismatch) > 0:
    print(mismatch[["order_id", "city", "city_norm", "store_id", "store_city", "status", "is_test"]].head(10))

# Numeric checks
for col in ["gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"]:
    orders[col + "_num"] = pd.to_numeric(orders[col], errors="coerce")
    bad = orders[col + "_num"].isna() & (orders[col].astype(str).str.strip() != "")
    print(f"Non-numeric non-empty in {col}: {bad.sum()}")

print("\n=== NUMERIC RANGES BY STATUS ===")
for st, grp in orders.groupby("status"):
    print(f"\nStatus={st} (n={len(grp)})")
    print(grp[["gmv_num", "discount_num", "delivery_fee_num", "promised_minutes_num", "delivered_minutes_num"]].describe().T[["count", "min", "mean", "50%", "max"]])

print("\n=== NEGATIVE/ZERO CHECKS ON DELIVERED ===")
deliv = orders[orders["status"] == "DELIVERED"]
print("DELIVERED gmv <= 0:", (deliv["gmv_num"] <= 0).sum())
print("DELIVERED discount < 0:", (deliv["discount_num"] < 0).sum())
print("DELIVERED discount > gmv:", (deliv["discount_num"] > deliv["gmv_num"]).sum())
print("DELIVERED delivery_fee < 0:", (deliv["delivery_fee_num"] < 0).sum())
print("DELIVERED delivered_minutes <= 0:", (deliv["delivered_minutes_num"] <= 0).sum())
print("DELIVERED delivered_minutes isna:", deliv["delivered_minutes_num"].isna().sum())
print("DELIVERED promised_minutes values:", deliv["promised_minutes_num"].value_counts(dropna=False).to_dict())
print("DELIVERED promo_code values:", deliv["promo_code"].value_counts(dropna=False).to_dict())
print("DELIVERED delivery_fee values:", deliv["delivery_fee_num"].value_counts(dropna=False).sort_index().to_dict())

print("\n=== REFUNDS CHECK ===")
ref = orders[orders["status"] == "REFUNDED"]
print("REFUNDED rows:", len(ref))
print("REFUNDED order_id ends with -R:", ref["order_id"].str.endswith("-R").sum())
print("REFUNDED gmv > 0:", (ref["gmv_num"] > 0).sum())
print("REFUNDED base order_id in DELIVERED:", ref["order_id"].str.replace(r"-R$", "", regex=True).isin(deliv["order_id"]).sum())
print("REFUNDED base order_id NOT in orders:", (~ref["order_id"].str.replace(r"-R$", "", regex=True).isin(orders["order_id"])).sum())
# Check if any refund is duplicate
print("REFUNDED dup order_id:", ref.duplicated("order_id", keep="first").sum())
# Check if any refund is on a test order
test_ids = set(orders[orders["is_test"] == "True"]["order_id"])
print("REFUNDED linked to test order:", ref["order_id"].str.replace(r"-R$", "", regex=True).isin(test_ids).sum())
# Check partial vs full refund
deliv_dedup = deliv.drop_duplicates("order_id")
ref_dedup = ref.drop_duplicates("order_id").copy()
ref_dedup["base_order_id"] = ref_dedup["order_id"].str.replace(r"-R$", "", regex=True)
merged_ref = ref_dedup.merge(deliv_dedup[["order_id", "gmv_num", "discount_num", "delivery_fee_num", "created_at", "source_system", "is_test"]], left_on="base_order_id", right_on="order_id", suffixes=("_ref", "_orig"), how="left")
merged_ref["ratio"] = (-merged_ref["gmv_num_ref"]) / merged_ref["gmv_num_orig"]
print("Refund ratio (-ref_gmv / orig_gmv) summary:")
print(merged_ref["ratio"].describe())
print("Refunds where ratio > 1.001:", (merged_ref["ratio"] > 1.001).sum())
print("Refunds where ratio < 0.999:", (merged_ref["ratio"] < 0.999).sum())
print("Refunds on is_test_orig=True:", (merged_ref["is_test_orig"] == "True").sum())

# Check timestamp differences between refund and original order
print("\nSample refund vs original order rows:")
print(merged_ref[["order_id_ref", "base_order_id", "gmv_num_ref", "gmv_num_orig", "ratio", "created_at_ref", "created_at_orig", "source_system_ref", "source_system_orig"]].head(10).to_string())

# Parse timestamps into IST to check date range and night pre-launch orders
print("\n=== TIMESTAMP PARSING & DATE RANGE (IST) ===")
ts_utc_mask = orders["created_at"].str.endswith("Z")
ts_ist = pd.Series(pd.NaT, index=orders.index, dtype="datetime64[ns]")
ts_ist.loc[ts_utc_mask] = pd.to_datetime(orders.loc[ts_utc_mask, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
ts_ist.loc[~ts_utc_mask] = pd.to_datetime(orders.loc[~ts_utc_mask, "created_at"])
orders["ts_ist"] = ts_ist
print("Null parsed timestamps:", orders["ts_ist"].isna().sum())
print("Min ts_ist:", orders["ts_ist"].min(), "Max ts_ist:", orders["ts_ist"].max())

# Check pre-launch night orders on cleaned delivered
launch = pd.Timestamp("2026-09-28 00:00:00")
orders["hour_ist"] = orders["ts_ist"].dt.hour
orders["is_night"] = orders["hour_ist"].isin([0, 1, 2, 3])
orders["since_launch"] = orders["ts_ist"] >= launch
clean_d = orders[(orders["status"] == "DELIVERED") & (orders["is_test"] == "False")].drop_duplicates("order_id")
print("\nClean DELIVERED count:", len(clean_d))
print("Pre-launch vs Since-launch x Night:")
print(pd.crosstab(clean_d["since_launch"], clean_d["is_night"], margins=True))
print("\nDelivered orders by hour_ist (pre-launch):")
print(clean_d[~clean_d["since_launch"]]["hour_ist"].value_counts().sort_index().to_dict())
print("Delivered orders by hour_ist (since launch):")
print(clean_d[clean_d["since_launch"]]["hour_ist"].value_counts().sort_index().to_dict())

# Check date range of clean delivered and weeks
print("\nDay-of-week & date span:")
print("Unique dates:", clean_d["ts_ist"].dt.date.nunique())
print("First 3 dates:", sorted(clean_d["ts_ist"].dt.date.unique())[:3])
print("Last 3 dates:", sorted(clean_d["ts_ist"].dt.date.unique())[-3:])
print("Night dates since launch count:", clean_d[clean_d["since_launch"] & clean_d["is_night"]]["ts_ist"].dt.date.nunique())
print("Store-nights with orders:", clean_d[clean_d["since_launch"] & clean_d["is_night"]].groupby([clean_d["ts_ist"].dt.date, "store_id"]).ngroups)
print("Which stores have night orders since launch:")
print(clean_d[clean_d["since_launch"] & clean_d["is_night"]]["store_id"].value_counts().sort_index().to_dict())
print("Pre-launch night orders if any - sample:")
pre_night = clean_d[~clean_d["since_launch"] & clean_d["is_night"]]
if len(pre_night) > 0:
    print(pre_night[["order_id", "store_id", "created_at", "source_system", "ts_ist", "city"]].head(10).to_string())

# Check if any cancelled or other status
print("\nCancelled orders sample:")
canc = orders[orders["status"] == "CANCELLED"]
print("Count:", len(canc))
if len(canc) > 0:
    print(canc.head(5).to_string())
print("Duplicate check on CANCELLED:", canc.duplicated("order_id", keep="first").sum())
print("is_test check on CANCELLED:", canc["is_test"].value_counts().to_dict())
