"""
Zippto Night Owl — Comprehensive Statistical Analysis & Charts (03_analyze.py)

Runs:
  - M3: All 12 business questions directly from data/processed/zippto.db using sql/12_questions.sql
  - M2: Unit economics waterfall by day_type, hour_band, hour_ist, city, city x day_type, week, store
  - M4: Experiment readout (SRM, covariate balance, ITT & conditional metrics, CIs, p-values,
        novelty effect test, city HTE)
  - Bonus 1: Do night users order more during the day too? (naive vs DiD vs ITT causal check vs stratified)
  - Bonus 2: 4-week night demand forecast (daily/weekly, backtested, with 80% & 95% PIs)
  - Saves structured results to outputs/analysis_results.json and CSV tables to outputs/tables/
  - Generates clean, executive-ready matplotlib PNGs in outputs/charts/
"""

import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
from matplotlib.patches import Patch

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "processed" / "zippto.db"
SQL_PATH = ROOT / "sql" / "12_questions.sql"
OUT = ROOT / "outputs"
TABLES = OUT / "tables"
CHARTS = OUT / "charts"
TABLES.mkdir(parents=True, exist_ok=True)
CHARTS.mkdir(parents=True, exist_ok=True)

# Clean corporate palette
NAVY = "#1B2A4A"
TEAL = "#0E7C7B"
CORAL = "#D94F4F"
AMBER = "#E09F3E"
SLATE = "#64748B"
LIGHT_BG = "#F8FAFC"
GRID = "#E2E8F0"

plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.edgecolor": "#CBD5E1",
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.7,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "axes.labelsize": 10,
})


def welch_diff(x_treat, x_ctrl, name="", n_boot=0, seed=42):
    x_t = np.asarray(x_treat, dtype=float)
    x_c = np.asarray(x_ctrl, dtype=float)
    m_t, m_c = x_t.mean(), x_c.mean()
    v_t, v_c = x_t.var(ddof=1), x_c.var(ddof=1)
    n_t, n_c = len(x_t), len(x_c)
    diff = m_t - m_c
    se = np.sqrt(v_t / n_t + v_c / n_c)
    if se == 0:
        t_stat, p_val, df_w = 0.0, 1.0, float(n_t + n_c - 2)
    else:
        t_stat = diff / se
        num = (v_t / n_t + v_c / n_c) ** 2
        den = ((v_t / n_t) ** 2) / (n_t - 1) + ((v_c / n_c) ** 2) / (n_c - 1)
        df_w = num / den
        p_val = float(2 * stats.t.sf(abs(t_stat), df_w))
    crit = stats.t.ppf(0.975, df_w)
    ci_low, ci_high = diff - crit * se, diff + crit * se
    lift_pct = (diff / m_c * 100.0) if m_c != 0 else np.nan
    pooled_sd = np.sqrt(((n_t - 1) * v_t + (n_c - 1) * v_c) / (n_t + n_c - 2))
    smd = diff / pooled_sd if pooled_sd > 0 else 0.0
    out = {
        "metric": name,
        "treat_mean": round(float(m_t), 4),
        "ctrl_mean": round(float(m_c), 4),
        "diff": round(float(diff), 4),
        "se": round(float(se), 4),
        "ci_95_low": round(float(ci_low), 4),
        "ci_95_high": round(float(ci_high), 4),
        "lift_pct": round(float(lift_pct), 2) if np.isfinite(lift_pct) else None,
        "t_stat": round(float(t_stat), 3),
        "p_value": float(p_val),
        "smd": round(float(smd), 4),
        "n_treat": int(n_t),
        "n_ctrl": int(n_c),
    }
    if n_boot > 0:
        rng = np.random.default_rng(seed)
        boots = np.empty(n_boot)
        for i in range(n_boot):
            bt = rng.choice(x_t, size=n_t, replace=True).mean()
            bc = rng.choice(x_c, size=n_c, replace=True).mean()
            boots[i] = (bt / bc - 1.0) * 100.0 if bc != 0 else np.nan
        out["lift_ci_95_low"] = round(float(np.nanpercentile(boots, 2.5)), 2)
        out["lift_ci_95_high"] = round(float(np.nanpercentile(boots, 97.5)), 2)
    return out


def prop_diff(k_t, n_t, k_c, n_c, name=""):
    p_t = k_t / n_t
    p_c = k_c / n_c
    diff = p_t - p_c
    se_unpooled = np.sqrt(p_t * (1 - p_t) / n_t + p_c * (1 - p_c) / n_c)
    p_pool = (k_t + k_c) / (n_t + n_c)
    se_pool = np.sqrt(p_pool * (1 - p_pool) * (1 / n_t + 1 / n_c))
    z = diff / se_pool if se_pool > 0 else 0.0
    p_val = float(2 * stats.norm.sf(abs(z)))
    ci_low, ci_high = diff - 1.96 * se_unpooled, diff + 1.96 * se_unpooled
    return {
        "metric": name,
        "treat_mean": round(float(p_t), 6),
        "ctrl_mean": round(float(p_c), 6),
        "diff": round(float(diff), 6),
        "se": round(float(se_unpooled), 6),
        "ci_95_low": round(float(ci_low), 6),
        "ci_95_high": round(float(ci_high), 6),
        "lift_pct": round(float((p_t / p_c - 1) * 100), 2) if p_c > 0 else None,
        "t_stat": round(float(z), 3),
        "p_value": p_val,
        "n_treat": int(n_t),
        "n_ctrl": int(n_c),
    }


def run_12_questions(conn):
    sql_text = SQL_PATH.read_text(encoding="utf-8")
    # Split on -- Q<N>: blocks safely
    blocks = []
    current_label = None
    buf = []
    for line in sql_text.splitlines():
        if line.strip().startswith("-- Q") and ":" in line:
            if current_label and buf:
                q_sql = "\n".join(buf).strip()
                if q_sql:
                    blocks.append((current_label, q_sql))
            current_label = line.strip().lstrip("- ").strip()
            buf = []
        elif current_label is not None:
            buf.append(line)
    if current_label and buf:
        q_sql = "\n".join(buf).strip()
        if q_sql:
            blocks.append((current_label, q_sql))

    results = {}
    print("=== M3: THE 12 BUSINESS QUESTIONS ===")
    for label, q_sql in blocks:
        # Execute only the SQL statements (strip trailing comments)
        df = pd.read_sql_query(q_sql, conn)
        qid = label.split(":")[0].strip()
        results[qid] = {
            "question": label,
            "sql": q_sql,
            "rows": df.to_dict(orient="records"),
        }
        print(f"\n[{label}]")
        print(df.to_string(index=False))
    return results


