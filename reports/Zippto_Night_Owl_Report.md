# Zippto Night Owl: Are Late-Night Orders Making or Losing Money?

> **Executive Verdict:** Night orders (00:00–04:00 IST) **lose ₹21.52/order** (**−₹6,31,513** over 8 weeks; **−₹41.05 lakh annualized**), vs day orders earning **+₹97.17/order** (**+₹1.40 Cr**). **Recommendation: Pause, Don't Kill** — end the ₹25 free-delivery waiver & `NIGHT15` promo, pause Gurugram & Hyderabad (8 stores), and keep Bengaluru & Mumbai (8 stores) open toward **+₹10.45/order (+₹12.93L/yr)**.

## M1: Data Quality Audit

| ID | Issue | Before | Affected | After | Fix |
|---|---|---:|---:|---:|---|
| DQ-1 | Duplicate order rows (exact + non-identical order_id) | 340,249 | 3,702 | 336,547 | Deduplicated on order_id, keeping canonical city spelling and app/IST record. |
| DQ-2 | Test / QA orders (is_test = True, customer_id = C_TEST_QA) | 336,547 | 900 | 335,647 | Filtered out all rows where is_test = True (customer_id = C_TEST_QA). |
| DQ-3 | Non-canonical city spellings (13 raw strings -> 4 cities) | 340,249 | 102,359 | 0 | Trimmed whitespace, lowercased, mapped to 4 canonical city names; verified against stores.csv. |
| DQ-4 | Mixed UTC & IST timestamps (legacy_pos stamped in UTC) | 340,249 | 102,224 | 0 | Converted all 'Z'/legacy_pos timestamps from UTC to Asia/Kolkata (+05:30 IST) before hour/date bucketing. |
| DQ-5 | Refunds stored as separate negative rows (*-R) with +6h timestamp | 10,005 | 10,005 | 0 | Separated into refunds_clean, stripped '-R' to join onto parent order_id so refunds inherit parent order's hour, date, and launch window. |
| DQ-6 | Cancelled orders excluded from delivered KPIs | 335,647 | 8,661 | 316,981 | Excluded from orders_clean per brief definition ('delivered orders only'). |

## M2: Unit Economics Summary (Since Launch: 28 Sep – 22 Nov 2026)

| Hour Band | Orders | AOV (₹) | Net Rev/Ord | Rider/Ord | Pack/Ord | Store/Ord | CM Pre-Store | CM/Order | Total CM (₹) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 00-04 Night | 29,343 | ₹475.08 | ₹113.71 | ₹58.00 | ₹7.00 | ₹70.23 | +₹48.71 | **−₹21.52** | −₹631,513 |
| 06-12 Morning | 30,545 | ₹573.51 | ₹138.61 | ₹34.00 | ₹7.00 | ₹0.00 | +₹97.61 | **+₹97.61** | +₹2,981,613 |
| 12-17 Afternoon | 39,435 | ₹579.37 | ₹139.88 | ₹34.00 | ₹7.00 | ₹0.00 | +₹98.88 | **+₹98.88** | +₹3,899,385 |
| 17-22 Evening Peak | 59,747 | ₹573.48 | ₹138.58 | ₹34.00 | ₹7.00 | ₹0.00 | +₹97.58 | **+₹97.58** | +₹5,829,943 |
| 22-24 Late Evening | 14,656 | ₹575.48 | ₹139.02 | ₹42.00 | ₹7.00 | ₹0.00 | +₹90.02 | **+₹90.02** | +₹1,319,373 |

### Night Break-Even Density by City

| City | Night Orders | Orders/SN | CM Pre-Store | Store Cost/Ord | CM/Order | Break-Even/SN | Gap % | Total 8-Wk CM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Bengaluru | 10,070 | 45.0 | +₹49.39 | ₹51.16 | **−₹1.77** | 46.6 | +3.6% | −₹17,816 |
| Gurugram | 5,239 | 23.4 | +₹47.68 | ₹98.34 | **−₹50.65** | 48.2 | +106.2% | −₹265,380 |
| Hyderabad | 5,061 | 22.6 | +₹49.66 | ₹101.80 | **−₹52.14** | 46.3 | +105.0% | −₹263,896 |
| Mumbai | 8,973 | 40.1 | +₹48.01 | ₹57.42 | **−₹9.41** | 47.9 | +19.6% | −₹84,422 |

![Contribution Margin Waterfall](../outputs/charts/01_cm_waterfall_night_vs_day.png)
![City Night CM and Break-Even](../outputs/charts/02_city_night_cm_breakeven.png)

