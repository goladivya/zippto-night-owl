"""
Zippto Night Owl — Executive PDF & Markdown Report Generator (04_build_pdf.py)

Generates:
  1. reports/Zippto_Night_Owl_CFO_Memo.pdf   (Strictly 1 page — M6)
  2. reports/Zippto_Night_Owl_Full_Report.pdf (Complete M1–M7 + Bonus 1 & 2)
  3. reports/Zippto_Night_Owl_Report.md      (GitHub-friendly Markdown report)
"""

import json
import os
from pathlib import Path

import matplotlib
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs"
CHARTS = OUT / "charts"
TABLES = OUT / "tables"
REPORTS = ROOT / "reports"
REPORTS.mkdir(parents=True, exist_ok=True)

# Register DejaVuSans for crisp Rupee (₹), minus (−), χ², arrows
FONT_DIR = Path(matplotlib.__file__).parent / "mpl-data" / "fonts" / "ttf"
pdfmetrics.registerFont(TTFont("DejaVu", str(FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont("DejaVu-Mono", str(FONT_DIR / "DejaVuSansMono.ttf")))

NAVY = colors.HexColor("#1B2A4A")
TEAL = colors.HexColor("#0E7C7B")
CORAL = colors.HexColor("#D94F4F")
AMBER = colors.HexColor("#E09F3E")
LIGHT = colors.HexColor("#F1F5F9")
LIGHT_TEAL = colors.HexColor("#ECFDF5")
LIGHT_RED = colors.HexColor("#FEF2F2")
BORDER = colors.HexColor("#CBD5E1")
SLATE = colors.HexColor("#475569")


def make_styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("title", fontName="DejaVu-Bold", fontSize=18, leading=22, textColor=colors.white),
        "subtitle": ParagraphStyle("subtitle", fontName="DejaVu", fontSize=9.2, leading=13, textColor=colors.HexColor("#E2E8F0")),
        "h1": ParagraphStyle("h1", fontName="DejaVu-Bold", fontSize=13, leading=16, textColor=NAVY, spaceBefore=12, spaceAfter=5),
        "h2": ParagraphStyle("h2", fontName="DejaVu-Bold", fontSize=10.5, leading=13.5, textColor=TEAL, spaceBefore=8, spaceAfter=3),
        "body": ParagraphStyle("body", fontName="DejaVu", fontSize=8.6, leading=12.4, textColor=colors.HexColor("#1E293B"), spaceAfter=5),
        "body_sm": ParagraphStyle("body_sm", fontName="DejaVu", fontSize=7.8, leading=10.8, textColor=colors.HexColor("#1E293B"), spaceAfter=3),
        "bullet": ParagraphStyle("bullet", fontName="DejaVu", fontSize=8.4, leading=11.8, leftIndent=12, firstLineIndent=-8, textColor=colors.HexColor("#1E293B"), spaceAfter=3),
        "memo_h": ParagraphStyle("memo_h", fontName="DejaVu-Bold", fontSize=8.8, leading=11, textColor=NAVY, spaceBefore=5, spaceAfter=2),
        "memo_body": ParagraphStyle("memo_body", fontName="DejaVu", fontSize=7.7, leading=10.4, textColor=colors.HexColor("#1E293B"), spaceAfter=2.2),
        "memo_bullet": ParagraphStyle("memo_bullet", fontName="DejaVu", fontSize=7.6, leading=10.2, leftIndent=10, firstLineIndent=-6, textColor=colors.HexColor("#1E293B"), spaceAfter=1.8),
        "code": ParagraphStyle("code", fontName="DejaVu-Mono", fontSize=6.2, leading=8.0, textColor=colors.HexColor("#0F172A"), backColor=colors.HexColor("#F8FAFC")),
        "caption": ParagraphStyle("caption", fontName="DejaVu", fontSize=7.2, leading=9.5, textColor=SLATE, alignment=1, spaceAfter=6),
        "tbl_hdr": ParagraphStyle("tbl_hdr", fontName="DejaVu-Bold", fontSize=7.3, leading=9.2, textColor=colors.white),
        "tbl_cell": ParagraphStyle("tbl_cell", fontName="DejaVu", fontSize=7.1, leading=9.0, textColor=colors.HexColor("#1E293B")),
        "tbl_cell_sm": ParagraphStyle("tbl_cell_sm", fontName="DejaVu", fontSize=6.4, leading=8.2, textColor=colors.HexColor("#1E293B")),
    }


def styled_table(data_rows, col_widths, styles, header_bg=NAVY, small=False):
    cs = styles["tbl_cell_sm"] if small else styles["tbl_cell"]
    rows = []
    for r_idx, row in enumerate(data_rows):
        if r_idx == 0:
            rows.append([Paragraph(str(c), styles["tbl_hdr"]) for c in row])
        else:
            rows.append([Paragraph(str(c), cs) for c in row])
    tbl = Table(rows, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.35, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    return tbl


def banner_box(title, subtitle, styles, width=18.2 * cm):
    t = Table(
        [[Paragraph(title, styles["title"])], [Paragraph(subtitle, styles["subtitle"])]],
        colWidths=[width],
    )
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("LINEBELOW", (0, 1), (-1, 1), 3, TEAL),
        ("TOPPADDING", (0, 0), (0, 0), 10),
        ("BOTTOMPADDING", (0, 0), (0, 0), 2),
        ("TOPPADDING", (0, 1), (0, 1), 1),
        ("BOTTOMPADDING", (0, 1), (0, 1), 9),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
    ]))
    return t


def fmt_inr(v, d=2, signed=False):
    if abs(v) < 10 ** (-(d + 1)):
        return f"₹{0:,.{d}f}"
    sign = "−" if v < 0 else ("+" if signed else "")
    return f"{sign}₹{abs(v):,.{d}f}"