def unit_economics(orders, store_nights):
    sl = orders[orders["since_launch"] == 1].copy()

    def summarize(grp_df, is_night_scope="mixed"):
        n = len(grp_df)
        gmv = grp_df["gmv"].sum()
        disc = grp_df["discount"].sum()
        ref = grp_df["refund_amount"].sum()
        net_gmv = grp_df["net_gmv"].sum()
        goods_m = grp_df["goods_margin"].sum()
        del_fee = grp_df["delivery_fee"].sum()
        net_rev = grp_df["net_revenue"].sum()
        rider = grp_df["rider_cost"].sum()
        pack = grp_df["packaging_cost"].sum()
        store = grp_df["night_store_cost_alloc"].sum()
        cm = net_rev - rider - pack - store
        cm_adj = grp_df["contribution_margin_after_refund"].sum()
        return pd.Series({
            "orders": n,
            "aov_gmv": gmv / n,
            "discount_per_order": disc / n,
            "refund_per_order": ref / n,
            "net_gmv_per_order": net_gmv / n,
            "goods_margin_per_order": goods_m / n,
            "delivery_fee_per_order": del_fee / n,
            "net_rev_per_order": net_rev / n,
            "rider_cost_per_order": rider / n,
            "packaging_per_order": pack / n,
            "store_cost_per_order": store / n,
            "cm_before_store_per_order": (net_rev - rider - pack) / n,
            "cm_per_order": cm / n,
            "cm_after_refund_per_order": cm_adj / n,
            "total_gmv": gmv,
            "total_net_gmv": net_gmv,
            "total_net_rev": net_rev,
            "total_store_cost": store,
            "total_cm": cm,
            "total_cm_after_refund": cm_adj,
            "on_time_pct": grp_df["is_on_time"].mean() * 100,
            "refund_rate_gmv_pct": ref / gmv * 100 if gmv > 0 else 0,
            "promo_rate_pct": (grp_df["promo_code"] != "").mean() * 100,
        })

    # 1. Night vs Day
    ue_day_type = sl.groupby("day_type").apply(summarize, include_groups=False).reset_index()
    ue_day_type.to_csv(TABLES / "ue_by_day_type.csv", index=False)

    # 2. Hour band
    band_order = [
        "00-04 Night",
        "06-12 Morning",
        "12-17 Afternoon",
        "17-22 Evening Peak",
        "22-24 Late Evening",
    ]
    ue_band = sl.groupby("hour_band").apply(summarize, include_groups=False).reset_index()
    ue_band["sort_idx"] = ue_band["hour_band"].map({b: i for i, b in enumerate(band_order)})
    ue_band = ue_band.sort_values("sort_idx").drop(columns=["sort_idx"])
    ue_band.to_csv(TABLES / "ue_by_hour_band.csv", index=False)

    # 3. Exact hour IST
    ue_hour = sl.groupby("hour_ist").apply(summarize, include_groups=False).reset_index()
    ue_hour.to_csv(TABLES / "ue_by_hour.csv", index=False)

    # 4. City x day_type
    ue_city_dt = sl.groupby(["city", "day_type"]).apply(summarize, include_groups=False).reset_index()
    ue_city_dt.to_csv(TABLES / "ue_by_city_day_type.csv", index=False)

    # 5. City x hour_band
    ue_city_band = sl.groupby(["city", "hour_band"]).apply(summarize, include_groups=False).reset_index()
    ue_city_band["sort_idx"] = ue_city_band["hour_band"].map({b: i for i, b in enumerate(band_order)})
    ue_city_band = ue_city_band.sort_values(["city", "sort_idx"]).drop(columns=["sort_idx"])
    ue_city_band.to_csv(TABLES / "ue_by_city_hour_band.csv", index=False)

    # 6. Night weekly trend (W9..W16)
    ue_night_week = (
        sl[sl["is_night"] == 1]
        .groupby(["week_num", "week_label", "week_start_ist"])
        .apply(summarize, include_groups=False)
        .reset_index()
    )
    ue_night_week.to_csv(TABLES / "ue_night_by_week.csv", index=False)

    # 7. Store-level night economics + break-even calculation
    night_sl = sl[sl["is_night"] == 1]
    ue_store = night_sl.groupby(["city", "store_id"]).apply(summarize, include_groups=False).reset_index()
    ue_store["store_nights"] = 56
    ue_store["orders_per_store_night"] = ue_store["orders"] / 56.0
    ue_store["breakeven_orders_per_sn"] = np.where(
        ue_store["cm_before_store_per_order"] > 0,
        2300.0 / ue_store["cm_before_store_per_order"],
        np.nan,
    )
    ue_store.to_csv(TABLES / "ue_night_by_store.csv", index=False)

    # 8. City break-even & delivery fee scenario (all charged Rs 25 vs current mix)
    night_city = ue_city_dt[ue_city_dt["day_type"] == "night"].copy()
    night_city["stores"] = 4
    night_city["store_nights"] = 4 * 56
    night_city["orders_per_store_night"] = night_city["orders"] / (4 * 56)
    night_city["breakeven_orders_per_sn"] = 2300.0 / night_city["cm_before_store_per_order"]
    night_city["orders_gap_pct"] = (
        (night_city["breakeven_orders_per_sn"] / night_city["orders_per_store_night"] - 1.0) * 100
    )
    night_city.to_csv(TABLES / "ue_night_city_breakeven.csv", index=False)

    # Scenario table: what does it take to make night orders margin-positive?
    total_night = ue_day_type[ue_day_type["day_type"] == "night"].iloc[0]
    n_night = total_night["orders"]
    total_sn = len(store_nights)  # 896
    cm_pre_store = total_night["cm_before_store_per_order"]
    be_orders_sn = 2300.0 / cm_pre_store

    # Full Rs 25 fee (no waiver) — assuming same volume (pure price impact ceiling)
    night_free = night_sl[night_sl["delivery_fee"] == 0]
    rev_lift_no_waiver = len(night_free) * 25.0
    # Drop NIGHT15 promo
    disc_night = night_sl["discount"].sum()
    gm_saved_no_promo = 0.22 * disc_night
    # Close Gurugram & Hyderabad night ops (8 stores)
    bm_night = night_sl[night_sl["city"].isin(["Bengaluru", "Mumbai"])]
    bm_cm = bm_night["contribution_margin"].sum()
    # Close night hours 02-04 (only keep 00-02)
    h01 = night_sl[night_sl["hour_ist"].isin([0, 1])]
    # Assume 2 hours = half store fixed cost (Rs 1,150/store-night)
    cm_00_02_half_store = h01["cm_before_store"].sum() - (total_sn * 1150.0)
    # Charge Rs 25 fee + drop NIGHT15 + keep only BLR/MUM
    bm_no_waiver_no_promo = (
        bm_night["net_revenue"].sum()
        + (bm_night["delivery_fee"] == 0).sum() * 25.0
        + 0.22 * bm_night["discount"].sum()
        - bm_night["rider_cost"].sum()
        - bm_night["packaging_cost"].sum()
        - (8 * 56 * 2300.0)
    )
    # Also compute CM if store-night cost scaled only for orders with AOV>500 / min basket
    # Pure AOV sensitivity
    scenarios = pd.DataFrame([
        {"scenario": "Baseline (Actual W9-W16)", "stores_open": 16, "orders": int(n_night),
         "orders_per_sn": round(n_night / total_sn, 1),
         "cm_per_order": round(total_night["cm_per_order"], 2),
         "total_cm_8w_inr": round(total_night["total_cm"], 0),
         "annualized_cm_inr": round(total_night["total_cm"] * 6.5, 0)},
        {"scenario": "Remove free-delivery waiver (Rs 25 fee, constant vol)", "stores_open": 16, "orders": int(n_night),
         "orders_per_sn": round(n_night / total_sn, 1),
         "cm_per_order": round((total_night["total_cm"] + rev_lift_no_waiver) / n_night, 2),
         "total_cm_8w_inr": round(total_night["total_cm"] + rev_lift_no_waiver, 0),
         "annualized_cm_inr": round((total_night["total_cm"] + rev_lift_no_waiver) * 6.5, 0)},
        {"scenario": "Remove waiver + drop NIGHT15 promo (constant vol)", "stores_open": 16, "orders": int(n_night),
         "orders_per_sn": round(n_night / total_sn, 1),
         "cm_per_order": round((total_night["total_cm"] + rev_lift_no_waiver + gm_saved_no_promo) / n_night, 2),
         "total_cm_8w_inr": round(total_night["total_cm"] + rev_lift_no_waiver + gm_saved_no_promo, 0),
         "annualized_cm_inr": round((total_night["total_cm"] + rev_lift_no_waiver + gm_saved_no_promo) * 6.5, 0)},
        {"scenario": "BLR + MUM only (close GUR & HYD nights)", "stores_open": 8, "orders": int(len(bm_night)),
         "orders_per_sn": round(len(bm_night) / (8 * 56), 1),
         "cm_per_order": round(bm_cm / len(bm_night), 2),
         "total_cm_8w_inr": round(bm_cm, 0),
         "annualized_cm_inr": round(bm_cm * 6.5, 0)},
        {"scenario": "BLR + MUM only + Rs 25 fee + no NIGHT15 (constant vol)", "stores_open": 8, "orders": int(len(bm_night)),
         "orders_per_sn": round(len(bm_night) / (8 * 56), 1),
         "cm_per_order": round(bm_no_waiver_no_promo / len(bm_night), 2),
         "total_cm_8w_inr": round(bm_no_waiver_no_promo, 0),
         "annualized_cm_inr": round(bm_no_waiver_no_promo * 6.5, 0)},
        {"scenario": "Trim window to 00-02 IST (if store cost halves to Rs 1,150)", "stores_open": 16, "orders": int(len(h01)),
         "orders_per_sn": round(len(h01) / total_sn, 1),
         "cm_per_order": round(cm_00_02_half_store / len(h01), 2),
         "total_cm_8w_inr": round(cm_00_02_half_store, 0),
         "annualized_cm_inr": round(cm_00_02_half_store * 6.5, 0)},
    ])
    scenarios.to_csv(TABLES / "ue_scenarios.csv", index=False)

    # Also compute exact break-even orders/store-night at Rs 25 fee (with & without NIGHT15)
    cm_pre_full_fee = (
        (night_sl["net_revenue"].sum() + rev_lift_no_waiver - night_sl["rider_cost"].sum() - night_sl["packaging_cost"].sum()) / n_night
    )
    be_full_fee = 2300.0 / cm_pre_full_fee

    print("\n=== M2: UNIT ECONOMICS SUMMARY (SINCE LAUNCH) ===")
    print(ue_day_type[["day_type", "orders", "aov_gmv", "net_rev_per_order", "rider_cost_per_order",
                       "packaging_per_order", "store_cost_per_order", "cm_before_store_per_order",
                       "cm_per_order", "cm_after_refund_per_order", "total_cm"]].round(2).to_string(index=False))
    print("\n--- By Hour Band ---")
    print(ue_band[["hour_band", "orders", "aov_gmv", "net_rev_per_order", "rider_cost_per_order",
                   "store_cost_per_order", "cm_before_store_per_order", "cm_per_order", "total_cm"]].round(2).to_string(index=False))
    print("\n--- Night Break-Even by City ---")
    print(night_city[["city", "orders", "orders_per_store_night", "cm_before_store_per_order",
                      "store_cost_per_order", "cm_per_order", "breakeven_orders_per_sn", "orders_gap_pct", "total_cm"]].round(2).to_string(index=False))
    print(f"\nOverall night break-even: {be_orders_sn:.1f} orders/store-night (actual: {n_night/total_sn:.1f})")
    print(f"At Rs 25 fee (no waiver): CM before store = Rs {cm_pre_full_fee:.2f}/order -> break-even = {be_full_fee:.1f} orders/store-night")
    print("\n--- Profitability Scenarios (Illustrative) ---")
    print(scenarios.to_string(index=False))

    return {
        "ue_day_type": ue_day_type,
        "ue_band": ue_band,
        "ue_hour": ue_hour,
        "ue_city_dt": ue_city_dt,
        "ue_night_week": ue_night_week,
        "ue_store": ue_store,
        "night_city_be": night_city,
        "scenarios": scenarios,
        "breakeven_overall": round(float(be_orders_sn), 2),
        "breakeven_full_fee": round(float(be_full_fee), 2),
    }


