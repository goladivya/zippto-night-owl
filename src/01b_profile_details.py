from pathlib import Path
import pandas as pd

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
orders = pd.read_csv(RAW / "orders.csv", dtype=str, keep_default_na=False)
stores = pd.read_csv(RAW / "stores.csv", dtype=str, keep_default_na=False)

print("=== EXACT vs ORDER_ID DUPLICATES ===")
exact_dups = orders.duplicated(keep="first").sum()
oid_dups = orders.duplicated(subset=["order_id"], keep="first").sum()
print(f"Total rows: {len(orders)}")
print(f"Exact full-row duplicates: {exact_dups}")
print(f"Duplicate order_id (keep='first'): {oid_dups}")
print(f"Non-identical order_id duplicates: {oid_dups - exact_dups}")

dedup_exact = orders.drop_duplicates()
non_ident = dedup_exact[dedup_exact.duplicated(subset=["order_id"], keep=False)].sort_values("order_id")
print(f"\nUnique order_ids with non-identical duplicates: {non_ident['order_id'].nunique()}")

# Compare first and second row per order_id across every column
g = non_ident.groupby("order_id")
first = g.nth(0).reset_index(drop=True)
second = g.nth(1).reset_index(drop=True)
print("Columns that differ between non-identical duplicate pairs:")
for col in orders.columns:
    if col == "order_id":
        continue
    diffs = (first[col] != second[col]).sum()
    if diffs > 0:
        print(f"  {col}: {diffs} pairs differ")
        sample_idx = (first[col] != second[col]).to_numpy().nonzero()[0][:5]
        for idx in sample_idx:
            print(f"    {first.loc[idx, 'order_id']}: {repr(first.loc[idx, col])} vs {repr(second.loc[idx, col])}")

# Check if exact + non-identical duplicates differ in timestamps ONLY by source_system/UTC or by minutes/seconds, or city spelling
if "created_at" in first.columns:
    same_ts_mask = first["created_at"] != second["created_at"]
    if same_ts_mask.sum() > 0:
        ts_a = pd.to_datetime(first.loc[same_ts_mask, "created_at"], utc=False, format="mixed")
        ts_b = pd.to_datetime(second.loc[same_ts_mask, "created_at"], utc=False, format="mixed")
        print("Sample created_at diffs:", list(zip(first.loc[same_ts_mask, "source_system"].head(5), first.loc[same_ts_mask, "created_at"].head(5), second.loc[same_ts_mask, "source_system"].head(5), second.loc[same_ts_mask, "created_at"].head(5))))

# Check status-level duplicates breakdown (before dropping test)
print("\n=== DUPLICATE COUNTS (keep='first') BY STATUS & IS_TEST ===")
orders["is_dup_oid"] = orders.duplicated(subset=["order_id"], keep="first")
print(pd.crosstab([orders["status"], orders["is_test"]], orders["is_dup_oid"], margins=True))

# Check raw UTC count carefully
has_z = orders["created_at"].str.endswith("Z")
print("\n=== RAW UTC TIMESTAMP COUNTS ===")
print("Raw rows with created_at ending in 'Z' (source_system=='legacy_pos'):", has_z.sum())
print("Raw rows where source_system=='legacy_pos':", (orders["source_system"] == "legacy_pos").sum())
print("Raw rows where created_at in UTC by status x is_test:")
print(pd.crosstab([orders["status"], orders["is_test"]], has_z, margins=True))
print("Unique order_ids with UTC timestamp (after dedup):", orders.drop_duplicates("order_id")["created_at"].str.endswith("Z").sum())

# Normalize city and check vs store_city
def norm_city(s):
    m = {
        "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
        "mumbai": "Mumbai", "bombay": "Mumbai", "mum": "Mumbai",
        "gurugram": "Gurugram", "gurgaon": "Gurugram", "ggn": "Gurugram",
        "hyderabad": "Hyderabad", "hyd": "Hyderabad",
    }
    return m.get(s.strip().lower(), f"UNMAPPED:{repr(s)}")

