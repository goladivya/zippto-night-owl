# Zippto Night Owl — Unit Economics, Experiment Readout & Dashboard

> **Question:** Zippto launched midnight-to-4 AM delivery in 4 cities 8 weeks ago (28 Sep 2026) and waived the ₹25 delivery fee for a random half of users. The CFO thinks nights burn cash; Growth says they build a habit. **Settle it with data.**

## Executive Verdict: Pause, Don't Kill — Fix & Focus

| Metric | Value | Takeaway |
|---|---|---|
| **Night CM / Order (00–04 IST)** | **−₹21.52** (vs Day **+₹97.17**) | Loses **−₹6.32L** over 8 wks (**−₹41.05L/yr** annualized) |
| **Variable CM Before Store Cost** | **+₹48.71 / order** | Fixed store cost (₹2,300/store-night) drives the loss |
| **Break-Even Density** | **47.2 orders / store-night** | Actual: **32.7** (Hyderabad **22.6**, Gurugram **23.4**, Mumbai **40.1**, Bengaluru **45.0**) |
| **Free-Delivery Lift (8 wks)** | **+14.85%** (p = 1.66e-10) | **Novelty decay −4.26 pp/wk** → **−0.03%** in Week 16 (p = 0.994)! |
| **Day-Order Halo (DiD)** | **−0.053 orders/user** (p = 0.089) | Growth's habit / daytime halo thesis is **not supported** |
| **Recommended Fix (BLR + MUM + ₹25 fee + no NIGHT15)** | **+₹10.45 / order** | **+₹12.93L/yr** annualized CM (**₹54.0L/yr** swing vs baseline) |

## Deliverables in This Repo

- **1-Page CFO Decision Memo (PDF):** [`reports/Zippto_Night_Owl_CFO_Memo.pdf`](reports/Zippto_Night_Owl_CFO_Memo.pdf)
- **Full Analytics Report (PDF):** [`reports/Zippto_Night_Owl_Full_Report.pdf`](reports/Zippto_Night_Owl_Full_Report.pdf)
- **Markdown Report:** [`reports/Zippto_Night_Owl_Report.md`](reports/Zippto_Night_Owl_Report.md)
- **Executable SQL (12 Questions):** [`sql/12_questions.sql`](sql/12_questions.sql)
- **Interactive Streamlit Dashboard (M5 + Bonus Simulator + "Ask the Data" Chat):** [`app.py`](app.py)
- **Reproducible Pipeline:**
  - `src/01_profile.py` & `src/01b_profile_details.py` — raw data quality profiling
  - `src/02_build_db.py` — deterministic cleaning & SQLite warehouse (`data/processed/zippto.db`)
  - `src/03_analyze.py` — M2 unit economics, M3 SQL answers, M4 experiment readout, Bonus 1 (Day Halo DiD/ITT), Bonus 2 (4-Week Forecast), charts
  - `src/03b_export_dashboard_data.py` — compact gzipped dataset for GitHub & Streamlit Community Cloud
  - `src/04_build_pdf.py` — ReportLab PDF & Markdown report generator

## Quickstart

```bash
pip install -r requirements.txt

# Run the interactive dashboard (uses compact committed dataset — works immediately!)
streamlit run app.py
```

To rebuild the SQLite warehouse & full report from raw data:
```bash
# Download zippto_night_owl_v1.1.zip into data/raw/ and unzip, then:
python src/02_build_db.py
python src/03_analyze.py
python src/03b_export_dashboard_data.py
python src/04_build_pdf.py
```

## Deploy Live Dashboard on Streamlit Community Cloud (Free, ~2 min)

1. Create a **public** GitHub repository (e.g., `zippto-night-owl`) and push this folder.
2. Go to [share.streamlit.io](https://share.streamlit.io) → **New app** → select your repo, branch `main`, main file `app.py`.
3. Click **Deploy** — the dashboard reads `data/processed/orders_clean_compact.csv.gz` (10 MB) and pre-computed artifacts directly from the repo!

## Key Data Quality Fixes (M1)

| ID | Issue | Rows Affected | Fix |
|---|---|---:|---|
| DQ-1 | Duplicate order rows (`1,133` exact + `2,569` non-identical `order_id` pairs) | 3,702 | Deduped on `order_id`, keeping canonical city & `app`/IST row |
| DQ-2 | QA test orders (`is_test = True`, `customer_id = C_TEST_QA`) | 900 (917 raw) | Removed all test orders |
| DQ-3 | Non-canonical city spellings (13 raw strings → 4 cities) | 102,359 | Normalized & cross-verified against `stores.csv` |
| DQ-4 | Mixed UTC & IST timestamps (`legacy_pos` ends in `'Z'`) | 102,224 raw | Converted UTC → `Asia/Kolkata` (+05:30 IST) before bucketing |
| DQ-5 | Refunds as negative `*-R` rows with `+6h` timestamp | 10,005 | Joined back to parent `order_id` so refunds inherit parent hour/date |
| DQ-6 | Cancelled orders (no `delivered_minutes`) | 8,661 | Excluded from delivered KPIs (`orders_clean`: **316,981** rows) |

## M3: Quick Answer Table (12 Business Questions)

1. **Delivered orders (all 16 wks):** `316,981`
2. **Net GMV by city since launch:** Bengaluru `₹3,21,23,771.74` · Mumbai `₹2,91,64,027.49` · Gurugram `₹1,70,17,372.66` · Hyderabad `₹1,68,15,852.52`
3. **Night order share since launch:** `16.89%` (`29,343 / 173,726`)
4. **AOV (GMV) since launch:** Night `₹475.08` · Day `₹575.30`
5. **On-time % since launch:** Night `80.31%` (15m SLA, avg `12.51m`) · Day `66.58%` (10m SLA, avg `9.12m`)
6. **Contribution margin / order:** Night `−₹21.52` · Day `+₹97.17`
7. **Most negative city (night CM/order):** `Hyderabad (−₹52.14)`
8. **Night repeat rate (≥2 orders):** `85.72%` (`7,687 / 8,968`)
9. **Refund rate (GMV %):** Night `2.72%` · Day `1.81%`
10. **Duplicate order rows removed:** `3,702`
11. **Raw rows with UTC timestamps:** `102,224`
12. **Experiment lift (night orders/assigned user):** Free delivery `0.7467` vs Control `0.6501` → **`+14.85%`** (decays to `−0.03%` by W16)

See [`sql/12_questions.sql`](sql/12_questions.sql) for every exact query.