def experiment_analysis(orders, customers, exp):
    # Master user table: 42,000 assigned users
    users = customers.merge(exp, on="customer_id", how="inner")
    users["signup_days"] = (pd.Timestamp("2026-09-28") - pd.to_datetime(users["signup_date"])).dt.days
    assert len(users) == 42000

    # Pre-launch user metrics (W1-W8)
    pre = orders[orders["since_launch"] == 0]
    pre_u = pre.groupby("customer_id", as_index=False).agg(
        pre_orders=("order_id", "count"),
        pre_gmv=("gmv", "sum"),
        pre_disc=("discount", "sum"),
        pre_on_time=("is_on_time", "mean"),
    )

    # Post-launch day user metrics (W9-W16)
    post_d = orders[(orders["since_launch"] == 1) & (orders["is_night"] == 0)]
    post_d_u = post_d.groupby("customer_id", as_index=False).agg(
        post_day_orders=("order_id", "count"),
        post_day_gmv=("gmv", "sum"),
        post_day_cm=("contribution_margin", "sum"),
    )

    # Post-launch night user metrics (W9-W16)
    post_n = orders[(orders["since_launch"] == 1) & (orders["is_night"] == 1)]
    post_n_u = post_n.groupby("customer_id", as_index=False).agg(
        post_night_orders=("order_id", "count"),
        post_night_gmv=("gmv", "sum"),
        post_night_net_gmv=("net_gmv", "sum"),
        post_night_net_rev=("net_revenue", "sum"),
        post_night_fee=("delivery_fee", "sum"),
        post_night_cm_pre_store=("cm_before_store", "sum"),
        post_night_cm=("contribution_margin", "sum"),
        post_night_cm_adj=("contribution_margin_after_refund", "sum"),
    )

    u = users.merge(pre_u, on="customer_id", how="left").merge(post_d_u, on="customer_id", how="left").merge(post_n_u, on="customer_id", how="left")
    fill_zero = [
        "pre_orders", "pre_gmv", "pre_disc",
        "post_day_orders", "post_day_gmv", "post_day_cm",
        "post_night_orders", "post_night_gmv", "post_night_net_gmv",
        "post_night_net_rev", "post_night_fee", "post_night_cm_pre_store",
        "post_night_cm", "post_night_cm_adj",
    ]
    for c in fill_zero:
        u[c] = u[c].fillna(0.0)
    u["converted_night"] = (u["post_night_orders"] >= 1).astype(int)
    u["repeat_night"] = (u["post_night_orders"] >= 2).astype(int)
    u["total_post_orders"] = u["post_day_orders"] + u["post_night_orders"]
    u["total_post_cm"] = u["post_day_cm"] + u["post_night_cm"]

    # Check treatment compliance! (Did free_delivery users ever pay Rs 25 at night, or control pay Rs 0?)
    compliance = pd.crosstab(post_n["experiment_group"], post_n["delivery_fee"])

    # 1. SRM check (50/50 split)
    counts = u["experiment_group"].value_counts()
    n_t, n_c = int(counts["free_delivery"]), int(counts["control"])
    chi2_srm, p_srm = stats.chisquare([n_t, n_c], [len(u) / 2, len(u) / 2])

    # 2. Covariate balance
    city_ct = pd.crosstab(u["city"], u["experiment_group"])
    chi2_city, p_city, _, _ = stats.chi2_contingency(city_ct)

    t_df = u[u["experiment_group"] == "free_delivery"]
    c_df = u[u["experiment_group"] == "control"]

    balance_rows = [
        welch_diff(t_df["signup_days"], c_df["signup_days"], "Account age (days at launch)"),
        welch_diff(t_df["pre_orders"], c_df["pre_orders"], "Pre-launch orders/user (W1-W8)"),
        welch_diff(t_df["pre_gmv"], c_df["pre_gmv"], "Pre-launch GMV/user (W1-W8, INR)"),
        welch_diff(
            t_df.loc[t_df["pre_orders"] > 0, "pre_on_time"],
            c_df.loc[c_df["pre_orders"] > 0, "pre_on_time"],
            "Pre-launch on-time rate (active users)",
        ),
        welch_diff(
            t_df.loc[t_df["pre_orders"] > 0, "pre_gmv"] / t_df.loc[t_df["pre_orders"] > 0, "pre_orders"],
            c_df.loc[c_df["pre_orders"] > 0, "pre_gmv"] / c_df.loc[c_df["pre_orders"] > 0, "pre_orders"],
            "Pre-launch AOV (active users, INR)",
        ),
    ]
    balance_df = pd.DataFrame(balance_rows)
    balance_df.to_csv(TABLES / "exp_balance.csv", index=False)

    # 3. Treatment Effects (ITT + Conditional + Order-level)
    t_conv = t_df[t_df["converted_night"] == 1]
    c_conv = c_df[c_df["converted_night"] == 1]
    t_ord = post_n[post_n["experiment_group"] == "free_delivery"]
    c_ord = post_n[post_n["experiment_group"] == "control"]

    effects = [
        prop_diff(t_df["converted_night"].sum(), n_t, c_df["converted_night"].sum(), n_c,
                  "Night conversion rate (ITT, >=1 order)"),
        welch_diff(t_df["post_night_orders"], c_df["post_night_orders"],
                   "Night orders / assigned user (ITT)", n_boot=2000),
        welch_diff(t_conv["post_night_orders"], c_conv["post_night_orders"],
                   "Night orders / night converter (frequency)"),
        prop_diff(t_conv["repeat_night"].sum(), len(t_conv), c_conv["repeat_night"].sum(), len(c_conv),
                  "Night repeat rate (>=2 orders | converter)"),
        welch_diff(t_ord["gmv"], c_ord["gmv"],
                   "Night AOV (GMV / order, INR)"),
        welch_diff(t_df["post_night_gmv"], c_df["post_night_gmv"],
                   "Night GMV / assigned user (ITT, INR)"),
        welch_diff(t_ord["cm_before_store"], c_ord["cm_before_store"],
                   "Night CM before store / order (INR)"),
        welch_diff(t_ord["contribution_margin"], c_ord["contribution_margin"],
                   "Night CM (after store cost) / order (INR)"),
        welch_diff(t_df["post_night_cm_pre_store"], c_df["post_night_cm_pre_store"],
                   "Night CM before store / assigned user (ITT, INR)"),
        welch_diff(t_df["post_night_cm"], c_df["post_night_cm"],
                   "Night CM (after store cost) / assigned user (ITT, INR)"),
        welch_diff(t_df["post_day_orders"], c_df["post_day_orders"],
                   "Day orders / assigned user (halo/cannib., ITT)"),
        welch_diff(t_df["total_post_orders"], c_df["total_post_orders"],
                   "Total (day+night) orders / assigned user (ITT)"),
        welch_diff(t_df["total_post_cm"], c_df["total_post_cm"],
                   "Total (day+night) CM / assigned user (ITT, INR)"),
    ]
    effects_df = pd.DataFrame(effects)
    effects_df.to_csv(TABLES / "exp_effects.csv", index=False)

    # Incremental economics of the waiver!
    inc_orders = len(t_ord) - len(c_ord) * (n_t / n_c)
    waived_fee_total = (t_ord["delivery_fee"] == 0).sum() * 25.0
    t_cm_pre = t_ord["cm_before_store"].sum()
    c_cm_pre_scaled = c_ord["cm_before_store"].sum() * (n_t / n_c)
    inc_cm_pre = t_cm_pre - c_cm_pre_scaled
    # Note: per incremental order
    inc_cm_per_inc_order = inc_cm_pre / inc_orders if inc_orders != 0 else np.nan
    # Wait: compute marginal cost of waiver = fee lost on baseline orders vs margin gained on incremental orders
    c_orders_scaled = len(c_ord) * (n_t / n_c)
    fee_loss_on_baseline = c_orders_scaled * 25.0
    avg_margin_free_order = t_ord["cm_before_store"].mean()
    gain_on_incremental = inc_orders * avg_margin_free_order

    # 4. Novelty effect: week-by-week (W9..W16, i.e., week_since_launch 1..8)
    weekly_rows = []
    for wk in range(1, 9):
        sub = post_n[post_n["week_since_launch"] == wk]
        st = sub[sub["experiment_group"] == "free_delivery"]
        sc = sub[sub["experiment_group"] == "control"]
        ut = st.groupby("customer_id").size().reindex(t_df["customer_id"], fill_value=0).to_numpy()
        uc = sc.groupby("customer_id").size().reindex(c_df["customer_id"], fill_value=0).to_numpy()
        res = welch_diff(ut, uc, f"Week {wk} (W{wk+8:02d})")
        conv_t = (ut >= 1).mean() * 100
        conv_c = (uc >= 1).mean() * 100
        weekly_rows.append({
            "week_since_launch": wk,
            "week_label": f"W{wk+8:02d}",
            "week_start": sub["week_start_ist"].iloc[0],
            "treat_orders": int(len(st)),
            "ctrl_orders": int(len(sc)),
            "treat_orders_per_user": res["treat_mean"],
            "ctrl_orders_per_user": res["ctrl_mean"],
            "diff": res["diff"],
            "ci_95_low": res["ci_95_low"],
            "ci_95_high": res["ci_95_high"],
            "lift_pct": res["lift_pct"],
            "p_value": res["p_value"],
            "treat_conv_pct": round(conv_t, 3),
            "ctrl_conv_pct": round(conv_c, 3),
            "treat_aov": round(st["gmv"].mean(), 2),
            "ctrl_aov": round(sc["gmv"].mean(), 2),
            "treat_cm_pre_store": round(st["cm_before_store"].mean(), 2),
            "ctrl_cm_pre_store": round(sc["cm_before_store"].mean(), 2),
        })
    weekly_df = pd.DataFrame(weekly_rows)
    weekly_df.to_csv(TABLES / "exp_weekly_novelty.csv", index=False)

    # Formal trend test on weekly lift % & early (W1-W2) vs late (W5-W8)
    slope_lift, intercept_lift, r_lift, p_slope_lift, se_slope = stats.linregress(
        weekly_df["week_since_launch"], weekly_df["lift_pct"]
    )
    # Also OLS with user-week panel interaction term (treat * week)
    early_mask = post_n["week_since_launch"].isin([1, 2])
    late_mask = post_n["week_since_launch"].isin([5, 6, 7, 8])
    def period_lift(mask, label):
        sub = post_n[mask]
        n_wks = sub["week_since_launch"].nunique()
        st = sub[sub["experiment_group"] == "free_delivery"].groupby("customer_id").size().reindex(t_df["customer_id"], fill_value=0).to_numpy() / n_wks
        sc = sub[sub["experiment_group"] == "control"].groupby("customer_id").size().reindex(c_df["customer_id"], fill_value=0).to_numpy() / n_wks
        return welch_diff(st, sc, label)

    early_res = period_lift(early_mask, "Early (W9-W10, launch wks 1-2)")
    mid_res = period_lift(post_n["week_since_launch"].isin([3, 4]), "Mid (W11-W12, launch wks 3-4)")
    late_res = period_lift(late_mask, "Late (W13-W16, launch wks 5-8)")

    # City-level heterogeneous treatment effect
    city_rows = []
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        ut = u[(u["city"] == city) & (u["experiment_group"] == "free_delivery")]
        uc = u[(u["city"] == city) & (u["experiment_group"] == "control")]
        r_ord = welch_diff(ut["post_night_orders"], uc["post_night_orders"], f"{city} night orders/user")
        r_cm = welch_diff(ut["post_night_cm_pre_store"], uc["post_night_cm_pre_store"], f"{city} night CM pre-store/user")
        city_rows.append({
            "city": city,
            "n_treat": len(ut),
            "n_ctrl": len(uc),
            "treat_orders_per_user": r_ord["treat_mean"],
            "ctrl_orders_per_user": r_ord["ctrl_mean"],
            "lift_pct": r_ord["lift_pct"],
            "p_value": r_ord["p_value"],
            "cm_pre_store_diff_per_user": r_cm["diff"],
            "cm_pre_store_p": r_cm["p_value"],
        })
    city_hte_df = pd.DataFrame(city_rows)
    city_hte_df.to_csv(TABLES / "exp_city_hte.csv", index=False)

    print("\n=== M4: EXPERIMENT READOUT ===")
    print(f"SRM: free_delivery={n_t:,}, control={n_c:,}, chi2={chi2_srm:.4f}, p={p_srm:.4f}")
    print(f"City balance chi2={chi2_city:.4f}, p={p_city:.4f}")
    print("Compliance (delivery_fee by group at night):")
    print(compliance.to_string())
    print("\n--- Covariate Balance ---")
    print(balance_df[["metric", "treat_mean", "ctrl_mean", "diff", "smd", "p_value"]].to_string(index=False))
    print("\n--- Treatment Effects ---")
    print(effects_df[["metric", "treat_mean", "ctrl_mean", "diff", "ci_95_low", "ci_95_high", "lift_pct", "p_value"]].to_string(index=False))
    print(f"\nIncremental economics (free_delivery vs scaled control):")
    print(f"  Baseline scaled control orders: {c_orders_scaled:.1f}, Treatment orders: {len(t_ord)}, Incremental orders: {inc_orders:.1f}")
    print(f"  Fee lost on baseline orders: Rs {fee_loss_on_baseline:,.0f}")
    print(f"  CM (pre-store) gained on incremental orders: Rs {gain_on_incremental:,.0f} (avg Rs {avg_margin_free_order:.2f}/order)")
    print(f"  Net CM (pre-store) impact of waiver: Rs {inc_cm_pre:,.0f} (Rs {inc_cm_per_inc_order:.2f} per incremental order)")
    print("\n--- Weekly Novelty Effect ---")
    print(weekly_df[["week_label", "treat_orders_per_user", "ctrl_orders_per_user", "lift_pct", "p_value", "treat_conv_pct", "ctrl_conv_pct"]].to_string(index=False))
    print(f"Linear trend in lift % over W1..W8: slope={slope_lift:.3f} pp/wk, r={r_lift:.3f}, p={p_slope_lift:.4f}")
    print(f"Early (W1-2) lift: {early_res['lift_pct']}% | Mid (W3-4): {mid_res['lift_pct']}% | Late (W5-8): {late_res['lift_pct']}%")
    print("\n--- City HTE ---")
    print(city_hte_df.to_string(index=False))

    return {
        "srm": {"n_treat": n_t, "n_ctrl": n_c, "chi2": round(float(chi2_srm), 4), "p_value": round(float(p_srm), 4)},
        "city_balance": {"chi2": round(float(chi2_city), 4), "p_value": round(float(p_city), 4)},
        "compliance": compliance.to_dict(),
        "balance": balance_df,
        "effects": effects_df,
        "weekly": weekly_df,
        "novelty_trend": {
            "slope_pp_per_week": round(float(slope_lift), 3),
            "r": round(float(r_lift), 3),
            "p_value": round(float(p_slope_lift), 4),
            "early_w1_2": early_res,
            "mid_w3_4": mid_res,
            "late_w5_8": late_res,
        },
        "city_hte": city_hte_df,
        "incremental_econ": {
            "scaled_ctrl_orders": round(float(c_orders_scaled), 1),
            "treat_orders": int(len(t_ord)),
            "incremental_orders": round(float(inc_orders), 1),
            "fee_loss_baseline_inr": round(float(fee_loss_on_baseline), 2),
            "cm_gain_incremental_inr": round(float(gain_on_incremental), 2),
            "net_cm_pre_store_delta_inr": round(float(inc_cm_pre), 2),
            "net_cm_per_incremental_order_inr": round(float(inc_cm_per_inc_order), 2),
        },
        "users_df": u,
    }


