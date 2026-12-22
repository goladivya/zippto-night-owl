"""Export compact dashboard dataset (~8 MB gzipped CSV) so GitHub & Streamlit Cloud load fast."""
import sqlite3
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "processed" / "zippto.db"
OUT = ROOT / "data" / "processed"

cols = [
    "order_id", "customer_id", "store_id", "city", "order_date_ist",
    "hour_ist", "hour_band", "week_num", "week_label", "week_since_launch",
    "since_launch", "is_night", "day_type", "experiment_group",
    "gmv", "discount", "delivery_fee", "promo_code", "refund_amount", "net_gmv",
    "promised_minutes", "delivered_minutes", "is_on_time",
    "goods_margin", "net_revenue", "rider_cost", "packaging_cost",
    "night_store_cost_alloc", "cm_before_store", "contribution_margin",
    "contribution_margin_after_refund",
]

conn = sqlite3.connect(DB)
df = pd.read_sql_query(f"SELECT {', '.join(cols)} FROM orders_clean", conn)
conn.close()

# Round floats to 2 decimals for smaller file size
for c in ["gmv", "discount", "delivery_fee", "refund_amount", "net_gmv",
          "goods_margin", "net_revenue", "rider_cost", "packaging_cost",
          "night_store_cost_alloc", "cm_before_store", "contribution_margin",
          "contribution_margin_after_refund"]:
    df[c] = df[c].round(2)

# Save full 16-week compact CSV.gz (and check size)
out_path = OUT / "orders_clean_compact.csv.gz"
df.to_csv(out_path, index=False, compression="gzip")
print(f"Exported {len(df):,} rows -> {out_path} ({out_path.stat().st_size / 1e6:.2f} MB)")

# Also save compact since-launch aggregated cube for ultra-fast interactive filtering if needed
sl = df[df["since_launch"] == 1].copy()
sl_path = OUT / "orders_since_launch.csv.gz"
sl.to_csv(sl_path, index=False, compression="gzip")
print(f"Exported {len(sl):,} rows -> {sl_path} ({sl_path.stat().st_size / 1e6:.2f} MB)")