orders["city_norm"] = orders["city"].map(norm_city)
store_city = dict(zip(stores["store_id"], stores["city"]))
orders["store_city"] = orders["store_id"].map(store_city)
print("\n=== CITY NORMALIZATION ===")
print("Unmapped:", orders[orders["city_norm"].str.startswith("UNMAPPED")]["city"].value_counts().to_dict())
print("Rows with non-canonical raw city string:", (orders["city"] != orders["city_norm"]).sum())
print("Raw city -> normalized city breakdown:")
print(orders.groupby(["city_norm", "city"]).size().to_string())
print("city_norm != store_city count:", (orders["city_norm"] != orders["store_city"]).sum())

# Parse timestamps properly to IST
ts_ist = pd.Series(pd.NaT, index=orders.index, dtype="datetime64[ns]")
ts_ist.loc[has_z] = pd.to_datetime(orders.loc[has_z, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
ts_ist.loc[~has_z] = pd.to_datetime(orders.loc[~has_z, "created_at"])
orders["ts_ist"] = ts_ist
orders["hour_ist"] = orders["ts_ist"].dt.hour
orders["is_night"] = orders["hour_ist"].isin([0, 1, 2, 3])
launch = pd.Timestamp("2026-09-28 00:00:00")
orders["since_launch"] = orders["ts_ist"] >= launch
orders["date_ist"] = orders["ts_ist"].dt.date

# Check cleaning order sensitivity!
d_only = orders[(orders["status"] == "DELIVERED") & (orders["is_test"] == "False")].drop_duplicates("order_id")
print(f"\n=== CLEANED DELIVERED ORDERS: {len(d_only)} ===")
# Check if dropping exact dups vs order_id dups changes anything
d_exact = orders[(orders["status"] == "DELIVERED") & (orders["is_test"] == "False")].drop_duplicates()
print(f"After drop exact only (delivered, non-test): {len(d_exact)}")
# Check if dedup order matters for timestamp/night/since_launch/gmv
d_first = orders[(orders["status"] == "DELIVERED") & (orders["is_test"] == "False")].drop_duplicates("order_id", keep="first")
d_last = orders[(orders["status"] == "DELIVERED") & (orders["is_test"] == "False")].drop_duplicates("order_id", keep="last")
print("Compare keep=first vs keep=last on clean delivered:")
print("  Total count:", len(d_first), len(d_last))
print("  Night since launch:", (d_first["since_launch"] & d_first["is_night"]).sum(), (d_last["since_launch"] & d_last["is_night"]).sum())
print("  Total GMV:", round(d_first["gmv"].astype(float).sum(), 2), round(d_last["gmv"].astype(float).sum(), 2))

print("\n=== PRE-LAUNCH VS SINCE-LAUNCH X NIGHT (CLEAN DELIVERED) ===")
print(pd.crosstab(d_first["since_launch"], d_first["is_night"], margins=True))
print("\nHour IST distribution (pre-launch):")
print(d_first[~d_first["since_launch"]]["hour_ist"].value_counts().sort_index().to_dict())
print("Hour IST distribution (since launch):")
print(d_first[d_first["since_launch"]]["hour_ist"].value_counts().sort_index().to_dict())

print("\n=== DATE RANGE & STORE-NIGHTS ===")
print("Unique dates (all 16 wks):", d_first["date_ist"].nunique())
print("Min ts_ist:", d_first["ts_ist"].min(), "Max ts_ist:", d_first["ts_ist"].max())
# Check how many dates exist in raw vs since launch
all_dates = sorted(d_first["date_ist"].unique())
print("First 5 dates:", all_dates[:5])
print("Last 5 dates:", all_dates[-5:])
since_launch_dates = sorted(d_first[d_first["since_launch"]]["date_ist"].unique())
print(f"Since-launch unique calendar dates: {len(since_launch_dates)} ({since_launch_dates[0]} to {since_launch_dates[-1]})")
night_sl = d_first[d_first["since_launch"] & d_first["is_night"]]
print(f"Night-since-launch unique dates: {night_sl['date_ist'].nunique()} ({night_sl['date_ist'].min()} to {night_sl['date_ist'].max()})")
print(f"Night-since-launch store-nights WITH orders: {night_sl.groupby(['date_ist', 'store_id']).ngroups}")
night_stores = stores[stores["night_enabled"] == "True"]["store_id"].tolist()
print(f"Night-enabled stores ({len(night_stores)}): {night_stores}")
print("Any night orders from NON-night-enabled stores?", (~night_sl["store_id"].isin(night_stores)).sum())
print("Store order counts at night since launch:")
print(night_sl["store_id"].value_counts().sort_index().to_string())

# Check UTC vs IST misclassification impact!
raw_hour_wrong = pd.to_datetime(orders.loc[orders["order_id"].isin(d_first["order_id"]), "created_at"], format="mixed").dt.hour
d_tmp = d_first.copy()
d_tmp["raw_hour_naive"] = pd.to_datetime(d_tmp["created_at"].str.replace("Z", "", regex=False), format="mixed").dt.hour
d_tmp["wrong_night"] = d_tmp["raw_hour_naive"].isin([0, 1, 2, 3])
print("\n=== IMPACT OF NOT CONVERTING UTC TO IST (CLEAN DELIVERED, SINCE LAUNCH) ===")
sl = d_tmp[d_tmp["since_launch"]]
print(pd.crosstab(sl["is_night"], sl["wrong_night"], rownames=["true_night_IST"], colnames=["naive_night_mixed"], margins=True))
print("True night orders since launch misclassified as day if ignoring UTC:", (sl["is_night"] & ~sl["wrong_night"]).sum())
print("True day orders since launch misclassified as night if ignoring UTC:", (~sl["is_night"] & sl["wrong_night"]).sum())
print("How many UTC rows exist in true night since launch:", (sl["is_night"] & sl["created_at"].str.endswith("Z")).sum())

# Check night-enabled stores' orders per date to verify exact 56 nights (8 weeks * 7 days)
print("\n=== DATE COMPLETENESS FOR NIGHT ORDERS ===")
expected_dates = pd.date_range("2026-09-28", "2026-11-22", freq="D").date
print("Expected 56 dates (2026-09-28 to 2026-11-22):", len(expected_dates))
print("Any orders on 2026-11-23?", (d_first["date_ist"] == pd.Timestamp("2026-11-23").date()).sum())
print("Orders on 2026-11-23 by hour:", d_first[d_first["date_ist"] == pd.Timestamp("2026-11-23").date()]["hour_ist"].value_counts().sort_index().to_dict())
missing_night_dates = set(expected_dates) - set(night_sl["date_ist"].unique())
print("Missing night dates from 2026-09-28..2026-11-22:", sorted(missing_night_dates))
print("Extra night dates outside 2026-09-28..2026-11-22:", sorted(set(night_sl["date_ist"].unique()) - set(expected_dates)))

# Check stores with zero orders on some nights
actual_sn = night_sl.groupby(["date_ist", "store_id"]).size()
print(f"Store-night order count stats: min={actual_sn.min()}, mean={actual_sn.mean():.2f}, median={actual_sn.median()}, max={actual_sn.max()}")
print("Orders by city x night_store_id:")
print(night_sl.groupby(["city_norm", "store_id"]).size().to_string())
print("Missing store-nights (out of 56 * 16 = 896):", 56 * 16 - len(actual_sn))
print("Missing store-nights (out of 57 * 16 = 912):", 57 * 16 - len(actual_sn))

# Check test orders details
print("\n=== TEST ORDERS DETAILS ===")
test_df = orders[orders["is_test"] == "True"]
print("Test rows:", len(test_df))
print("Test unique order_ids:", test_df["order_id"].nunique())
print("Test customer_ids:", test_df["customer_id"].value_counts().to_dict())
print("Test status breakdown:", test_df["status"].value_counts().to_dict())
print("Test duplicate order_ids:", test_df.duplicated("order_id", keep="first").sum())
print("Test gmv sum:", round(test_df["gmv"].astype(float).sum(), 2))

# Check refunds cross-referencing
print("\n=== REFUNDS DETAILS ===")
ref_dedup = orders[orders["status"] == "REFUNDED"].drop_duplicates("order_id").copy()
ref_dedup["base_order_id"] = ref_dedup["order_id"].str.replace(r"-R$", "", regex=True)
orig_lookup = d_first[["order_id", "ts_ist", "is_night", "since_launch", "city_norm", "gmv", "discount", "delivery_fee"]].copy()
orig_lookup["gmv"] = orig_lookup["gmv"].astype(float)
ref_m = ref_dedup.merge(orig_lookup, left_on="base_order_id", right_on="order_id", suffixes=("_ref", "_orig"), how="left")
print("Total deduped refund rows:", len(ref_dedup))
print("Matched to clean DELIVERED orders:", ref_m["order_id_orig"].notna().sum())
print("Unmatched refund rows:", ref_m["order_id_orig"].isna().sum())
if ref_m["order_id_orig"].isna().sum() > 0:
    unm = ref_m[ref_m["order_id_orig"].isna()]
    print("Check unmatched against CANCELLED:", unm["base_order_id"].isin(orders[orders["status"]=="CANCELLED"]["order_id"]).sum())
    print("Check unmatched against is_test:", unm["base_order_id"].isin(test_df["order_id"]).sum())
print("Refunds where orig is since_launch:", ref_m["since_launch_orig"].sum())
print("Refunds where ref row ts_ist is since_launch:", ref_m["since_launch_ref"].sum())
print("Refunds where orig is_night!=ref is_night (since launch orig):", (ref_m[ref_m["since_launch_orig"] == True]["is_night_orig"] != ref_m[ref_m["since_launch_orig"] == True]["is_night_ref"]).sum())
print("Refund gmv (negative) where ref is_night!=orig is_night:", (ref_m["is_night_orig"] != ref_m["is_night_ref"]).sum())
print("Refund discount/delivery_fee non-zero:", (ref_m["discount"].astype(float) != 0).sum(), (ref_m["delivery_fee"].astype(float) != 0).sum())
print("Refund delivered_minutes non-empty:", (ref_m["delivered_minutes"] != "").sum())
print("Refund promo_code non-empty:", (ref_m["promo_code"] != "").sum())

# Check orders with promo codes & delivery_fee vs experiment
print("\n=== PROMO CODES & DELIVERY FEES (CLEAN DELIVERED) ===")
d_f = d_first.copy()
d_f["delivery_fee_f"] = d_f["delivery_fee"].astype(float)
d_f["discount_f"] = d_f["discount"].astype(float)
d_f["gmv_f"] = d_f["gmv"].astype(float)
d_f["promised_f"] = d_f["promised_minutes"].astype(float)
d_f["delivered_f"] = d_f["delivered_minutes"].astype(float)
print("Promo codes (pre-launch):", d_f[~d_f["since_launch"]]["promo_code"].value_counts().to_dict())
print("Promo codes (since-launch day):", d_f[d_f["since_launch"] & ~d_f["is_night"]]["promo_code"].value_counts().to_dict())
print("Promo codes (since-launch night):", d_f[d_f["since_launch"] & d_f["is_night"]]["promo_code"].value_counts().to_dict())
print("Delivery fees (pre-launch):", d_f[~d_f["since_launch"]]["delivery_fee_f"].value_counts().sort_index().to_dict())
print("Delivery fees (since-launch day):", d_f[d_f["since_launch"] & ~d_f["is_night"]]["delivery_fee_f"].value_counts().sort_index().to_dict())
print("Delivery fees (since-launch night):", d_f[d_f["since_launch"] & d_f["is_night"]]["delivery_fee_f"].value_counts().sort_index().to_dict())
print("Promised minutes (day vs night):", pd.crosstab(d_f["is_night"], d_f["promised_f"], margins=True).to_dict())
print("Missing/zero delivered_minutes:", (d_f["delivered_f"].isna() | (d_f["delivered_f"] <= 0)).sum())
print("gmv <= 0:", (d_f["gmv_f"] <= 0).sum())
print("discount < 0 or > gmv:", ((d_f["discount_f"] < 0) | (d_f["discount_f"] > d_f["gmv_f"])).sum())