def bonus_day_halo_analysis(users_df):
    """
    Bonus 1: Do night users order more during the day too?
    Critically separates correlation (selection bias!) from causality (DiD + randomized ITT)!
    """
    u = users_df.copy()
    u["is_night_user"] = (u["post_night_orders"] >= 1).astype(int)
    u["is_repeat_night"] = (u["post_night_orders"] >= 2).astype(int)
    u["delta_day_orders"] = u["post_day_orders"] - u["pre_orders"]
    u["delta_day_gmv"] = u["post_day_gmv"] - u["pre_gmv"]

    nu = u[u["is_night_user"] == 1]
    non = u[u["is_night_user"] == 0]

    # 1. Naive comparison (POST day orders) — HUGE selection bias warning!
    naive = welch_diff(nu["post_day_orders"], non["post_day_orders"], "Naive post day orders/user")
    # 2. Pre-period baseline difference (proves night users were ALREADY heavier day shoppers!)
    pre_base = welch_diff(nu["pre_orders"], non["pre_orders"], "Pre-launch day orders/user (W1-W8)")
    # 3. Difference-in-Differences (delta = post_day - pre_day)
    did = welch_diff(nu["delta_day_orders"], non["delta_day_orders"], "DiD: (Post Day - Pre Day) orders/user")
    did_gmv = welch_diff(nu["delta_day_gmv"], non["delta_day_gmv"], "DiD: (Post Day - Pre Day) GMV/user")
    # 4. Randomized ITT check: free_delivery (more night orders!) vs control on delta_day_orders
    t_df = u[u["experiment_group"] == "free_delivery"]
    c_df = u[u["experiment_group"] == "control"]
    itt_delta = welch_diff(t_df["delta_day_orders"], c_df["delta_day_orders"], "ITT DiD: free_delivery vs control delta day orders")
    # 5. Repeat vs 1x night vs 0x night
    seg_rows = []
    for seg_name, mask in [
        ("0 night orders", u["post_night_orders"] == 0),
        ("1 night order", u["post_night_orders"] == 1),
        ("2+ night orders", u["post_night_orders"] >= 2),
    ]:
        s = u[mask]
        seg_rows.append({
            "segment": seg_name,
            "users": int(len(s)),
            "pre_day_orders_per_user": round(s["pre_orders"].mean(), 3),
            "post_day_orders_per_user": round(s["post_day_orders"].mean(), 3),
            "delta_day_orders": round(s["delta_day_orders"].mean(), 3),
            "delta_day_pct": round((s["post_day_orders"].mean() / s["pre_orders"].mean() - 1) * 100, 2),
            "post_night_orders_per_user": round(s["post_night_orders"].mean(), 3),
        })
    seg_df = pd.DataFrame(seg_rows)
    seg_df.to_csv(TABLES / "bonus_halo_segments.csv", index=False)

    # 6. Pre-order stratified check (comparing users with IDENTICAL pre-launch activity!)
    u["pre_bucket"] = pd.cut(u["pre_orders"], bins=[-1, 0, 2, 4, 6, 100], labels=["0", "1-2", "3-4", "5-6", "7+"])
    strat = (
        u.groupby(["pre_bucket", "is_night_user"], observed=True)
        .agg(users=("customer_id", "count"), pre_avg=("pre_orders", "mean"),
             post_day_avg=("post_day_orders", "mean"), delta=("delta_day_orders", "mean"))
        .reset_index()
    )
    strat.to_csv(TABLES / "bonus_halo_stratified.csv", index=False)

    print("\n=== BONUS 1: DO NIGHT USERS ORDER MORE DURING THE DAY TOO? ===")
    print(seg_df.to_string(index=False))
    print(f"\nNaive Post Day diff (night - non-night): {naive['diff']:+.3f} ({naive['lift_pct']:+.2f}%, p={naive['p_value']:.2e})")
    print(f"Pre-launch baseline diff (W1-W8):        {pre_base['diff']:+.3f} ({pre_base['lift_pct']:+.2f}%, p={pre_base['p_value']:.2e})")
    print(f"DiD (Post-Pre delta diff):               {did['diff']:+.3f} (95% CI [{did['ci_95_low']:+.3f}, {did['ci_95_high']:+.3f}], p={did['p_value']:.4f})")
    print(f"DiD GMV/user:                            Rs {did_gmv['diff']:+.2f} (p={did_gmv['p_value']:.4f})")
    print(f"Causal ITT DiD (free_deliv vs ctrl):     {itt_delta['diff']:+.4f} (95% CI [{itt_delta['ci_95_low']:+.4f}, {itt_delta['ci_95_high']:+.4f}], p={itt_delta['p_value']:.4f})")

    return {
        "naive": naive,
        "pre_baseline": pre_base,
        "did_orders": did,
        "did_gmv": did_gmv,
        "itt_did": itt_delta,
        "segments": seg_df,
        "stratified": strat,
    }