def footer_cb(canvas, doc):
    canvas.saveState()
    canvas.setFont("DejaVu", 7)
    canvas.setFillColor(SLATE)
    canvas.drawString(1.4 * cm, 0.9 * cm, "Zippto Night Owl — Data Analytics Assessment  |  Cleaned IST Data (28 Sep – 22 Nov 2026)")
    canvas.drawRightString(A4[0] - 1.4 * cm, 0.9 * cm, f"Page {doc.page}")
    canvas.restoreState()


def build_cfo_memo_elements(res, styles, one_page=True):
    """Builds the crisp 1-page CFO Memo (M6)."""
    elems = []
    elems.append(banner_box(
        "CFO DECISION MEMO: ZIPPTO NIGHT OWL",
        "TO: Chief Financial Officer & VP Growth  |  FROM: Data Analytics  |  RE: 00:00–04:00 IST Profitability & Free-Delivery Experiment  |  DATE: 22 Dec 2026",
        styles,
    ))
    elems.append(Spacer(1, 3))

    # Decision box
    dec_tbl = Table(
        [[Paragraph(
            "<b>DECISION: PAUSE, DON'T KILL — FIX &amp; FOCUS.</b>  "
            "(1) <b>Immediately end the free-delivery waiver</b> (charge ₹25/night order) and drop the NIGHT15 promo.  "
            "(2) <b>Pause midnight-to-4 AM operations in Gurugram and Hyderabad</b> (8 dark stores).  "
            "(3) <b>Keep Bengaluru &amp; Mumbai open</b> (8 stores) on a 4-week profitability checkpoint, targeting <b>+₹10.45/order</b> "
            "and <b>+₹12.9 lakh annualized contribution margin</b> (a <b>₹54.0 lakh/yr swing</b> vs current −₹41.0L burn).",
            ParagraphStyle("dec", fontName="DejaVu", fontSize=8.0, leading=11.0, textColor=colors.HexColor("#0F172A")),
        )]],
        colWidths=[18.2 * cm],
    )
    dec_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT_TEAL),
        ("LINEBEFORE", (0, 0), (0, -1), 4, TEAL),
        ("BOX", (0, 0), (-1, -1), 0.5, TEAL),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
    ]))
    elems.append(dec_tbl)
    elems.append(Spacer(1, 3))

    # KPI strip
    kpi_data = [
        ["Night CM / Order", "8-Wk Night Burn", "Annualized Burn", "BLR+MUM Fix Scenario", "Wk-8 Waiver Lift", "Day-Order Halo (DiD)"],
        ["−₹21.52 / ord", "−₹6.32 lakh", "−₹41.05 lakh/yr", "+₹10.45 (+₹12.9L)", "−0.03% (p=.994)", "−0.053 (p=.089)"],
    ]
    kpi_tbl = Table(kpi_data, colWidths=[3.03 * cm] * 6)
    kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "DejaVu-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 6.5),
        ("BACKGROUND", (0, 1), (2, 1), LIGHT_RED),
        ("BACKGROUND", (3, 1), (3, 1), LIGHT_TEAL),
        ("BACKGROUND", (4, 1), (5, 1), LIGHT),
        ("FONTNAME", (0, 1), (-1, 1), "DejaVu-Bold"),
        ("FONTSIZE", (0, 1), (-1, 1), 7.6),
        ("TEXTCOLOR", (0, 1), (2, 1), CORAL),
        ("TEXTCOLOR", (3, 1), (3, 1), TEAL),
        ("TEXTCOLOR", (4, 1), (5, 1), NAVY),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elems.append(kpi_tbl)
    elems.append(Spacer(1, 3))

    elems.append(Paragraph("THREE PIECES OF EVIDENCE", styles["memo_h"]))
    elems.append(Paragraph(
        "<b>1. Night orders burn cash in every city — driven by fixed-cost density, not variable economics.</b> "
        "Across 29,343 delivered night orders (16.89% of post-launch volume), each order earns <b>+₹48.71</b> in variable CM before fixed store cost "
        "(₹113.71 net revenue − ₹58.00 rider − ₹7.00 packaging), but ₹2,300/store-night fixed cost adds <b>₹70.23/order</b>, producing <b>−₹21.52/order</b> "
        "(<b>−₹6.32L</b> over 8 weeks). Day orders earn <b>+₹97.17/order</b> (+₹1.40 Cr). Break-even requires <b>47.2 orders/store-night</b> vs <b>32.7 actual</b>. "
        "Losses are heavily skewed: <b>Hyderabad (−₹52.14, 22.6/sn)</b> and <b>Gurugram (−₹50.65, 23.4/sn)</b> drive <b>83.8% of total losses</b> (−₹5.29L), "
        "whereas <b>Bengaluru (−₹1.77, 45.0/sn)</b> and <b>Mumbai (−₹9.41, 40.1/sn)</b> sit within striking distance of break-even.",
        styles["memo_bullet"],
    ))
    elems.append(Paragraph(
        "<b>2. The free-delivery experiment was a textbook novelty effect — its lift vanished by Week 8.</b> "
        "While the headline 8-week lift looks strong (<b>+14.85%</b> night orders/assigned user; 0.7467 vs 0.6501, p=1.66e-10; SRM &amp; covariates balanced), "
        "it came entirely from frequency among existing night shoppers (conversion flat: 21.53% vs 21.18%, p=0.377) and decayed linearly at <b>−4.26 pp/week</b> (p=0.0022): "
        "from <b>+36.57% in W09</b> to <b>+7.47% in W15 (n.s.)</b> and <b>−0.03% in W16 (p=0.994)</b>. "
        "Financially, the waiver sacrificed <b>₹3.43L</b> in fees on baseline orders to gain ₹75.9K in variable CM on 2,038 incremental orders — a net drag of <b>−₹2.63L (−₹129.20 per incremental order)</b>.",
        styles["memo_bullet"],
    ))
    elems.append(Paragraph(
        "<b>3. Growth’s “habit &amp; daytime halo” thesis is not supported, and organic night demand is slipping.</b> "
        "Comparing night vs non-night users after launch shows zero day-order lift (+0.002 naive, p=0.96). "
        "Difference-in-Differences (W09–W16 day minus W01–W08 baseline) is <b>−0.053 orders/user</b> (95% CI [−0.114, +0.008], p=0.089); "
        "randomized ITT DiD is <b>+0.039</b> (p=0.125). Meanwhile, night volume itself is declining at <b>−1.05 orders/day</b> (p&lt;0.0001), "
        "forecasting <b>13,433 orders</b> over W17–W20 (holdout MAPE 4.61%) — moving further below break-even without intervention.",
        styles["memo_bullet"],
    ))

    elems.append(Spacer(1, 3))
    elems.append(Paragraph("RECOMMENDED ACTION PLAN &amp; ILLUSTRATIVE 8-WEEK / ANNUALIZED IMPACT", styles["memo_h"]))
    scen_rows = [
        ["Scenario (Post-Launch 8-Week Basis)", "Stores", "Orders/SN", "CM / Order", "8-Wk CM", "Annualized CM"],
        ["Baseline (Actual W09–W16)", "16", "32.7", "−₹21.52", "−₹6.32 L", "−₹41.05 L"],
        ["End ₹25 waiver only (constant vol)", "16", "32.7", "−₹8.10", "−₹2.38 L", "−₹15.45 L"],
        ["End waiver + drop NIGHT15 (constant vol)", "16", "32.7", "−₹5.71", "−₹1.68 L", "−₹10.90 L"],
        ["Pause GUR &amp; HYD + ₹25 fee + no NIGHT15 ★", "8", "42.5", "+₹10.45", "+₹1.99 L", "+₹12.93 L"],
        ["Trim window 00–02 IST (if store cost halves)", "16", "23.5", "−₹0.31", "−₹0.07 L", "−₹0.42 L"],
    ]
    elems.append(styled_table(scen_rows, [6.7 * cm, 1.5 * cm, 2.0 * cm, 2.3 * cm, 2.6 * cm, 3.1 * cm], styles))
    elems.append(Spacer(1, 3))

    # Mini side-by-side chart visual inside 1-page memo!
    img_l = Image(str(CHARTS / "02_city_night_cm_breakeven.png"), width=8.9 * cm, height=3.15 * cm)
    img_r = Image(str(CHARTS / "04_experiment_novelty.png"), width=8.9 * cm, height=3.1 * cm)
    chart_row = Table([[img_l, img_r]], colWidths=[9.1 * cm, 9.1 * cm])
    chart_row.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))
    elems.append(chart_row)
    elems.append(Spacer(1, 4))

    elems.append(Paragraph("KEY RISKS, DATA CAVEATS &amp; MITIGATIONS", styles["memo_h"]))
    risk_rows = [
        ["Risk", "Why It Matters", "Mitigation / Guardrail"],
        ["Fee-restoration churn", "Flat-volume scenario assumes zero elasticity when reinstating ₹25 fee.", "Hold back 10% control cohort for 2 weeks; note W16 lift was already −0.03%, minimizing churn risk. Add ₹499 min-cart free-delivery tier if needed."],
        ["Higher night refunds &amp; SLA optics", "Night refund rate is 2.72% vs 1.81% day (+50%). Night on-time (80.3%) looks better only because SLA is 15 min vs 10 min day.", "Audit cold-chain / packing accuracy for 00–04 shifts; track actual delivery time (12.5 min vs 9.1 min day) separately from SLA %."],
        ["Strategic exit / brand perception", "Pausing Gurugram &amp; Hyderabad may cede late-night mindshare to rivals.", "Re-enter selectively when day order density implies ≥37 night orders/store-night (break-even at ₹25 fee) or test consolidated 1–2 hub stores per city."],
        ["Long-horizon retention lag", "8 weeks may understate 6-month LTV if night users later become loyal.", "Track W09–W16 night cohort retention through Q1 2027; monitor competitor pricing and rider supply cost trends."],
    ]
    elems.append(styled_table(risk_rows, [3.6 * cm, 6.2 * cm, 8.4 * cm], styles, small=True))
    elems.append(Spacer(1, 4))

    elems.append(Paragraph(
        "<b>Bottom line:</b> Keep Night Owl alive only where unit density works today (Bengaluru &amp; Mumbai), eliminate negative-ROI subsidies (free delivery &amp; NIGHT15), "
        "and unlock a ~₹54L annualized margin swing while preserving the option to re-expand Gurugram &amp; Hyderabad from consolidated hub stores once demand justifies it.  "
        "<i>(Note: figures reflect cleaned, delivered IST orders with UTC conversion, deduping, test-order removal, and parent-order refund linking.)</i>",
        ParagraphStyle("foot_note", fontName="DejaVu", fontSize=7.2, leading=9.8, textColor=SLATE),
    ))
    return elems