## M3: The 12 Business Questions & SQL

| # | Question | Answer |
|---|---|---|
| Q1 | Delivered orders after cleaning (all 16 wks) | **316,981** |
| Q2 | Net GMV by city since launch, ranked | **1. Bengaluru** ₹3,21,23,771.74 · **2. Mumbai** ₹2,91,64,027.49 · **3. Gurugram** ₹1,70,17,372.66 · **4. Hyderabad** ₹1,68,15,852.52 |
| Q3 | Share of orders since launch that are night (%) | **16.89%** (29,343 / 173,726) |
| Q4 | AOV (GMV): night vs day | **Night:** ₹475.08 · **Day:** ₹575.30 |
| Q5 | On-time % (within promised minutes) | **Night:** 80.31% (15-min SLA, avg 12.51m) · **Day:** 66.58% (10-min SLA, avg 9.12m) |
| Q6 | Contribution margin/order (incl. 896 store-nights) | **Night:** −₹21.52 · **Day:** +₹97.17 |
| Q7 | City with most negative night CM/order | **Hyderabad (−₹52.14/order)** (Gurugram 2nd at −₹50.65) |
| Q8 | Night repeat rate (≥2 night orders) | **85.72%** (7,687 / 8,968 customers) |
| Q9 | Refund rate (refunded GMV as % of GMV) | **Night:** 2.72% (4.62% orders) · **Day:** 1.81% (2.99% orders) |
| Q10 | Duplicate order rows removed | **3,702** (1,133 exact + 2,569 non-identical pairs) |
| Q11 | Raw rows with timestamps in UTC | **102,224** (all `legacy_pos`, `'Z'` suffix) |
| Q12 | Experiment night orders/user & % lift | **Free delivery:** 0.7467 vs **Control:** 0.6501 (**+14.85% lift**, decaying to **−0.03%** by W16) |

Full executable SQL: [`sql/12_questions.sql`](../sql/12_questions.sql).

## M4: Experiment Readout & Novelty Effect

- **SRM:** 21,098 free_delivery vs 20,902 control (χ² = 0.9147, p = 0.3389 — pass).
- **City balance:** χ² = 2.4062, p = 0.4925 — pass.
- **Behavioral balance:** pre_orders p = 0.826, pre_gmv p = 0.534, pre_on_time p = 0.231, pre_aov p = 0.134. Minor note: account age differs by 2.95 days (p = 0.0088, SMD = −0.026).
- **Compliance:** 100% (0 fee leakage).
- **Novelty decay:** −4.26 pp/week (r = −0.902, p = 0.0022) — from **+36.57% in W09** to **+7.47% in W15 (n.s.)** and **−0.03% in W16 (p = 0.994)**.
- **Waiver ROI:** −₹2,63,248 net pre-store CM (**−₹129.20 per incremental order**).

![Experiment Novelty Decay](../outputs/charts/04_experiment_novelty.png)

## Bonus Analyses

1. **Day-order halo:** No causal lift. DiD = **−0.053 orders/user** (95% CI [−0.114, +0.008], p = 0.089); ITT DiD = **+0.039** (p = 0.125).
2. **4-week forecast (W17–W20):** **13,433 night orders** (declining at **−1.05 orders/day**, p < 0.0001; 14-day holdout MAPE = **4.61%**).
3. **Ask the Data chat:** Built directly into `app.py` (Tab 5 — zero API key, SQL-backed).

![Day Order Halo](../outputs/charts/05_bonus_day_halo.png)
![4-Week Forecast](../outputs/charts/06_bonus_4wk_forecast.png)

## M7: AI Judgment

- **Where AI helped:** Vectorized ETL, dual SQL/pandas verification, statistical tests, Plotly/Streamlit dashboard, and ReportLab PDF generation.
- **How we verified:** Pipeline assertion gates (₹20,60,800 exact store-night allocation, 0 duplicate conflicts, 100% refund match), SQL-vs-pandas cross-checks, holdout backtesting, and visual inspection of every chart.
- **Where AI was wrong (real bugs caught):** (1) `'W9'` alphabetical sort bug in the forecast chart placing W9 after W16 (caught visually, fixed to `'W09'`); (2) SQLite Q12 nested-loop join stalling 2+ minutes (fixed with CTE pre-aggregation → 0.05s); (3) `pd.read_csv` bool auto-casting with `keep_default_na=False` silently returning 0 rows on string comparison (fixed with `dtype=str`).