def bonus_forecast(orders):
    """
    Bonus 2: 4-week night demand forecast (W17-W20: 2026-11-23 to 2026-12-20).
    Uses OLS trend + day-of-week seasonality on daily night orders (56 days),
    validated with a 14-day holdout backtest (W15-W16).
    """
    night = orders[(orders["since_launch"] == 1) & (orders["is_night"] == 1)].copy()
    daily = (
        night.groupby("order_date_ist", as_index=False)
        .agg(night_orders=("order_id", "count"), night_gmv=("gmv", "sum"))
        .sort_values("order_date_ist")
        .reset_index(drop=True)
    )
    daily["date"] = pd.to_datetime(daily["order_date_ist"])
    daily["t"] = np.arange(len(daily), dtype=float)
    daily["dow"] = daily["date"].dt.dayofweek  # 0=Mon .. 6=Sun

    # Design matrix: intercept + trend t + 6 day-of-week dummies
    def make_X(t_arr, dow_arr):
        cols = [np.ones_like(t_arr), t_arr]
        for d in range(1, 7):
            cols.append((dow_arr == d).astype(float))
        return np.column_stack(cols)

    # Backtest: train on first 42 days (W9-W14), test on last 14 days (W15-W16)
    X_all = make_X(daily["t"].to_numpy(), daily["dow"].to_numpy())
    y_all = daily["night_orders"].to_numpy(dtype=float)

    train_n = 42
    X_tr, y_tr = X_all[:train_n], y_all[:train_n]
    X_te, y_te = X_all[train_n:], y_all[train_n:]
    beta_bt, *_ = np.linalg.lstsq(X_tr, y_tr, rcond=None)
    pred_te = X_te @ beta_bt
    bt_mape = float(np.mean(np.abs((y_te - pred_te) / y_te)) * 100)
    bt_rmse = float(np.sqrt(np.mean((y_te - pred_te) ** 2)))
    bt_mae = float(np.mean(np.abs(y_te - pred_te)))

    # Fit on full 56 days
    beta, *_ = np.linalg.lstsq(X_all, y_all, rcond=None)
    fitted = X_all @ beta
    resid = y_all - fitted
    n_obs, p_cols = X_all.shape
    sigma2 = np.sum(resid ** 2) / (n_obs - p_cols)
    cov_beta = sigma2 * np.linalg.inv(X_all.T @ X_all)

    # Test statistical significance of linear trend
    se_trend = np.sqrt(cov_beta[1, 1])
    t_trend = beta[1] / se_trend
    p_trend = float(2 * stats.t.sf(abs(t_trend), n_obs - p_cols))

    # Forecast next 28 days (W17-W20)
    future_dates = pd.date_range(daily["date"].max() + pd.Timedelta(days=1), periods=28, freq="D")
    future_t = np.arange(len(daily), len(daily) + 28, dtype=float)
    future_dow = future_dates.dayofweek.to_numpy()
    X_fut = make_X(future_t, future_dow)
    pred_fut = X_fut @ beta
    se_pred = np.sqrt(sigma2 + np.sum((X_fut @ cov_beta) * X_fut, axis=1))
    t80 = stats.t.ppf(0.90, n_obs - p_cols)
    t95 = stats.t.ppf(0.975, n_obs - p_cols)

    fc_df = pd.DataFrame({
        "date": future_dates.strftime("%Y-%m-%d"),
        "week_label": ["W" + str(17 + i // 7) for i in range(28)],
        "day_of_week": future_dates.day_name(),
        "forecast_orders": np.round(pred_fut, 1),
        "pi80_low": np.round(pred_fut - t80 * se_pred, 1),
        "pi80_high": np.round(pred_fut + t80 * se_pred, 1),
        "pi95_low": np.round(pred_fut - t95 * se_pred, 1),
        "pi95_high": np.round(pred_fut + t95 * se_pred, 1),
        "forecast_orders_per_sn": np.round(pred_fut / 16.0, 2),
    })
    fc_df.to_csv(TABLES / "bonus_forecast_daily.csv", index=False)

    # Weekly summary (actual W9-W16 + forecast W17-W20)
    daily["week_num_fc"] = [9 + i // 7 for i in range(len(daily))]
    daily["week_label"] = ["W" + str(9 + i // 7).zfill(2) for i in range(len(daily))]
    actual_w = (
        daily.groupby(["week_num_fc", "week_label"], as_index=False)["night_orders"]
        .sum()
        .sort_values("week_num_fc")
        .drop(columns=["week_num_fc"])
        .rename(columns={"night_orders": "orders"})
    )
    actual_w["type"] = "Actual"
    actual_w["pi95_low"] = np.nan
    actual_w["pi95_high"] = np.nan
    actual_w["orders_per_sn"] = (actual_w["orders"] / (16 * 7)).round(2)

    fc_w = fc_df.groupby("week_label", as_index=False).agg(
        orders=("forecast_orders", "sum"),
        se_sum=("forecast_orders", "count"),
    )
    # Exact weekly forecast variance via sum of daily prediction covariance
    w_low80, w_high80, w_low95, w_high95 = [], [], [], []
    for w_idx in range(4):
        idx = slice(w_idx * 7, (w_idx + 1) * 7)
        x_sum = X_fut[idx].sum(axis=0)
        var_w = 7 * sigma2 + float(x_sum @ cov_beta @ x_sum)
        se_w = np.sqrt(var_w)
        mu_w = float(pred_fut[idx].sum())
        w_low80.append(round(mu_w - t80 * se_w, 0))
        w_high80.append(round(mu_w + t80 * se_w, 0))
        w_low95.append(round(mu_w - t95 * se_w, 0))
        w_high95.append(round(mu_w + t95 * se_w, 0))
    fc_w = pd.DataFrame({
        "week_label": ["W17", "W18", "W19", "W20"],
        "orders": np.round([pred_fut[i*7:(i+1)*7].sum() for i in range(4)], 0),
        "type": "Forecast",
        "pi80_low": w_low80,
        "pi80_high": w_high80,
        "pi95_low": w_low95,
        "pi95_high": w_high95,
        "orders_per_sn": np.round([pred_fut[i*7:(i+1)*7].sum() / (16 * 7) for i in range(4)], 2),
    })
    weekly_fc = pd.concat([actual_w, fc_w], ignore_index=True)
    weekly_fc.to_csv(TABLES / "bonus_forecast_weekly.csv", index=False)

    # Also city-level forecast share based on latest 4 weeks
    city_share = night.groupby("city").size() / len(night)
    city_fc = pd.DataFrame({
        "city": city_share.index,
        "share_pct": (city_share.values * 100).round(2),
        "fc_4wk_orders": np.round(city_share.values * fc_w["orders"].sum(), 0),
        "fc_orders_per_sn": np.round(city_share.values * fc_w["orders"].sum() / (4 * 28), 2),
    }).sort_values("fc_4wk_orders", ascending=False)
    city_fc.to_csv(TABLES / "bonus_forecast_city.csv", index=False)

    # Save daily actuals + fitted for chart
    daily_export = daily[["order_date_ist", "week_label", "night_orders"]].copy()
    daily_export["fitted"] = np.round(fitted, 1)
    daily_export.to_csv(TABLES / "bonus_actual_daily.csv", index=False)

    print("\n=== BONUS 2: 4-WEEK NIGHT DEMAND FORECAST (W17-W20) ===")
    print(f"Trend slope: {beta[1]:+.2f} orders/day (SE={se_trend:.2f}, t={t_trend:.2f}, p={p_trend:.4f})")
    print(f"14-day holdout backtest: MAPE={bt_mape:.2f}%, MAE={bt_mae:.1f} orders/day, RMSE={bt_rmse:.1f}")
    print("Weekly actual vs forecast:")
    print(fc_w.to_string(index=False))
    print("Forecast 4-week total:", int(fc_w["orders"].sum()), "orders")
    print("\nCity forecast (orders/store-night):")
    print(city_fc.to_string(index=False))

    return {
        "trend_orders_per_day": round(float(beta[1]), 3),
        "trend_p_value": round(float(p_trend), 4),
        "backtest_mape_pct": round(bt_mape, 2),
        "backtest_mae": round(bt_mae, 1),
        "backtest_rmse": round(bt_rmse, 1),
        "weekly": weekly_fc,
        "daily_actual": daily_export,
        "daily_forecast": fc_df,
        "city_forecast": city_fc,
        "dow_effects": {
            d: round(float(beta[1 + i] if i > 0 else 0.0), 1)
            for i, d in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
        },
    }


def fmt_inr(v, decimals=1, plus=False):
    if abs(v) < 10 ** (-(decimals + 1)):
        return f"₹{0:.{decimals}f}"
    sign = "−" if v < 0 else ("+" if plus else "")
    return f"{sign}₹{abs(v):.{decimals}f}"


def make_charts(ue, exp_res, halo, fc):
    # Chart 1: Unit Economics Waterfall (Night vs Day per order)
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.8))
    dt_df = ue["ue_day_type"].set_index("day_type")

    # Clean loop: skip dead duplicate drawing above and draw crisp waterfall
    for ax, dt_key, title in [
        (axes[0], "night", "Night Order Unit Economics (00–04 IST)"),
        (axes[1], "day", "Day Order Unit Economics (06–24 IST)"),
    ]:
        ax.clear()
        r = dt_df.loc[dt_key]
        steps = ["Goods Margin\n(22% net GMV)", "Delivery\nFee", "Rider\nCost", "Packaging\nCost", "Night Store\nFixed Cost", "Contribution\nMargin"]
        vals = [
            r["goods_margin_per_order"],
            r["delivery_fee_per_order"],
            -r["rider_cost_per_order"],
            -r["packaging_per_order"],
            -r["store_cost_per_order"],
            r["cm_per_order"],
        ]
        running = 0.0
        for i, (lbl, v) in enumerate(zip(steps, vals)):
            if i == len(steps) - 1:
                col = TEAL if v >= 0 else CORAL
                ax.bar(i, v, bottom=0, width=0.62, color=col, edgecolor="white")
                y_txt = v + (4 if v >= 0 else -4)
                ax.text(i, y_txt, fmt_inr(v, 1, plus=True), ha="center", va="bottom" if v >= 0 else "top",
                        fontweight="bold", fontsize=9.5, color=col)
            else:
                col = TEAL if v >= 0 else CORAL
                if v == 0:
                    col = "#CBD5E1"
                start = running if v >= 0 else running + v
                ax.bar(i, abs(v), bottom=start, width=0.62, color=col, edgecolor="white")
                running += v
                txt_y = (start + abs(v) + 2.5) if v >= 0 else (start - 3.5)
                va = "bottom" if v >= 0 else "top"
                ax.text(i, txt_y, fmt_inr(v, 1, plus=(v > 0)), ha="center", va=va, fontsize=8.8, fontweight="bold", color=NAVY)
                ax.plot([i + 0.31, i + 0.69], [running, running], color="#94A3B8", ls="--", lw=0.8)
        ax.axhline(0, color=NAVY, lw=1.0)
        ax.set_xticks(range(len(steps)))
        ax.set_xticklabels(steps, fontsize=8.2)
        ax.set_ylabel("₹ per delivered order")
        ax.set_title(f"{title}\n(n = {int(r['orders']):,} orders | AOV = ₹{r['aov_gmv']:.0f})", pad=10)
        ymin = min(-40, r["cm_per_order"] - 35)
        ymax = max(165, r["goods_margin_per_order"] + r["delivery_fee_per_order"] + 25)
        ax.set_ylim(ymin, ymax)

    n_cm = dt_df.loc["night", "cm_per_order"]
    d_cm = dt_df.loc["day", "cm_per_order"]
    fig.suptitle(
        f"M2: Contribution Margin Waterfall — Night Orders {fmt_inr(n_cm, 2, plus=True)} vs Day {fmt_inr(d_cm, 2, plus=True)}",
        fontsize=13.5, fontweight="bold", color=NAVY, y=1.02,
    )
    plt.tight_layout()
    fig.savefig(CHARTS / "01_cm_waterfall_night_vs_day.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # Chart 2: Contribution Margin by City (Night) + Break-even Orders/Store-Night
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.5))
    nc = ue["night_city_be"].sort_values("cm_per_order")
    colors_c = [CORAL if v < 0 else TEAL for v in nc["cm_per_order"]]
    bars = axes[0].barh(nc["city"], nc["cm_per_order"], color=colors_c, height=0.58)
    axes[0].axvline(0, color=NAVY, lw=1.0)
    for b, v in zip(bars, nc["cm_per_order"]):
        axes[0].text(v - 2 if v < 0 else v + 2, b.get_y() + b.get_height()/2,
                     fmt_inr(v, 2, plus=True), va="center", ha="right" if v < 0 else "left",
                     fontweight="bold", fontsize=9.5, color=NAVY)
    axes[0].set_xlim(-82, 18)
    axes[0].set_xlabel("Contribution Margin per Night Order (₹)")
    axes[0].set_title("Night CM per Order by City", pad=10)

    # Right panel: actual vs break-even orders per store-night
    y_pos = np.arange(len(nc))
    w = 0.36
    axes[1].barh(y_pos - w/2, nc["orders_per_store_night"], height=w, color=NAVY, label="Actual orders / store-night")
    axes[1].barh(y_pos + w/2, nc["breakeven_orders_per_sn"], height=w, color=AMBER, label="Break-even (₹2,300 fixed cost)")
    for yp, act, be in zip(y_pos, nc["orders_per_store_night"], nc["breakeven_orders_per_sn"]):
        axes[1].text(act + 1, yp - w/2, f"{act:.1f}", va="center", fontsize=8.5, color=NAVY, fontweight="bold")
        axes[1].text(be + 1, yp + w/2, f"{be:.1f}", va="center", fontsize=8.5, color="#92400E", fontweight="bold")
    axes[1].set_yticks(y_pos)
    axes[1].set_yticklabels(nc["city"])
    axes[1].set_xlim(0, 72)
    axes[1].set_xlabel("Orders per Store-Night")
    axes[1].set_title("Scale Deficit: Actual vs Break-Even Density", pad=10)
    axes[1].legend(loc="lower right", frameon=True, fontsize=8.5)

    all_loss = (nc["cm_per_order"] < 0).all()
    worst_city = nc.iloc[0]["city"]
    c_title = (
        f"Night Profitability Fails in Every City — {worst_city} Has the Worst Margin"
        if all_loss else f"Night Contribution Margin by City — {worst_city} Lowest"
    )
    fig.suptitle(c_title, fontsize=13, fontweight="bold", color=NAVY, y=1.02)
    plt.tight_layout()
    fig.savefig(CHARTS / "02_city_night_cm_breakeven.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # Chart 3: Contribution Margin by Hour of Day (IST)
    fig, ax1 = plt.subplots(figsize=(11.5, 4.4))
    h = ue["ue_hour"].sort_values("hour_ist")
    bar_cols = [CORAL if v < 0 else TEAL for v in h["cm_per_order"]]
    ax1.bar(h["hour_ist"].astype(str), h["cm_per_order"], color=bar_cols, alpha=0.9, width=0.7, label="CM / order (₹)")
    ax1.axhline(0, color=NAVY, lw=1.0)
    ax1.set_ylabel("Contribution Margin per Order (₹)", color=NAVY)
    ax1.set_xlabel("Hour of Day (IST) — No orders between 04:00 and 05:59 IST")
    ax1.set_ylim(-55, 100)
    ax2 = ax1.twinx()
    ax2.plot(h["hour_ist"].astype(str), h["orders"] / 1000, color=AMBER, marker="o", lw=2.2, ms=5, label="Orders (000s)")
    ax2.set_ylabel("Delivered Orders Since Launch (000s)", color="#92400E")
    ax2.spines["top"].set_visible(False)
    for _, row in h.iterrows():
        if row["hour_ist"] in [0, 1, 2, 3, 22, 23]:
            v = row["cm_per_order"]
            y_off = v - 14 if row["hour_ist"] == 3 else (v - 4 if v < 0 else v + 3)
            ax1.text(str(int(row["hour_ist"])), y_off, fmt_inr(v, 0, plus=True),
                     ha="center", va="top" if v < 0 else "bottom", fontsize=7.8, fontweight="bold", color=NAVY)
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left", frameon=True, fontsize=9)
    neg_hours = h[h["cm_per_order"] < 0]["hour_ist"].tolist()
    h_note = (
        f"Hours {min(neg_hours):02d}:00–{max(neg_hours):02d}:59 IST Lose Money"
        if neg_hours else "All Hours Margin-Positive"
    )
    ax1.set_title(f"Unit Economics by Hour of Day (IST) — {h_note}", pad=12)
    plt.tight_layout()
    fig.savefig(CHARTS / "03_cm_by_hour_ist.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # Chart 4: Experiment Weekly Novelty Effect (W9-W16)
    wk = exp_res["weekly"]
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.4))
    axes[0].plot(wk["week_label"], wk["treat_orders_per_user"], marker="o", color=TEAL, lw=2.3, label="Free Delivery (₹0)")
    axes[0].plot(wk["week_label"], wk["ctrl_orders_per_user"], marker="s", color=NAVY, lw=2.3, label="Control (₹25)")
    axes[0].fill_between(wk["week_label"], wk["ctrl_orders_per_user"], wk["treat_orders_per_user"], color=TEAL, alpha=0.12)
    axes[0].set_ylabel("Night Orders per Assigned User / Week")
    axes[0].set_xlabel("Week (Launch = W09)")
    axes[0].set_title("Weekly Night Order Frequency by Arm", pad=10)
    axes[0].legend(frameon=True)
    axes[0].set_ylim(0, max(wk["treat_orders_per_user"]) * 1.25)

    # Right: % Lift with error bars approximated via delta method (CI / ctrl_mean)
    lift_low = (wk["ci_95_low"] / wk["ctrl_orders_per_user"]) * 100
    lift_high = (wk["ci_95_high"] / wk["ctrl_orders_per_user"]) * 100
    axes[1].errorbar(wk["week_label"], wk["lift_pct"],
                     yerr=[wk["lift_pct"] - lift_low, lift_high - wk["lift_pct"]],
                     fmt="o-", color=AMBER, ecolor="#B45309", elinewidth=1.4, capsize=4, lw=2.2, ms=6, label="Weekly lift % (95% CI)")
    # Trend line
    x_idx = np.arange(len(wk))
    slope = exp_res["novelty_trend"]["slope_pp_per_week"]
    pval = exp_res["novelty_trend"]["p_value"]
    z_fit = np.polyfit(x_idx, wk["lift_pct"], 1)
    axes[1].plot(wk["week_label"], np.polyval(z_fit, x_idx), "--", color=CORAL, lw=1.6,
                 label=f"Trend: {slope:+.2f} pp/wk (p={pval:.3f})")
    axes[1].axhline(0, color=NAVY, lw=1.0)
    axes[1].set_ylabel("Lift vs Control (%)")
    axes[1].set_xlabel("Week (Launch = W09)")
    axes[1].set_title("Novelty Effect Check: Free Delivery Lift Over Time", pad=10)
    axes[1].legend(frameon=True, fontsize=8.8)

    eff_ord_row = exp_res["effects"][exp_res["effects"]["metric"].str.contains("Night orders / assigned user")].iloc[0]
    lift_overall = eff_ord_row["lift_pct"]
    p_overall = eff_ord_row["p_value"]
    fig.suptitle(
        f"M4: Free-Delivery Experiment — {lift_overall:+.2f}% Lift in Night Orders/User (p={p_overall:.2e})",
        fontsize=13, fontweight="bold", color=NAVY, y=1.02,
    )
    plt.tight_layout()
    fig.savefig(CHARTS / "04_experiment_novelty.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # Chart 5: Bonus 1 — Day Halo (Selection Bias vs DiD)
    seg = halo["segments"]
    fig, axes = plt.subplots(1, 2, figsize=(11.8, 4.3))
    x = np.arange(len(seg))
    w = 0.35
    axes[0].bar(x - w/2, seg["pre_day_orders_per_user"], width=w, color=SLATE, label="Pre-launch Day (W1–W8)")
    axes[0].bar(x + w/2, seg["post_day_orders_per_user"], width=w, color=TEAL, label="Post-launch Day (W9–W16)")
    for xi, pre_v, post_v in zip(x, seg["pre_day_orders_per_user"], seg["post_day_orders_per_user"]):
        axes[0].text(xi - w/2, pre_v + 0.08, f"{pre_v:.2f}", ha="center", fontsize=8.5, color=NAVY)
        axes[0].text(xi + w/2, post_v + 0.08, f"{post_v:.2f}", ha="center", fontsize=8.5, color=TEAL, fontweight="bold")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(seg["segment"])
    axes[0].set_ylabel("Day Orders per User (8-week window)")
    axes[0].set_title("Day Activity by Night Usage Segment", pad=10)
    axes[0].set_ylim(0, 4.45)
    axes[0].legend(frameon=True, fontsize=8.6, loc="upper center", ncol=2)

    bars_d = axes[1].bar(seg["segment"], seg["delta_day_orders"], color=[SLATE, AMBER, TEAL], width=0.52)
    axes[1].axhline(0, color=NAVY, lw=1.0)
    for b, v, pct in zip(bars_d, seg["delta_day_orders"], seg["delta_day_pct"]):
        axes[1].text(b.get_x() + b.get_width()/2, v + (0.006 if v >= 0 else -0.006),
                     f"{v:+.3f}\n({pct:+.1f}%)", ha="center", va="bottom" if v >= 0 else "top",
                     fontsize=8.5, fontweight="bold", color=NAVY)
    axes[1].set_ylim(-0.068, 0.125)
    axes[1].set_ylabel("Change: Post Day − Pre Day (orders/user)")
    axes[1].set_title("Difference-in-Differences Change in Day Orders", pad=10)

    fig.suptitle("Bonus 1: Do Night Users Order More During the Day? (Correlation vs Causation)", fontsize=13, fontweight="bold", color=NAVY, y=1.02)
    plt.tight_layout()
    fig.savefig(CHARTS / "05_bonus_day_halo.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # Chart 6: Bonus 2 — 4-Week Night Demand Forecast
    wf = fc["weekly"]
    fig, ax = plt.subplots(figsize=(11.0, 4.4))
    act = wf[wf["type"] == "Actual"]
    fcast = wf[wf["type"] == "Forecast"]
    ax.plot(act["week_label"], act["orders"], marker="o", color=NAVY, lw=2.4, ms=6, label="Actual Weekly Night Orders (W9–W16)")
    # Connect last actual to first forecast
    conn_x = [act["week_label"].iloc[-1]] + fcast["week_label"].tolist()
    conn_y = [act["orders"].iloc[-1]] + fcast["orders"].tolist()
    ax.plot(conn_x, conn_y, marker="o", color=TEAL, lw=2.4, ls="--", ms=6, label="Forecast (W17–W20)")
    ax.fill_between(fcast["week_label"], fcast["pi95_low"], fcast["pi95_high"], color=TEAL, alpha=0.14, label="95% Prediction Interval")
    ax.fill_between(fcast["week_label"], fcast["pi80_low"], fcast["pi80_high"], color=TEAL, alpha=0.25, label="80% Prediction Interval")
    # Break-even weekly line (16 stores x 7 nights x break-even orders/store-night)
    be_weekly = 16 * 7 * ue["breakeven_overall"]
    ax.axhline(be_weekly, color=CORAL, ls=":", lw=2.0, label=f"Break-even volume ({be_weekly:,.0f} orders/wk)")
    for _, row in wf.iterrows():
        ax.text(row["week_label"], row["orders"] + 120, f"{int(row['orders']):,}",
                ha="center", fontsize=8.0, fontweight="bold", color=NAVY)
    ax.set_ylabel("Weekly Night Orders (16 stores)")
    ax.set_xlabel("Week")
    ax.set_title(
        f"Bonus 2: 4-Week Night Demand Forecast (Holdout Backtest MAPE = {fc['backtest_mape_pct']:.2f}%) — Still Well Below Break-Even",
        pad=12,
    )
    ax.set_ylim(2400, max(be_weekly, wf["orders"].max()) * 1.15)
    ax.legend(loc="lower left", frameon=True, fontsize=8.4, ncol=2)
    plt.tight_layout()
    fig.savefig(CHARTS / "06_bonus_4wk_forecast.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    print(f"\nGenerated 6 publication charts in {CHARTS}")


def main():
    conn = sqlite3.connect(DB_PATH)
    q12 = run_12_questions(conn)
    orders = pd.read_sql_query("SELECT * FROM orders_clean", conn)
    customers = pd.read_sql_query("SELECT * FROM customers", conn)
    exp = pd.read_sql_query("SELECT * FROM experiment_assignment", conn)
    store_nights = pd.read_sql_query("SELECT * FROM store_nights", conn)
    dq_audit = pd.read_sql_query("SELECT * FROM dq_audit", conn)
    conn.close()

    ue = unit_economics(orders, store_nights)
    exp_res = experiment_analysis(orders, customers, exp)
    halo = bonus_day_halo_analysis(exp_res["users_df"])
    fc = bonus_forecast(orders)

    make_charts(ue, exp_res, halo, fc)

    # Persist concise JSON summary for report/PDF/dashboard
    payload = {
        "q12": q12,
        "dq_audit": dq_audit.to_dict(orient="records"),
        "unit_economics": {
            "day_type": ue["ue_day_type"].round(4).to_dict(orient="records"),
            "hour_band": ue["ue_band"].round(4).to_dict(orient="records"),
            "city_night_breakeven": ue["night_city_be"].round(4).to_dict(orient="records"),
            "scenarios": ue["scenarios"].to_dict(orient="records"),
            "breakeven_overall": ue["breakeven_overall"],
            "breakeven_full_fee": ue["breakeven_full_fee"],
        },
        "experiment": {
            "srm": exp_res["srm"],
            "city_balance": exp_res["city_balance"],
            "balance": exp_res["balance"].to_dict(orient="records"),
            "effects": exp_res["effects"].to_dict(orient="records"),
            "weekly": exp_res["weekly"].to_dict(orient="records"),
            "novelty_trend": exp_res["novelty_trend"],
            "city_hte": exp_res["city_hte"].to_dict(orient="records"),
            "incremental_econ": exp_res["incremental_econ"],
        },
        "bonus_halo": {
            "naive": halo["naive"],
            "pre_baseline": halo["pre_baseline"],
            "did_orders": halo["did_orders"],
            "did_gmv": halo["did_gmv"],
            "itt_did": halo["itt_did"],
            "segments": halo["segments"].to_dict(orient="records"),
        },
        "bonus_forecast": {
            "trend_orders_per_day": fc["trend_orders_per_day"],
            "trend_p_value": fc["trend_p_value"],
            "backtest_mape_pct": fc["backtest_mape_pct"],
            "backtest_mae": fc["backtest_mae"],
            "backtest_rmse": fc["backtest_rmse"],
            "dow_effects": fc["dow_effects"],
            "weekly": fc["weekly"].to_dict(orient="records"),
            "city_forecast": fc["city_forecast"].to_dict(orient="records"),
        },
    }
    with open(OUT / "analysis_results.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, default=str)
    print(f"\nSaved complete JSON results to {OUT / 'analysis_results.json'}")


if __name__ == "__main__":
    main()