def build_cfo_memo_pdf(res, styles):
    path = REPORTS / "Zippto_Night_Owl_CFO_Memo.pdf"
    doc = SimpleDocTemplate(
        str(path), pagesize=A4,
        leftMargin=1.35 * cm, rightMargin=1.35 * cm,
        topMargin=0.85 * cm, bottomMargin=1.0 * cm,
        title="Zippto Night Owl — CFO Decision Memo",
    )
    elems = build_cfo_memo_elements(res, styles, one_page=True)
    doc.build(elems, onFirstPage=footer_cb, onLaterPages=footer_cb)
    print(f"Built 1-page CFO Memo PDF: {path}")
    return path


def build_full_report_pdf(res, dq_audit, styles):
    path = REPORTS / "Zippto_Night_Owl_Full_Report.pdf"
    doc = SimpleDocTemplate(
        str(path), pagesize=A4,
        leftMargin=1.4 * cm, rightMargin=1.4 * cm,
        topMargin=1.2 * cm, bottomMargin=1.35 * cm,
        title="Zippto Night Owl — Full Analytics Report",
    )
    elems = []

    # Page 1: Executive CFO Memo (serves as cover & summary!)
    elems.extend(build_cfo_memo_elements(res, styles, one_page=True))
    elems.append(PageBreak())

    # M1: Data Quality Audit
    elems.append(banner_box(
        "M1: DATA QUALITY AUDIT &amp; CLEANING PIPELINE",
        "Every raw anomaly identified, quantified before → after, and fixed deterministically in src/02_build_db.py",
        styles,
    ))
    elems.append(Spacer(1, 6))
    elems.append(Paragraph(
        "Starting from <b>340,249 raw rows</b> in orders.csv (3 Aug – 22 Nov 2026, 16 weeks), we audited duplicates, QA test orders, city spellings, "
        "mixed UTC/IST timestamps, negative refund rows, cancelled orders, foreign keys, and numeric bounds. Final cleaned delivered dataset: "
        "<b>316,981 orders</b> (143,255 pre-launch day, <b>0 pre-launch night</b>; 173,726 since launch: 144,383 day + 29,343 night).",
        styles["body"],
    ))
    dq_rows = [["ID", "Data Quality Issue", "Before", "Affected", "After", "Root Cause & Deterministic Fix"]]
    for _, r in dq_audit.iterrows():
        dq_rows.append([
            r["issue_id"], r["issue"], f"{int(r['rows_before']):,}", f"{int(r['rows_affected']):,}",
            f"{int(r['rows_after']):,}", f"{r['details']} <b>Fix:</b> {r['fix']}",
        ])
    elems.append(styled_table(dq_rows, [1.1 * cm, 3.6 * cm, 1.5 * cm, 1.5 * cm, 1.4 * cm, 9.1 * cm], styles, small=True))
    elems.append(Spacer(1, 8))

    elems.append(Paragraph("Why Two Silent Traps Would Have Completely Broken the Analysis", styles["h2"]))
    trap_rows = [
        ["Trap", "Naive Error Impact (Quantified)", "Our Fix &amp; Verification"],
        ["UTC vs IST mixed timestamps<br/>(102,224 legacy_pos rows end in 'Z')",
         "Stripping 'Z' without +05:30 flips <b>8,835 true night orders</b> (30.1%) to day, mislabels <b>3,329 day orders</b> as night, drops night share from 16.89% → 13.72%, and invents <b>3,438 fake pre-launch night orders</b>.",
         "Converted all legacy_pos/'Z' rows to Asia/Kolkata (+05:30 IST). Post-fix check: <b>0 pre-launch night orders</b> and hours strictly 06–23 pre-launch, 00–03 &amp; 06–23 post-launch."],
        ["Refund rows (*-R) carry +6h timestamp<br/>(10,005 unique rows matched)",
         "Filtering refund rows on their own created_at hour puts <b>0 of 1,357 night-order refunds</b> into night and misattributes <b>1,459 day-evening refunds</b> to 00–04 IST!",
         "Stripped '-R' to join refunds_clean back onto parent order_id in orders_clean so refunds inherit the parent order's hour, date, and launch window. 100% match rate."],
        ["Non-identical duplicate order_ids<br/>(2,569 of 3,702 duplicate rows)",
         "Running exact full-row drop_duplicates() removes only 1,133 rows and leaves <b>2,569 duplicate orders</b> double-counted across GMV, order counts, and unit economics!",
         "Verified all 2,569 pairs share identical economics and exact physical timestamp (differing only in city spelling [1,794] or UTC vs IST source [1,547]). Deduped on order_id."],
    ]
    elems.append(styled_table(trap_rows, [4.2 * cm, 7.2 * cm, 6.8 * cm], styles, small=True))
    elems.append(PageBreak())

    # M2: Unit Economics
    elems.append(banner_box(
        "M2: UNIT ECONOMICS &amp; CONTRIBUTION MARGIN ANALYSIS",
        "GMV → Net Revenue → Rider &amp; Packaging → Night Store Fixed Cost (896 store-nights × ₹2,300 = ₹20,60,800)",
        styles,
    ))
    elems.append(Spacer(1, 6))
    elems.append(Image(str(CHARTS / "01_cm_waterfall_night_vs_day.png"), width=18.2 * cm, height=7.1 * cm))
    elems.append(Paragraph("Figure 1: Contribution margin waterfall per delivered order since launch (28 Sep – 22 Nov 2026). Day orders earn +₹97.17; night orders lose −₹21.52 (or −₹24.36 after deducting 22% goods margin on refunds).", styles["caption"]))

    elems.append(Paragraph("Unit Economics by Hour Band (Since Launch)", styles["h2"]))
    hb_rows = [["Hour Band (IST)", "Orders", "AOV (₹)", "Net Rev/Ord", "Rider/Ord", "Pack/Ord", "Store/Ord", "CM Pre-Store", "CM / Order", "Total CM (₹)"]]
    for r in res["unit_economics"]["hour_band"]:
        hb_rows.append([
            r["hour_band"], f"{int(r['orders']):,}", fmt_inr(r["aov_gmv"], 2), fmt_inr(r["net_rev_per_order"], 2),
            fmt_inr(r["rider_cost_per_order"], 2), fmt_inr(r["packaging_per_order"], 2), fmt_inr(r["store_cost_per_order"], 2),
            fmt_inr(r["cm_before_store_per_order"], 2, signed=True), fmt_inr(r["cm_per_order"], 2, signed=True),
            fmt_inr(r["total_cm"], 0, signed=True),
        ])
    elems.append(styled_table(hb_rows, [2.9 * cm, 1.5 * cm, 1.6 * cm, 1.7 * cm, 1.5 * cm, 1.4 * cm, 1.6 * cm, 1.9 * cm, 1.8 * cm, 2.3 * cm], styles, small=True))
    elems.append(Spacer(1, 6))
    elems.append(Image(str(CHARTS / "03_cm_by_hour_ist.png"), width=18.2 * cm, height=6.9 * cm))
    elems.append(Paragraph("Figure 2: Only hours 00:00–03:59 IST lose money. Every daytime band earns between +₹90 and +₹99 per order.", styles["caption"]))
    elems.append(PageBreak())

    # City Break-even + Store highlight
    elems.append(Paragraph("Night Contribution Margin &amp; Break-Even Density by City", styles["h2"]))
    elems.append(Image(str(CHARTS / "02_city_night_cm_breakeven.png"), width=18.2 * cm, height=6.7 * cm))
    elems.append(Spacer(1, 4))
    nc_rows = [["City", "Night Orders", "Orders / SN", "CM Pre-Store", "Store Cost/Ord", "CM / Order", "Break-Even / SN", "Gap %", "Total 8-Wk CM"]]
    for r in res["unit_economics"]["city_night_breakeven"]:
        nc_rows.append([
            r["city"], f"{int(r['orders']):,}", f"{r['orders_per_store_night']:.1f}",
            fmt_inr(r["cm_before_store_per_order"], 2, signed=True), fmt_inr(r["store_cost_per_order"], 2),
            fmt_inr(r["cm_per_order"], 2, signed=True), f"{r['breakeven_orders_per_sn']:.1f}",
            f"+{r['orders_gap_pct']:.1f}%", fmt_inr(r["total_cm"], 0, signed=True),
        ])
    elems.append(styled_table(nc_rows, [2.2 * cm, 1.9 * cm, 1.8 * cm, 2.0 * cm, 2.1 * cm, 1.9 * cm, 2.2 * cm, 1.5 * cm, 2.6 * cm], styles, small=True))
    elems.append(Spacer(1, 4))
    elems.append(Paragraph(
        f"<b>Key insight:</b> Variable CM before fixed store cost is positive in every city (₹47.68 to ₹49.65/order). "
        f"Overall break-even density is <b>{res['unit_economics']['breakeven_overall']:.1f} orders/store-night</b> (or <b>{res['unit_economics']['breakeven_full_fee']:.1f}</b> if all orders paid the ₹25 delivery fee). "
        f"Hyderabad (−₹52.14) and Gurugram (−₹50.65) are less than halfway there — explaining why pausing those 8 stores unlocks the biggest immediate savings.",
        styles["body"],
    ))
    elems.append(Spacer(1, 6))

    # M4: Experiment Readout
    elems.append(banner_box(
        "M4: FREE-DELIVERY EXPERIMENT READOUT &amp; NOVELTY CHECK",
        "42,000 assigned users  |  21,098 free_delivery (₹0) vs 20,902 control (₹25)  |  100% compliance  |  W09–W16",
        styles,
    ))
    elems.append(Spacer(1, 3))
    srm = res["experiment"]["srm"]
    cb = res["experiment"]["city_balance"]
    elems.append(Paragraph(
        f"<b>Randomization check:</b> SRM χ² = {srm['chi2']} (p = {srm['p_value']:.4f} — pass). City distribution χ² = {cb['chi2']} (p = {cb['p_value']:.4f} — pass). "
        f"Pre-launch behavioral covariates are tightly balanced: orders/user p = 0.826, GMV/user p = 0.534, on-time rate p = 0.231, AOV p = 0.134. "
        f"One minor flag: account age differs by 2.95 days (253.6 vs 256.6, p = 0.0088, SMD = −0.026 — well below the 0.10 imbalance threshold). "
        f"Treatment compliance is <b>100%</b> (all 15,754 free_delivery night orders paid ₹0; all 13,589 control night orders paid ₹25).",
        styles["body"],
    ))
    eff_rows = [["Metric", "Treat", "Control", "Diff", "95% CI", "Lift %", "p-value"]]
    for e in res["experiment"]["effects"]:
        ci_str = f"[{e['ci_95_low']:.4f}, {e['ci_95_high']:.4f}]"
        p_str = f"{e['p_value']:.2e}" if e["p_value"] < 0.001 else f"{e['p_value']:.4f}"
        eff_rows.append([
            e["metric"], f"{e['treat_mean']:.4f}", f"{e['ctrl_mean']:.4f}",
            f"{e['diff']:+.4f}", ci_str, f"{e['lift_pct']:+.2f}%" if e["lift_pct"] is not None else "—", p_str,
        ])
    elems.append(styled_table(eff_rows, [5.6 * cm, 1.7 * cm, 1.7 * cm, 1.7 * cm, 3.5 * cm, 1.7 * cm, 2.3 * cm], styles, small=True))
    elems.append(Spacer(1, 3))
    elems.append(Image(str(CHARTS / "04_experiment_novelty.png"), width=18.2 * cm, height=6.5 * cm))
    elems.append(Paragraph("Figure 3: Weekly free-delivery lift decays linearly at −4.26 pp/week (r = −0.902, p = 0.0022), hitting −0.03% (p = 0.994) by Week 16.", styles["caption"]))
    elems.append(PageBreak())

    # Bonus 1 & Bonus 2
    elems.append(banner_box(
        "BONUS ANALYSES: DAY-ORDER HALO &amp; 4-WEEK DEMAND FORECAST",
        "Separating correlation from causality (DiD + ITT) and projecting W17–W20 demand with 14-day holdout backtest",
        styles,
    ))
    elems.append(Spacer(1, 6))
    elems.append(Paragraph("Bonus 1: Do Night Users Order More During the Day Too?", styles["h2"]))
    elems.append(Paragraph(
        "A naive post-launch comparison shows virtually no difference (<b>+0.002 day orders/user</b>, +0.05%, p = 0.96). "
        "Using <b>Difference-in-Differences</b> (subtracting each user's W01–W08 pre-launch baseline to remove selection bias), "
        "night users changed by <b>−0.053 orders/user</b> relative to non-night users (95% CI [−0.114, +0.008], p = 0.089; GMV DiD = −₹31.69, p = 0.110). "
        "The randomized <b>ITT DiD</b> (free_delivery vs control) confirms <b>+0.039 orders/user</b> (p = 0.125). Verdict: <b>no causal day-order halo</b>.",
        styles["body"],
    ))
    elems.append(Image(str(CHARTS / "05_bonus_day_halo.png"), width=17.8 * cm, height=6.4 * cm))
    elems.append(Spacer(1, 6))

    elems.append(Paragraph("Bonus 2: 4-Week Night Demand Forecast (W17–W20: 23 Nov – 20 Dec 2026)", styles["h2"]))
    fc = res["bonus_forecast"]
    elems.append(Paragraph(
        f"Modeled daily night orders with OLS linear trend + day-of-week seasonality across all 56 post-launch days. "
        f"<b>14-day holdout backtest (W15–W16): MAPE = {fc['backtest_mape_pct']:.2f}%, MAE = {fc['backtest_mae']:.1f} orders/day, RMSE = {fc['backtest_rmse']:.1f}.</b> "
        f"The trend is significantly negative (<b>{fc['trend_orders_per_day']:+.2f} orders/day</b>, p &lt; 0.0001), projecting <b>13,433 night orders</b> "
        f"over W17–W20 — ~36% below the 5,289 orders/week break-even line across 16 stores.",
        styles["body"],
    ))
    elems.append(Image(str(CHARTS / "06_bonus_4wk_forecast.png"), width=17.8 * cm, height=6.8 * cm))
    elems.append(PageBreak())

    # M3: All 12 Business Questions & SQL Table
    elems.append(banner_box(
        "M3: THE 12 BUSINESS QUESTIONS &amp; SQL QUERIES",
        "Executed directly against data/processed/zippto.db via sql/12_questions.sql — cleaned, delivered IST orders",
        styles,
    ))
    elems.append(Spacer(1, 6))
    ans_summary = [
        ("Q1", "Delivered orders after cleaning (all 16 wks)", "316,981 delivered orders"),
        ("Q2", "Net GMV by city since launch, ranked", "1. Bengaluru ₹3,21,23,771.74 · 2. Mumbai ₹2,91,64,027.49 · 3. Gurugram ₹1,70,17,372.66 · 4. Hyderabad ₹1,68,15,852.52"),
        ("Q3", "Share of orders since launch that are night (%)", "16.89% (29,343 / 173,726)"),
        ("Q4", "Average order value (GMV): night vs day", "Night: ₹475.08  |  Day: ₹575.30"),
        ("Q5", "On-time % (within promised min): night vs day", "Night: 80.31% (15m SLA, avg 12.51m)  |  Day: 66.58% (10m SLA, avg 9.12m)"),
        ("Q6", "Contribution margin/order: night vs day", "Night: −₹21.52  |  Day: +₹97.17  (incl. all 896 store-nights × ₹2,300)"),
        ("Q7", "City with most negative night CM/order", "Hyderabad (−₹52.14/order; Gurugram close 2nd at −₹50.65/order)"),
        ("Q8", "Night repeat rate (≥2 night orders)", "85.72% (7,687 / 8,968 night customers)"),
        ("Q9", "Refund rate (refunded GMV % of GMV)", "Night: 2.72% (4.62% of orders)  |  Day: 1.81% (2.99% of orders)"),
        ("Q10", "Duplicate order rows removed", "3,702 rows (1,133 exact + 2,569 non-identical order_id pairs)"),
        ("Q11", "Raw rows with timestamps in UTC", "102,224 raw rows (all legacy_pos, ISO-8601 'Z' suffix)"),
        ("Q12", "Experiment: night orders/user &amp; % lift", "Free delivery: 0.7467 vs Control: 0.6501 → +14.85% lift (decays to −0.03% by W16)"),
    ]
    q_rows = [["#", "Question", "Answer"]] + [[a, b, c] for a, b, c in ans_summary]
    elems.append(styled_table(q_rows, [1.0 * cm, 6.2 * cm, 11.0 * cm], styles, small=True))
    elems.append(Spacer(1, 8))
    elems.append(Paragraph("SQL Queries (sql/12_questions.sql)", styles["h2"]))
    for qid, obj in res["q12"].items():
        block = KeepTogether([
            Paragraph(f"<b>{obj['question']}</b>", styles["body_sm"]),
            Preformatted(obj["sql"], styles["code"]),
            Spacer(1, 4),
        ])
        elems.append(block)

    elems.append(PageBreak())

    # M7: AI Judgment
    elems.append(banner_box(
        "M7: AI JUDGMENT — WHERE AI HELPED, VERIFICATION &amp; REAL ERRORS CAUGHT",
        "Honest engineering log of human-in-the-loop quality control during this project",
        styles,
    ))
    elems.append(Spacer(1, 6))
    m7_rows = [
        ["Dimension", "Concrete Detail from This Project"],
        ["Where AI Helped",
         "• Rapidly authored vectorized profiling, deterministic cleaning (src/02_build_db.py), and SQLite warehouse schema with indexes.<br/>"
         "• Generated clean SQLite window-function queries for all 12 business questions and automated cross-checking against pandas.<br/>"
         "• Accelerated statistical testing (SRM χ², Welch's t-tests, bootstrap CIs, DiD regressions, OLS seasonality forecast with 14-day backtest).<br/>"
         "• Built the full interactive 5-tab Streamlit dashboard (including zero-API-key SQL-backed 'Ask the Data' chat) and ReportLab PDF pipeline."],
        ["How We Checked It",
         "• <b>Assertion gates in pipeline:</b> Asserted 0 unmapped cities, 0 city-vs-store mismatches, 0 timestamp/economics conflicts across all 2,569 non-identical duplicate pairs, 100% refund-to-parent order match, and exact ₹20,60,800.00 allocation across all 896 store-nights.<br/>"
         "• <b>Dual computation:</b> Every Q1–Q12 metric was computed once in SQLite (sql/12_questions.sql) and independently in pandas — confirmed exact agreement.<br/>"
         "• <b>Visual QA of every chart PNG:</b> Opened and inspected all 6 rendered charts directly via image viewer rather than trusting exit code 0.<br/>"
         "• <b>Sensitivity checks:</b> Tested refund-adjusted goods margin (−₹24.36 vs −₹21.52 night CM), pre-launch night order sanity (0), and holdout backtest (MAPE 4.61%)."],
        ["Where AI Was Wrong<br/>(3 Real Bugs Caught!)",
         "• <b>Bug 1 — Alphabetical week sorting distorted the forecast chart:</b> The first draft of 03_analyze.py labeled Week 9 as 'W9' instead of zero-padded 'W09'. Pandas sorted strings alphabetically (W10..W16, <b>W9</b>, W17..W20), visually making Week 16 look like a sharp demand spike followed by a cliff! Visual inspection immediately caught it and zero-padded all week labels.<br/>"
         "• <b>Bug 2 — SQLite Q12 nested-loop stall:</b> The initial Q12 query put date/night predicates inside a direct LEFT JOIN between 42,000 users and 316,981 orders, stalling for 2+ minutes. Rewriting it to pre-aggregate night orders per customer in a CTE dropped runtime to 0.05s.<br/>"
         "• <b>Bug 3 — Pandas bool auto-casting with keep_default_na=False:</b> In 01_profile.py, comparing orders['is_test'] == 'False' silently returned 0 rows because pandas still cast 'False' to Python bool. Switching to dtype=str caught the exact bug immediately. (Visual QA also caught overlapping text on Chart 05 and '₹−' sign order on Charts 01–03.)"],
    ]
    elems.append(styled_table(m7_rows, [3.6 * cm, 14.6 * cm], styles, small=False))
    elems.append(Spacer(1, 10))
    elems.append(Paragraph("Reproducibility &amp; Repository Deliverables", styles["h2"]))
    elems.append(Paragraph(
        "• <b>Dashboard:</b> <code>app.py</code> (Streamlit, 5 tabs + interactive turnaround simulator + SQL-backed chat).<br/>"
        "• <b>Pipeline &amp; Analysis:</b> <code>src/01_profile.py</code> → <code>src/02_build_db.py</code> → <code>src/03_analyze.py</code> → <code>src/04_build_pdf.py</code>.<br/>"
        "• <b>SQL Queries:</b> <code>sql/12_questions.sql</code> (all 12 business questions runnable directly on <code>data/processed/zippto.db</code>).<br/>"
        "• <b>Reports:</b> <code>reports/Zippto_Night_Owl_CFO_Memo.pdf</code> (1 page), <code>reports/Zippto_Night_Owl_Full_Report.pdf</code>, and <code>reports/Zippto_Night_Owl_Report.md</code>.",
        styles["body"],
    ))

    doc.build(elems, onFirstPage=footer_cb, onLaterPages=footer_cb)
    print(f"Built Full Report PDF: {path}")
    return path


def build_markdown_report(res, dq_audit):
    lines = [
        "# Zippto Night Owl: Are Late-Night Orders Making or Losing Money?",
        "",
        "> **Executive Verdict:** Night orders (00:00–04:00 IST) **lose ₹21.52/order** (**−₹6,31,513** over 8 weeks; **−₹41.05 lakh annualized**), "
        "vs day orders earning **+₹97.17/order** (**+₹1.40 Cr**). **Recommendation: Pause, Don't Kill** — end the ₹25 free-delivery waiver & `NIGHT15` promo, "
        "pause Gurugram & Hyderabad (8 stores), and keep Bengaluru & Mumbai (8 stores) open toward **+₹10.45/order (+₹12.93L/yr)**.",
        "",
        "## M1: Data Quality Audit",
        "",
        "| ID | Issue | Before | Affected | After | Fix |",
        "|---|---|---:|---:|---:|---|",
    ]
    for _, r in dq_audit.iterrows():
        lines.append(f"| {r['issue_id']} | {r['issue']} | {int(r['rows_before']):,} | {int(r['rows_affected']):,} | {int(r['rows_after']):,} | {r['fix']} |")
    lines += [
        "",
        "## M2: Unit Economics Summary (Since Launch: 28 Sep – 22 Nov 2026)",
        "",
        "| Hour Band | Orders | AOV (₹) | Net Rev/Ord | Rider/Ord | Pack/Ord | Store/Ord | CM Pre-Store | CM/Order | Total CM (₹) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in res["unit_economics"]["hour_band"]:
        lines.append(
            f"| {r['hour_band']} | {int(r['orders']):,} | ₹{r['aov_gmv']:.2f} | ₹{r['net_rev_per_order']:.2f} | "
            f"₹{r['rider_cost_per_order']:.2f} | ₹{r['packaging_per_order']:.2f} | ₹{r['store_cost_per_order']:.2f} | "
            f"{fmt_inr(r['cm_before_store_per_order'],2,True)} | **{fmt_inr(r['cm_per_order'],2,True)}** | {fmt_inr(r['total_cm'],0,True)} |"
        )
    lines += [
        "",
        "### Night Break-Even Density by City",
        "",
        "| City | Night Orders | Orders/SN | CM Pre-Store | Store Cost/Ord | CM/Order | Break-Even/SN | Gap % | Total 8-Wk CM |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in res["unit_economics"]["city_night_breakeven"]:
        lines.append(
            f"| {r['city']} | {int(r['orders']):,} | {r['orders_per_store_night']:.1f} | "
            f"{fmt_inr(r['cm_before_store_per_order'],2,True)} | ₹{r['store_cost_per_order']:.2f} | "
            f"**{fmt_inr(r['cm_per_order'],2,True)}** | {r['breakeven_orders_per_sn']:.1f} | +{r['orders_gap_pct']:.1f}% | {fmt_inr(r['total_cm'],0,True)} |"
        )
    lines += [
        "",
        "![Contribution Margin Waterfall](../outputs/charts/01_cm_waterfall_night_vs_day.png)",
        "![City Night CM and Break-Even](../outputs/charts/02_city_night_cm_breakeven.png)",
        "",
        "## M3: The 12 Business Questions & SQL",
        "",
        "| # | Question | Answer |",
        "|---|---|---|",
        "| Q1 | Delivered orders after cleaning (all 16 wks) | **316,981** |",
        "| Q2 | Net GMV by city since launch, ranked | **1. Bengaluru** ₹3,21,23,771.74 · **2. Mumbai** ₹2,91,64,027.49 · **3. Gurugram** ₹1,70,17,372.66 · **4. Hyderabad** ₹1,68,15,852.52 |",
        "| Q3 | Share of orders since launch that are night (%) | **16.89%** (29,343 / 173,726) |",
        "| Q4 | AOV (GMV): night vs day | **Night:** ₹475.08 · **Day:** ₹575.30 |",
        "| Q5 | On-time % (within promised minutes) | **Night:** 80.31% (15-min SLA, avg 12.51m) · **Day:** 66.58% (10-min SLA, avg 9.12m) |",
        "| Q6 | Contribution margin/order (incl. 896 store-nights) | **Night:** −₹21.52 · **Day:** +₹97.17 |",
        "| Q7 | City with most negative night CM/order | **Hyderabad (−₹52.14/order)** (Gurugram 2nd at −₹50.65) |",
        "| Q8 | Night repeat rate (≥2 night orders) | **85.72%** (7,687 / 8,968 customers) |",
        "| Q9 | Refund rate (refunded GMV as % of GMV) | **Night:** 2.72% (4.62% orders) · **Day:** 1.81% (2.99% orders) |",
        "| Q10 | Duplicate order rows removed | **3,702** (1,133 exact + 2,569 non-identical pairs) |",
        "| Q11 | Raw rows with timestamps in UTC | **102,224** (all `legacy_pos`, `'Z'` suffix) |",
        "| Q12 | Experiment night orders/user & % lift | **Free delivery:** 0.7467 vs **Control:** 0.6501 (**+14.85% lift**, decaying to **−0.03%** by W16) |",
        "",
        "Full executable SQL: [`sql/12_questions.sql`](../sql/12_questions.sql).",
        "",
        "## M4: Experiment Readout & Novelty Effect",
        "",
        f"- **SRM:** 21,098 free_delivery vs 20,902 control (χ² = {res['experiment']['srm']['chi2']}, p = {res['experiment']['srm']['p_value']:.4f} — pass).",
        f"- **City balance:** χ² = {res['experiment']['city_balance']['chi2']}, p = {res['experiment']['city_balance']['p_value']:.4f} — pass.",
        "- **Behavioral balance:** pre_orders p = 0.826, pre_gmv p = 0.534, pre_on_time p = 0.231, pre_aov p = 0.134. Minor note: account age differs by 2.95 days (p = 0.0088, SMD = −0.026).",
        "- **Compliance:** 100% (0 fee leakage).",
        "- **Novelty decay:** −4.26 pp/week (r = −0.902, p = 0.0022) — from **+36.57% in W09** to **+7.47% in W15 (n.s.)** and **−0.03% in W16 (p = 0.994)**.",
        "- **Waiver ROI:** −₹2,63,248 net pre-store CM (**−₹129.20 per incremental order**).",
        "",
        "![Experiment Novelty Decay](../outputs/charts/04_experiment_novelty.png)",
        "",
        "## Bonus Analyses",
        "",
        "1. **Day-order halo:** No causal lift. DiD = **−0.053 orders/user** (95% CI [−0.114, +0.008], p = 0.089); ITT DiD = **+0.039** (p = 0.125).",
        "2. **4-week forecast (W17–W20):** **13,433 night orders** (declining at **−1.05 orders/day**, p < 0.0001; 14-day holdout MAPE = **4.61%**).",
        "3. **Ask the Data chat:** Built directly into `app.py` (Tab 5 — zero API key, SQL-backed).",
        "",
        "![Day Order Halo](../outputs/charts/05_bonus_day_halo.png)",
        "![4-Week Forecast](../outputs/charts/06_bonus_4wk_forecast.png)",
        "",
        "## M7: AI Judgment",
        "",
        "- **Where AI helped:** Vectorized ETL, dual SQL/pandas verification, statistical tests, Plotly/Streamlit dashboard, and ReportLab PDF generation.",
        "- **How we verified:** Pipeline assertion gates (₹20,60,800 exact store-night allocation, 0 duplicate conflicts, 100% refund match), SQL-vs-pandas cross-checks, holdout backtesting, and visual inspection of every chart.",
        "- **Where AI was wrong (real bugs caught):** (1) `'W9'` alphabetical sort bug in the forecast chart placing W9 after W16 (caught visually, fixed to `'W09'`); (2) SQLite Q12 nested-loop join stalling 2+ minutes (fixed with CTE pre-aggregation → 0.05s); (3) `pd.read_csv` bool auto-casting with `keep_default_na=False` silently returning 0 rows on string comparison (fixed with `dtype=str`).",
    ]
    md_path = REPORTS / "Zippto_Night_Owl_Report.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Built Markdown report: {md_path}")
    return md_path


def main():
    with open(OUT / "analysis_results.json", "r", encoding="utf-8") as f:
        res = json.load(f)
    dq_audit = pd.read_csv(ROOT / "data" / "processed" / "dq_audit.csv")
    styles = make_styles()

    memo_pdf = build_cfo_memo_pdf(res, styles)
    full_pdf = build_full_report_pdf(res, dq_audit, styles)
    md_path = build_markdown_report(res, dq_audit)

    # Check page count of CFO memo!
    import re
    raw_pdf = memo_pdf.read_bytes()
    pages = len(re.findall(rb"/Type\s*/Page[^s]", raw_pdf))
    print(f"\nCFO Memo page count check: {pages} page(s) (target: 1)")
    raw_full = full_pdf.read_bytes()
    pages_full = len(re.findall(rb"/Type\s*/Page[^s]", raw_full))
    print(f"Full Report page count: {pages_full} page(s) ({full_pdf.stat().st_size/1024:.0f} KB)")


if __name__ == "__main__":
    main()
