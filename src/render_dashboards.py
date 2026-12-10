"""Render the 10-page "Amazon AI Business Operating System" previews.

These PNGs are pixel previews of the BI report pages (layout, KPIs, charts) so the
repository shows the result without Tableau / Power BI installed:
    client_a -> Tableau-style workbook
    client_b -> Power BI-style report

    01 Executive Command Center     06 Competitor Intelligence
    02 AI Business Analyst          07 Forecast & Inventory
    03 Profitability Analytics      08 Product Lifecycle
    04 PPC Control Tower            09 Customer & Returns
    05 SEO & Listing Optimization   10 Scenario Planning

    python src/render_dashboards.py
"""
from __future__ import annotations

import json
import sqlite3
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "warehouse" / "amazon_seller.db"
OUT = ROOT / "dashboard-screenshots"

# Validated categorical + status palette (dataviz reference palette)
BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"
CAT = [BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED]
STATUS = {"RED": "#dc3c3d", "YELLOW": "#fbb315", "GREEN": "#0aac23"}
STAGE = {"Launch": VIOLET, "Growth": AQUA, "Mature": BLUE, "Declining": ORANGE}
INK, INK2, GRID, NEUTRAL, SOFT = "#191919", "#666666", "#e7e7e7", "#c9c9c9", "#f5f6f8"
DIVERGING = LinearSegmentedColormap.from_list("div", ["#c8312f", "#f0a4a0", "#f2f2f2", "#9cc3f0", "#1f5fb0"])

THEMES = {
    "client_a": dict(tool="Tableau", page_bg="#ffffff", panel_bg="#ffffff", header_bg="#ffffff", header_ink=INK, accent=BLUE, border="#d9d9d9"),
    "client_b": dict(tool="Power BI", page_bg="#eef0f3", panel_bg="#ffffff", header_bg="#1f2a44", header_ink="#ffffff", accent=BLUE, border="#eef0f3"),
}
NAV = ["Executive Center", "AI Analyst", "Profitability", "PPC Control Tower", "SEO & Listing", "Competitors", "Forecast & Inventory",
       "Lifecycle", "Customer & Returns", "Scenarios"]
PAGES = ["Executive Command Center", "AI Business Analyst", "Profitability Analytics", "PPC Control Tower", "SEO & Listing Optimization",
         "Competitor Intelligence", "Forecast & Inventory", "Product Lifecycle", "Customer & Returns", "Scenario Planning"]

plt.rcParams.update({"font.family": "DejaVu Sans", "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.titleweight": "bold", "axes.titlesize": 11, "axes.titlecolor": INK,
                     "axes.titlelocation": "left", "axes.titlepad": 10, "font.size": 9, "text.parse_math": False})


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def money_fmt(x, _=None):
    sign, x = ("-" if x < 0 else ""), abs(x)
    if x >= 1e6:
        return f"{sign}${x / 1e6:.1f}M"
    if x >= 1e4:
        return f"{sign}${x / 1e3:.0f}k"
    if x >= 1e3:
        return f"{sign}${x / 1e3:.1f}k"
    return f"{sign}${x:.0f}"


def pct(x, signed=False):
    return f"{x * 100:+.1f}%" if signed else f"{x * 100:.1f}%"


def style_ax(ax, theme, grid_axis="y"):
    ax.set_facecolor(theme["panel_bg"])
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.8)
    if grid_axis == "x":
        ax.grid(axis="y", visible=False)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def page(theme, d, num):
    fig = plt.figure(figsize=(16, 10), dpi=110, facecolor=theme["page_bg"])
    hdr = fig.add_axes([0, 0.93, 1, 0.07])
    hdr.set_facecolor(theme["header_bg"]); hdr.set_xticks([]); hdr.set_yticks([])
    for s in hdr.spines.values():
        s.set_visible(False)
    hdr.text(0.015, 0.55, f"{d['name']}  |  {num:02d} {PAGES[num - 1]}", color=theme["header_ink"], fontsize=19, fontweight="bold", va="center")
    hdr.text(0.985, 0.55, f"Amazon AI Business Intelligence Platform  ·  data to {d['as_of']}",
             color=theme["header_ink"] if theme["tool"] == "Power BI" else INK2, fontsize=10, va="center", ha="right")
    if theme["tool"] == "Tableau":
        fig.add_artist(plt.Line2D([0.015, 0.985], [0.93, 0.93], color=theme["border"], linewidth=1))
    # page navigator
    nav = fig.add_axes([0.015, 0.895, 0.97, 0.03]); nav.axis("off")
    w = 1 / len(PAGES)
    for i, p in enumerate(PAGES):
        on = i + 1 == num
        nav.add_patch(plt.Rectangle((i * w + 0.002, 0.05), w - 0.004, 0.9, color=theme["accent"] if on else (SOFT if theme["tool"] == "Tableau" else "#ffffff"),
                                    transform=nav.transAxes))
        nav.text(i * w + w / 2, 0.5, NAV[i], fontsize=8,
                 ha="center", va="center", color="#ffffff" if on else INK2, fontweight="bold" if on else "normal", transform=nav.transAxes)
    fig.text(0.015, 0.008, f"{theme['tool']} preview rendered from the project warehouse. Synthetic data for demonstration.", fontsize=8, color=INK2)
    return fig


def card(fig, theme, rect, title=None):
    ax = fig.add_axes(rect)
    ax.set_xticks([]); ax.set_yticks([]); ax.set_xlim(0, 1); ax.set_ylim(0, 1)
    ax.set_facecolor(theme["panel_bg"])
    for s in ax.spines.values():
        s.set_color(theme["border"] if theme["tool"] == "Tableau" else theme["panel_bg"])
    if title:
        ax.text(0.015, 0.97, title, fontsize=11, fontweight="bold", color=INK, va="top", transform=ax.transAxes)
    return ax


def kpi_tiles(fig, theme, tiles, top=0.775, height=0.1):
    n = len(tiles)
    w = (0.97 - 0.008 * (n - 1)) / n
    for i, (label, value, delta, good) in enumerate(tiles):
        ax = card(fig, theme, [0.015 + i * (w + 0.008), top, w, height])
        if theme["tool"] == "Power BI":
            ax.add_patch(plt.Rectangle((0, 0), 0.02, 1, transform=ax.transAxes, color=theme["accent"]))
        ax.text(0.07, 0.74, label, fontsize=9.5, color=INK2, transform=ax.transAxes)
        ax.text(0.07, 0.33, value, fontsize=20, fontweight="bold", color=INK, transform=ax.transAxes)
        if delta:
            col = "#006c10" if good else "#b42318"
            ax.text(0.07, 0.08, ("▲ " if delta.startswith("+") else "▼ ") + delta, fontsize=8.5, color=col, transform=ax.transAxes)


def panel(fig, theme, rect, grid_axis="y"):
    if theme["tool"] == "Power BI":
        bg = fig.add_axes([rect[0] - 0.012, rect[1] - 0.04, rect[2] + 0.02, rect[3] + 0.075], zorder=-1)
        bg.set_facecolor("#ffffff"); bg.set_xticks([]); bg.set_yticks([])
        for s in bg.spines.values():
            s.set_visible(False)
    ax = fig.add_axes(rect)
    style_ax(ax, theme, grid_axis)
    return ax


def table(fig, theme, rect, title, header, rows, widths, fontsize=8.3, scale=1.35, highlight=None):
    if theme["tool"] == "Power BI":
        card(fig, theme, [rect[0] - 0.008, rect[1] - 0.01, rect[2] + 0.016, rect[3] + 0.02])
    ax = fig.add_axes(rect); ax.axis("off")
    ax.set_title(title, loc="left")
    tb = ax.table(cellText=rows, colLabels=header, loc="upper left", colWidths=widths, cellLoc="left")
    tb.auto_set_font_size(False); tb.set_fontsize(fontsize); tb.scale(1, scale)
    for (r, c), cell in tb.get_celld().items():
        cell.set_edgecolor(GRID)
        cell.PAD = 0.03 if widths[c] < 0.2 else 0.012
        cell.set_facecolor(theme["panel_bg"])
        if r == 0:
            cell.set_text_props(fontweight="bold", color=INK2); cell.set_facecolor(SOFT)
        elif highlight:
            col = highlight(r - 1, c)
            if col:
                cell.set_text_props(color=col, fontweight="bold")
    return ax


def wrap(t, width):
    return "\n".join(textwrap.wrap(str(t), width))


def sev_dot(ax, x, y, sev, size=0.012):
    ax.plot([x], [y], marker="o", markersize=8, color=STATUS[sev], transform=ax.transAxes, clip_on=False)


def save(fig, cid, num):
    name = PAGES[num - 1].lower().replace(" & ", "_").replace(" ", "_")
    fig.savefig(OUT / f"{cid}_{num:02d}_{name}.png", facecolor=fig.get_facecolor())
    plt.close(fig)


# ----------------------------------------------------------------------------
# data
# ----------------------------------------------------------------------------
def load(con, cid):
    g = lambda sql: pd.read_sql(sql, con, params=(cid,))
    summ = json.loads((ROOT / "outputs" / "executive_summaries.json").read_text())[cid]
    return dict(
        cid=cid, summary=summ,
        name=g("SELECT client_name FROM dim_client WHERE client_id=?").client_name[0],
        as_of=g("SELECT as_of_date FROM v_as_of WHERE client_id=?").as_of_date[0],
        monthly=g("SELECT * FROM v_pnl_monthly WHERE client_id=? ORDER BY year_month"),
        daily=g("SELECT * FROM v_pnl_daily WHERE client_id=? ORDER BY date"),
        prod=g("SELECT * FROM v_product_profitability WHERE client_id=? AND period='L90' ORDER BY net_profit"),
        prod30=g("SELECT * FROM v_product_profitability WHERE client_id=? AND period='L30'"),
        fees=g("SELECT * FROM v_fee_breakdown_l90 WHERE client_id=?"),
        be=g("SELECT * FROM v_break_even WHERE client_id=?"),
        camp=g("SELECT * FROM v_campaign_performance WHERE client_id=? AND period='L30'"),
        tgt=g("SELECT * FROM v_target_performance_l30 WHERE client_id=?"),
        place=g("SELECT * FROM v_placement_performance WHERE client_id=?"),
        st=g("SELECT * FROM v_search_term_analysis WHERE client_id=?"),
        tacos=g("SELECT year_month, SUM(ad_spend)/SUM(total_sales) tacos, SUM(ad_spend)/SUM(ad_sales) acos FROM v_tacos_monthly WHERE client_id=? GROUP BY year_month ORDER BY year_month"),
        inv=g("SELECT h.*, f.units_30d, f.recommended_reorder_units, f.projected_stockout_date FROM v_inventory_health h JOIN forecast_summary f USING (client_id, sku) WHERE h.client_id=?"),
        fc=g("SELECT date, SUM(units_forecast) u, SUM((units_high - units_forecast) * (units_high - units_forecast)) var_hw FROM forecast_daily WHERE client_id=? GROUP BY date ORDER BY date"),
        fcs=g("SELECT * FROM forecast_summary WHERE client_id=?"),
        po=g("SELECT * FROM ai_po_plan WHERE client_id=?"),
        proj=g("SELECT * FROM ai_inventory_projection WHERE client_id=?"),
        alerts=g("SELECT * FROM ai_alerts WHERE client_id=? ORDER BY rank"),
        actions=g("SELECT * FROM ai_action_plan WHERE client_id=? ORDER BY priority"),
        kx=g("SELECT * FROM ai_kpi_explained WHERE client_id=?"),
        rc=g("SELECT * FROM ai_root_cause WHERE client_id=?"),
        listing=g("SELECT * FROM v_listing_quality WHERE client_id=? ORDER BY listing_score"),
        sugg=g("SELECT * FROM ai_listing_suggestions WHERE client_id=? ORDER BY listing_score"),
        ranks=g("SELECT * FROM v_keyword_rank_trend WHERE client_id=?"),
        missing=g("SELECT * FROM v_missing_keywords WHERE client_id=? ORDER BY search_volume_monthly DESC"),
        share=g("SELECT * FROM v_keyword_share_weekly WHERE client_id=? ORDER BY week_start"),
        bench=g("SELECT * FROM v_competitor_benchmark WHERE client_id=?"),
        comp=g("SELECT * FROM ai_competitor_actions WHERE client_id=?"),
        life=g("SELECT * FROM ai_lifecycle WHERE client_id=?"),
        life_w=g("SELECT * FROM ai_lifecycle_weekly WHERE client_id=?"),
        cust=g("SELECT * FROM ai_customer_returns WHERE client_id=?"),
        reasons=g("SELECT * FROM v_returns_by_reason WHERE client_id=?"),
        refund_m=g("SELECT * FROM v_refund_trend_monthly WHERE client_id=?"),
        review_m=g("SELECT * FROM v_review_trend_monthly WHERE client_id=?"),
        neg=g("SELECT * FROM fact_negative_review WHERE client_id=?"),
        sc=g("SELECT * FROM ai_scenarios WHERE client_id=?"),
        sc_sku=g("SELECT * FROM ai_scenarios_sku WHERE client_id=?"),
        grid=g("SELECT * FROM ai_scenario_grid WHERE client_id=?"),
    )


def periods(d):
    daily = d["daily"].copy(); daily["date"] = pd.to_datetime(daily.date)
    end = daily.date.max()
    cur = daily[daily.date > end - pd.Timedelta(days=30)]
    prev = daily[(daily.date <= end - pd.Timedelta(days=30)) & (daily.date > end - pd.Timedelta(days=60))]
    return cur.sum(numeric_only=True), prev.sum(numeric_only=True)


# ----------------------------------------------------------------------------
# 01 Executive Command Center
# ----------------------------------------------------------------------------
def p01_executive(d, th):
    fig = page(th, d, 1)
    s = d["summary"]
    c, p = periods(d)
    kpi_tiles(fig, th, [
        ("Revenue (30d)", money_fmt(c.gross_sales), pct(c.gross_sales / p.gross_sales - 1, True), c.gross_sales >= p.gross_sales),
        ("Net profit", money_fmt(c.net_profit), pct(c.net_profit / p.net_profit - 1, True), c.net_profit >= p.net_profit),
        ("Orders", f"{int(c.orders):,}", pct(c.orders / p.orders - 1, True), c.orders >= p.orders),
        ("TACOS", pct(c.ad_spend / c.gross_sales), f"{(c.ad_spend / c.gross_sales - p.ad_spend / p.gross_sales) * 100:+.1f} pts", c.ad_spend / c.gross_sales <= p.ad_spend / p.gross_sales),
        ("Net margin", pct(c.net_profit / c.net_sales), f"{(c.net_profit / c.net_sales - p.net_profit / p.net_sales) * 100:+.1f} pts", c.net_profit / c.net_sales >= p.net_profit / p.net_sales),
        ("Recoverable profit", money_fmt(s["recoverable"]) + "/mo", None, True),
    ])
    # AI executive summary
    ax = card(fig, th, [0.015, 0.40, 0.475, 0.355], "AI Executive Summary")
    ax.add_patch(plt.Rectangle((0, 0), 0.006, 1, color=VIOLET, transform=ax.transAxes))
    y = 0.86
    for layer, label in (("descriptive", "What happened"), ("diagnostic", "Why"), ("predictive", "What will happen"), ("prescriptive", "What it is worth")):
        ax.text(0.03, y, label, fontsize=8.5, fontweight="bold", color=VIOLET, va="top", transform=ax.transAxes)
        body = wrap(" ".join(s["lines"][layer]), 108)
        ax.text(0.03, y - 0.055, body, fontsize=8.6, color=INK, va="top", transform=ax.transAxes, linespacing=1.3)
        y -= 0.065 + 0.05 * (body.count("\n") + 1)
    ax.text(0.03, y, "Priority", fontsize=8.5, fontweight="bold", color=VIOLET, va="top", transform=ax.transAxes)
    for i, t in enumerate(s["priorities"], 1):
        ax.text(0.03, y - 0.055 * i, f"{i}. {t}", fontsize=8.6, color=INK, va="top", transform=ax.transAxes)
    # risks & opportunities
    for rect, title, items, sev in (([0.505, 0.585, 0.48, 0.17], "Top risks (act now)", s["top_risks"], "RED"),
                                    ([0.505, 0.40, 0.48, 0.17], "Top opportunities", s["top_opportunities"], "GREEN")):
        ax = card(fig, th, rect, title)
        for i, it in enumerate(items[:4]):
            yy = 0.70 - i * 0.19
            sev_dot(ax, 0.03, yy, sev, 0.025)
            ax.text(0.06, yy, f"{it['action_short']}  ·  {it['sku']}", fontsize=9, color=INK, va="center", transform=ax.transAxes)
            ax.text(0.98, yy, f"{money_fmt(it['expected_monthly_impact'])}/mo", fontsize=9, color=INK2, va="center", ha="right", transform=ax.transAxes)
    # monthly trend
    m = d["monthly"]
    labels = [pd.Timestamp(x + "-01").strftime("%b") for x in m.year_month]
    ax = panel(fig, th, [0.05, 0.06, 0.27, 0.25])
    ax.bar(labels, m.gross_sales, color=BLUE, width=0.62)
    ax.yaxis.set_major_formatter(mt.FuncFormatter(money_fmt)); ax.tick_params(axis="x", labelsize=7.5)
    ax.set_title("Monthly revenue")
    ax = panel(fig, th, [0.37, 0.06, 0.27, 0.25])
    ax.bar(labels, m.net_profit, color=[AQUA if v >= 0 else RED for v in m.net_profit], width=0.62)
    ax.yaxis.set_major_formatter(mt.FuncFormatter(money_fmt)); ax.tick_params(axis="x", labelsize=7.5)
    ax.set_title("Monthly net profit")
    # waterfall
    steps = [("Sales", c.gross_sales), ("Promos &\nrefunds", -(c.gross_sales - c.net_sales)), ("Amazon\nfees", -c.amazon_fees), ("COGS", -c.cogs), ("Ads", -c.ad_spend)]
    ax = panel(fig, th, [0.69, 0.06, 0.29, 0.25])
    run = 0
    for i, (lab, v) in enumerate(steps):
        bottom = run if v >= 0 else run + v
        ax.bar(i, abs(v), bottom=bottom, color=BLUE if i == 0 else NEUTRAL, width=0.6)
        ax.text(i, bottom + abs(v) + c.gross_sales * 0.02, money_fmt(v), ha="center", fontsize=7.5, color=INK)
        run += v
    ax.bar(len(steps), run, color=AQUA if run >= 0 else RED, width=0.6)
    ax.text(len(steps), run + c.gross_sales * 0.02, money_fmt(run), ha="center", fontsize=7.5, fontweight="bold")
    ax.set_xticks(range(len(steps) + 1), [x[0] for x in steps] + ["Net\nprofit"], fontsize=7.5)
    ax.yaxis.set_major_formatter(mt.FuncFormatter(money_fmt))
    ax.set_title("Where the money went (30 days)")
    save(fig, d["cid"], 1)


# ----------------------------------------------------------------------------
# 02 AI Business Analyst
# ----------------------------------------------------------------------------
def p02_analyst(d, th):
    fig = page(th, d, 2)
    a, ap = d["alerts"], d["actions"]
    n = a.severity.value_counts()
    kpi_tiles(fig, th, [("Red: act now", str(n.get("RED", 0)), None, False), ("Yellow: watch", str(n.get("YELLOW", 0)), None, False),
                        ("Green: opportunities", str(n.get("GREEN", 0)), None, True),
                        ("Recoverable profit", money_fmt(d["summary"]["recoverable"]) + "/mo", None, True),
                        ("Actions due this week", str((pd.to_datetime(ap.due_date) <= pd.Timestamp(d["as_of"]) + pd.Timedelta(days=7)).sum()), None, True)])
    # what changed and why: ACOS
    k = d["kx"].set_index("kpi").loc["ACOS"]
    ax = card(fig, th, [0.015, 0.50, 0.40, 0.255], "What changed and why")
    ax.text(0.02, 0.80, k.headline, fontsize=11, fontweight="bold", color=INK, va="top", transform=ax.transAxes)
    ax.text(0.02, 0.68, "Main reasons:", fontsize=8.8, fontweight="bold", color=INK2, va="top", transform=ax.transAxes)
    yy = 0.60
    for r_ in k.reasons.split("; "):
        t = wrap("• " + r_, 78)
        ax.text(0.03, yy, t, fontsize=8.5, color=INK, va="top", transform=ax.transAxes)
        yy -= 0.075 * (t.count("\n") + 1)
    ax.text(0.02, yy - 0.01, wrap("Actions: " + k.actions, 82), fontsize=8.5, color=INK, va="top", transform=ax.transAxes)
    ax.text(0.98, 0.80, f"Expected saving\n{money_fmt(k.expected_monthly_saving)}/mo", fontsize=9.5, fontweight="bold", color="#006c10",
            ha="right", va="top", transform=ax.transAxes)
    # #1 action across four AI layers
    top = ap.iloc[0]
    ax = card(fig, th, [0.015, 0.05, 0.40, 0.42], f"Priority #1 through the four AI layers  ·  {top.sku}")
    yy = 0.86
    for lab, col, txt in (("1 Descriptive: what happened", BLUE, top.descriptive), ("2 Diagnostic: why", ORANGE, top.diagnostic),
                          ("3 Prescriptive: what to do", AQUA, top.prescriptive), ("4 Predictive: what will happen", VIOLET, top.predictive)):
        ax.add_patch(plt.Rectangle((0.02, yy - 0.035), 0.012, 0.04, color=col, transform=ax.transAxes))
        ax.text(0.045, yy, lab, fontsize=9, fontweight="bold", color=INK, va="top", transform=ax.transAxes)
        t = wrap(txt, 84)
        ax.text(0.045, yy - 0.05, t, fontsize=8.3, color=INK2, va="top", transform=ax.transAxes, linespacing=1.3)
        yy -= 0.09 + 0.043 * (t.count("\n") + 1)
    # ranked action table
    t = ap.head(16)
    rows = [[str(r.priority), r.severity.title(), textwrap.shorten(r.action_short, 44), r.sku, money_fmt(r.expected_monthly_impact),
             r.difficulty, r.owner, f"{r.confidence * 100:.0f}%", pd.Timestamp(r.due_date).strftime("%b %d")] for r in t.itertuples()]
    sev_col = {"Red": "#b42318", "Yellow": "#9a6700", "Green": "#006c10"}
    table(fig, th, [0.44, 0.05, 0.535, 0.68], "Ranked action plan (sorted by impact x confidence)",
          ["#", "Status", "Action", "SKU", "Impact/mo", "Difficulty", "Owner", "Conf.", "Due"], rows,
          [0.04, 0.08, 0.33, 0.11, 0.1, 0.09, 0.1, 0.07, 0.08], fontsize=8.2, scale=1.62,
          highlight=lambda r, c: sev_col.get(rows[r][1]) if c == 1 else None)
    save(fig, d["cid"], 2)


# ----------------------------------------------------------------------------
# 03 Profitability Analytics
# ----------------------------------------------------------------------------
def p03_profit(d, th):
    fig = page(th, d, 3)
    pr, f, be = d["prod"], d["fees"].set_index("sku"), d["be"].set_index("sku")
    tot = f.sum(numeric_only=True)
    loss = pr[pr.net_profit < 0]
    kpi_tiles(fig, th, [("Net sales (90d)", money_fmt(tot.net_sales), None, True), ("Net profit (90d)", money_fmt(tot.net_profit), None, True),
                        ("Net margin", pct(tot.net_profit / tot.net_sales), None, True), ("Amazon fees", pct((tot.referral_fees + tot.fba_fees + tot.storage_fees + tot.inbound_other_fees + tot.refund_fees) / tot.gross_sales) + " of sales", None, True),
                        ("Refunds (90d)", money_fmt(tot.refunds), None, False), ("Loss-making SKUs", str(len(loss)), None, False)])
    # profit by SKU
    ax = panel(fig, th, [0.075, 0.40, 0.26, 0.32], "x")
    ax.barh(pr.sku, pr.net_profit, color=[RED if v < 0 else BLUE for v in pr.net_profit], height=0.62)
    ax.axvline(0, color=INK2, linewidth=0.8)
    ax.xaxis.set_major_formatter(mt.FuncFormatter(money_fmt))
    ax.set_title("Which products make / lose money (90d)")
    for y, (v, mg) in enumerate(zip(pr.net_profit, pr.net_margin)):
        ax.text(max(v, 0) + pr.net_profit.abs().max() * 0.03, y, f"{mg * 100:.0f}%", va="center", fontsize=7.5, color=INK2)
    # cost stack per $ of sales
    order = pr.sku.tolist()
    comp = pd.DataFrame({"COGS": f.cogs, "Referral": f.referral_fees, "FBA": f.fba_fees, "Storage": f.storage_fees,
                         "Refunds & returns": f.refunds + f.refund_fees, "Promotions": f.promotions, "Other fees": f.inbound_other_fees,
                         "Ads": f.ad_spend}).div(f.gross_sales, axis=0).reindex(order)
    comp["Net profit"] = (f.net_profit / f.gross_sales).reindex(order)
    ax = panel(fig, th, [0.43, 0.40, 0.40, 0.32], "x")
    left = np.zeros(len(comp))
    cols = [BLUE, ORANGE, AQUA, YELLOW, RED, MAGENTA, VIOLET, GREEN]
    for (name, col) in zip(comp.columns[:-1], cols):
        ax.barh(comp.index, comp[name], left=left, color=col, height=0.62, edgecolor=th["panel_bg"], linewidth=1.2, label=name)
        left += comp[name].values
    prof = comp["Net profit"].clip(lower=0)
    ax.barh(comp.index, prof, left=left, color=NEUTRAL, height=0.62, edgecolor=th["panel_bg"], linewidth=1.2, label="Net profit")
    ax.xaxis.set_major_formatter(mt.PercentFormatter(1.0, decimals=0)); ax.set_xlim(0, 1.15)
    ax.axvline(1.0, color=INK, linewidth=1)
    ax.text(1.005, -0.9, "costs above 100% = loss", fontsize=7, color=INK2, va="center")
    ax.set_title("Fees breakdown: where each $1 of sales goes")
    ax.legend(frameon=False, fontsize=7.5, loc="center left", bbox_to_anchor=(1.0, 0.5))
    # break-even table
    t = be.reindex(order[::-1])
    rows = []
    for s_, r in t.iterrows():
        rows.append([s_, f"${r.list_price:.2f}", f"${r.break_even_price:.2f}", pct(r.list_price / r.break_even_price - 1, True),
                     f"${r.cogs_per_unit:.2f}", f"${r.fba_fee_per_unit:.2f}", f"${r.ad_spend_per_unit:.2f}", pct(r.refund_pct),
                     money_fmt(f.loc[s_].refunds + f.loc[s_].refund_fees), money_fmt(f.loc[s_].net_profit)])
    table(fig, th, [0.015, 0.04, 0.97, 0.28], "Unit economics, break-even price and return impact (90 days)",
          ["SKU", "Price", "Break-even price", "Headroom", "COGS/unit", "FBA/unit", "Ads/unit", "Refund %", "Return & refund cost", "Net profit"], rows,
          [0.1, 0.08, 0.12, 0.09, 0.09, 0.09, 0.09, 0.09, 0.13, 0.1], fontsize=8.2, scale=1.18,
          highlight=lambda r, c: "#b42318" if c in (3, 9) and rows[r][c].startswith("-") else None)
    save(fig, d["cid"], 3)


# ----------------------------------------------------------------------------
# 04 PPC Control Tower
# ----------------------------------------------------------------------------
def p04_ppc(d, th):
    fig = page(th, d, 4)
    cp, st = d["camp"].copy(), d["st"]
    be = st.groupby("sku").breakeven_acos.first()
    sp, sales = cp.spend.sum(), cp.ad_sales.sum()
    clicks, imps, orders = cp.clicks.sum(), cp.impressions.sum(), cp.ad_orders.sum()
    waste = st[st.is_wasted_spend == 1].spend.sum()
    kpi_tiles(fig, th, [("Ad spend (30d)", money_fmt(sp), None, True), ("Ad sales", money_fmt(sales), None, True),
                        ("ACOS", pct(sp / sales), None, True), ("ROAS", f"{sales / sp:.2f}", None, True),
                        ("TACOS", pct(sp / d["prod30"].gross_sales.sum()), None, True), ("CPC", f"${sp / clicks:.2f}", None, True),
                        ("CTR", pct(clicks / imps).replace("%", "") + "%", None, True), ("CVR", pct(orders / clicks), None, True),
                        ("Wasted (90d)", money_fmt(waste), None, False)])
    # campaign level
    cp["be"] = cp.sku.map(be)
    cpt = cp.sort_values("spend").tail(12)
    ax = panel(fig, th, [0.11, 0.42, 0.24, 0.31], "x")
    ax.barh(cpt.campaign_name.str.replace("SP | ", ""), cpt.acos * 100, color=[RED if a > b else BLUE for a, b in zip(cpt.acos, cpt.be)], height=0.6)
    ax.scatter(cpt.be * 100, range(len(cpt)), marker="|", s=200, color=INK, linewidths=2, zorder=3, label="Break-even ACOS")
    ax.set_xlim(0, min(cpt.acos.max() * 110, 160)); ax.tick_params(axis="y", labelsize=7.5)
    ax.xaxis.set_major_formatter(mt.PercentFormatter(decimals=0))
    ax.set_title("Campaign level: ACOS vs break-even")
    ax.legend(frameon=False, fontsize=7.5, loc="lower right", bbox_to_anchor=(1.0, 1.0))
    # placement level
    pl = d["place"].copy()
    pl["kind"] = pl.campaign_name.str.split(" | ").str[-1]
    g = pl.groupby(["kind", "placement"])[["spend", "ad_sales"]].sum()
    g["acos"] = g.spend / g.ad_sales
    ax = panel(fig, th, [0.41, 0.42, 0.25, 0.31])
    kinds, places = ["Exact", "Broad", "Auto"], ["Top of Search", "Rest of Search", "Product Pages"]
    for j, plc in enumerate(places):
        vals = [g.loc[(k, plc)].acos * 100 for k in kinds]
        ax.bar(np.arange(3) + (j - 1) * 0.26, vals, width=0.24, color=[BLUE, ORANGE, AQUA][j], label=plc, edgecolor=th["panel_bg"], linewidth=1)
    ax.set_xticks(range(3), [k + " campaigns" for k in kinds], fontsize=8)
    ax.yaxis.set_major_formatter(mt.PercentFormatter(decimals=0))
    ax.legend(frameon=False, fontsize=7.5, loc="upper left")
    ax.set_title("Placement level: ACOS (last 4 weeks)")
    # keyword level table
    tg = d["tgt"].sort_values("spend", ascending=False).head(9)
    rows = [[textwrap.shorten(r.keyword_text, 26), r.match_type.replace("TARGETING_EXPRESSION_PREDEFINED", "AUTO")[:6], money_fmt(r.spend), pct(r.acos) if r.ad_sales else "n/a",
             pct(r.cvr)] for r in tg.itertuples()]
    table(fig, th, [0.71, 0.42, 0.275, 0.31], "Keyword / target level (30d)", ["Target", "Match", "Spend", "ACOS", "CVR"], rows,
          [0.42, 0.14, 0.14, 0.15, 0.15], fontsize=8, scale=1.32)
    # search term level
    neg = (st[st.recommendation == "Add as negative exact"].groupby(["customer_search_term", "campaign_name"], as_index=False)[["clicks", "spend"]].sum()
           .sort_values("spend", ascending=False).head(7))
    rows = [[textwrap.shorten(t, 30), c.replace("SP | ", ""), str(int(k)), f"${s:,.0f}"] for t, c, k, s in zip(neg.customer_search_term, neg.campaign_name, neg.clicks, neg.spend)]
    table(fig, th, [0.015, 0.04, 0.47, 0.28], "Search term level: add as negative exact (0 orders, 90d)", ["Search term", "Campaign", "Clicks", "Spend"], rows,
          [0.42, 0.3, 0.12, 0.14], fontsize=8.2, scale=1.3)
    hv = st[st.recommendation == "Harvest to exact campaign"].sort_values("ad_sales", ascending=False).head(7)
    rows = [[textwrap.shorten(r.customer_search_term, 30), r.sku, str(int(r.ad_orders)), pct(r.acos), pct(r.breakeven_acos)] for r in hv.itertuples()]
    table(fig, th, [0.515, 0.04, 0.47, 0.28], "Search term level: harvest to exact match", ["Search term", "SKU", "Orders", "ACOS", "Break-even"], rows,
          [0.42, 0.16, 0.12, 0.14, 0.16], fontsize=8.2, scale=1.3)
    save(fig, d["cid"], 4)


# ----------------------------------------------------------------------------
# 05 SEO & Listing Optimization
# ----------------------------------------------------------------------------
def p05_seo(d, th):
    fig = page(th, d, 5)
    lq, rk, ms, sh = d["listing"], d["ranks"], d["missing"], d["share"]
    latest = sh[sh.week_start == sh.week_start.max()]
    kpi_tiles(fig, th, [("Avg listing score", f"{lq.listing_score.mean():.0f}/100", None, True),
                        ("Keywords indexed", f"{latest.keywords_indexed.sum()}/{latest.keywords_tracked.sum()}", None, True),
                        ("Keywords in top 10", str(int(latest.keywords_top10.sum())), None, True),
                        (f"Missing keywords ({ms.search_volume_monthly.sum() / 1000:.0f}k searches/mo)", str(len(ms)), None, False),
                        ("Ranks lost 10+", str(int((rk.rank_change >= 10).sum())), None, False)])
    ax = panel(fig, th, [0.075, 0.40, 0.19, 0.33], "x")
    ax.barh(lq.sku, lq.listing_score, color=[STATUS["RED"] if v < 60 else STATUS["YELLOW"] if v < 75 else BLUE for v in lq.listing_score], height=0.62)
    ax.set_xlim(0, 100); ax.set_title("Listing quality score")
    for y, v in enumerate(lq.listing_score):
        ax.text(v + 1.5, y, f"{v:.0f}", va="center", fontsize=7.5, color=INK2)
    # keyword ranking table
    r = rk.dropna(subset=["rank_now"]).sort_values("rank_change", ascending=False).head(9)
    rows = [[textwrap.shorten(x.keyword, 26), x.sku, f"{x.search_volume_monthly / 1000:.0f}k", str(int(x.rank_12w_ago)) if pd.notna(x.rank_12w_ago) else "-",
             str(int(x.rank_now)), f"{x.rank_change:+.0f}" if pd.notna(x.rank_change) else "-"] for x in r.itertuples()]
    table(fig, th, [0.31, 0.40, 0.33, 0.33], "Keyword ranking: biggest movers (12 weeks)", ["Keyword", "SKU", "Volume", "Was", "Now", "Change"], rows,
          [0.36, 0.17, 0.11, 0.1, 0.1, 0.13], fontsize=8, scale=1.38, highlight=lambda i, c: "#b42318" if c == 5 and rows[i][5].startswith("+") else None)
    # keyword gap + index status
    rows = [[textwrap.shorten(x.keyword, 28), x.sku, f"{x.search_volume_monthly / 1000:.0f}k", "Yes" if x.is_indexed == 1 else "No",
             str(int(x.latest_rank)) if pd.notna(x.latest_rank) else "-"] for x in ms.head(9).itertuples()]
    table(fig, th, [0.675, 0.40, 0.31, 0.33], "Keyword gap and index status", ["Missing keyword", "SKU", "Volume", "Indexed", "Rank"], rows,
          [0.42, 0.18, 0.13, 0.13, 0.12], fontsize=8, scale=1.38, highlight=lambda i, c: "#b42318" if c == 3 and rows[i][3] == "No" else None)
    # AI suggestions for the two weakest listings
    for k, (rect, s) in enumerate(zip(([0.015, 0.04, 0.48, 0.30], [0.505, 0.04, 0.48, 0.30]), d["sugg"].head(2).itertuples())):
        ax = card(fig, th, rect, f"AI listing suggestions · {s.sku} (score {s.listing_score:.0f}, est. +{s.expected_cvr_lift * 100:.0f}% conversion)")
        yy = 0.83
        for lab, txt in (("Title now", s.title_now), ("Title suggested", s.title_suggested), ("Bullets", s.bullet_suggestions),
                         ("Description", s.description_suggestion), ("Images", s.image_suggestions)):
            t = wrap(txt, 98)
            ax.text(0.02, yy, lab, fontsize=8.3, fontweight="bold", color=INK2, va="top", transform=ax.transAxes)
            ax.text(0.2, yy, t, fontsize=8.1, color=INK, va="top", transform=ax.transAxes, linespacing=1.25)
            yy -= 0.06 * (t.count("\n") + 1) + 0.045
    save(fig, d["cid"], 5)


# ----------------------------------------------------------------------------
# 06 Competitor Intelligence
# ----------------------------------------------------------------------------
def p06_competitors(d, th):
    fig = page(th, d, 6)
    b, ca = d["bench"], d["comp"].sort_values("sku")
    under = (ca.our_price > ca.cheapest_price * 1.15).sum()
    kpi_tiles(fig, th, [("SKUs priced 15%+ above cheapest", str(under), None, False),
                        ("Avg rating: us vs them", f"{ca.our_rating.mean():.2f} vs {ca.avg_competitor_rating.mean():.2f}", None, True),
                        ("Review growth 12w: us vs avg rival", f"{ca.our_review_growth_12w.sum():,} vs {int(ca.avg_competitor_review_growth_12w.sum()):,}", None, False),
                        ("Est. organic click share", pct(ca.est_organic_click_share.mean()), None, True)])
    skus = ca.sku.tolist()
    # price ladder
    ax = panel(fig, th, [0.075, 0.42, 0.26, 0.31], "x")
    for i, s in enumerate(skus):
        g = b[b.sku == s]
        ax.plot([g.competitor_price.min(), g.competitor_price.max()], [i, i], color=NEUTRAL, linewidth=2, zorder=1)
        ax.scatter(g.competitor_price, [i] * len(g), s=34, color=ORANGE, zorder=2, edgecolor=th["panel_bg"], linewidth=1.5, label="Competitors" if i == 0 else None)
        ax.scatter(g.our_price.iloc[0], i, s=46, color=BLUE, zorder=3, marker="D", edgecolor=th["panel_bg"], linewidth=1.5, label="Our price" if i == 0 else None)
    ax.set_yticks(range(len(skus)), skus); ax.xaxis.set_major_formatter(mt.FuncFormatter(lambda x, _: f"${x:.0f}"))
    ax.legend(frameon=False, fontsize=7.5, loc="lower right", bbox_to_anchor=(1.0, 1.0), ncol=2); ax.set_title("Competitor pricing")
    # rating comparison
    ax = panel(fig, th, [0.40, 0.42, 0.17, 0.31], "x")
    yy = np.arange(len(skus))
    ax.barh(yy + 0.2, ca.our_rating, height=0.36, color=BLUE, label="Us")
    ax.barh(yy - 0.2, ca.avg_competitor_rating, height=0.36, color=ORANGE, label="Rival avg")
    ax.set_xlim(3.8, 4.9); ax.set_yticks(yy, skus); ax.legend(frameon=False, fontsize=7.5, loc="upper center", bbox_to_anchor=(0.5, -0.07), ncol=2)
    ax.set_title("Rating comparison")
    # review growth
    ax = panel(fig, th, [0.64, 0.42, 0.15, 0.31], "x")
    ax.barh(yy + 0.2, ca.our_review_growth_12w, height=0.36, color=BLUE, label="Us")
    ax.barh(yy - 0.2, ca.avg_competitor_review_growth_12w, height=0.36, color=ORANGE, label="Rival avg")
    ax.set_yticks(yy, [""] * len(skus)); ax.set_title("New reviews, 12 weeks")
    # keyword share
    ax = panel(fig, th, [0.83, 0.42, 0.155, 0.31], "x")
    ax.barh(yy, ca.est_organic_click_share * 100, color=AQUA, height=0.6)
    ax.set_yticks(yy, [""] * len(skus)); ax.xaxis.set_major_formatter(mt.PercentFormatter(decimals=0))
    ax.set_title("Keyword share (est.)")
    # recommendations
    rows = [[r.sku, f"${r.our_price:.2f}", f"{r.cheapest_competitor} ${r.cheapest_price:.2f}", textwrap.shorten(r.recommendations.replace(" | ", "; "), 118)]
            for r in ca.sort_values("our_price", ascending=False).itertuples() if r.recommendations != "Hold position"][:8]
    table(fig, th, [0.015, 0.04, 0.97, 0.29], "AI recommendations (match price, improve images, add keywords, grow reviews)",
          ["SKU", "Our price", "Cheapest rival", "Recommendation"], rows, [0.08, 0.07, 0.14, 0.71], fontsize=8.1, scale=1.3)
    save(fig, d["cid"], 6)


# ----------------------------------------------------------------------------
# 07 Forecast & Inventory
# ----------------------------------------------------------------------------
def p07_forecast(d, th):
    fig = page(th, d, 7)
    fcs, po = d["fcs"], d["po"]
    kpi_tiles(fig, th, [("Next 30 days sales", money_fmt(fcs.revenue_30d.sum()), None, True), ("Next 90 days sales", money_fmt(fcs.revenue_90d.sum()), None, True),
                        ("Back-test WAPE", pct(fcs.backtest_wape.mean()), f"{(fcs.backtest_wape.mean() - fcs.naive_wape.mean()) * 100:+.1f} pts vs naive", True),
                        ("PO value to place", money_fmt(po.po_cost.sum()), None, True), ("Stock-out revenue risk", money_fmt(po.stockout_revenue_risk.sum()), None, False),
                        ("Overstock cost risk (12m)", money_fmt(po.overstock_cost_risk_12m.sum()), None, False)])
    daily = d["daily"].copy(); daily["date"] = pd.to_datetime(daily.date)
    hist = daily.set_index("date").units.rolling(7).mean().dropna()
    hist = hist[hist.index > hist.index.max() - pd.Timedelta(days=200)]
    fc = d["fc"].copy(); fc["date"] = pd.to_datetime(fc.date)
    hw = np.sqrt(fc.var_hw) / np.sqrt(7)
    fc["u7"] = fc.u.rolling(7, min_periods=1).mean()
    ax = panel(fig, th, [0.05, 0.42, 0.44, 0.31])
    ax.plot(hist.index, hist.values, color=BLUE, linewidth=2)
    ax.fill_between(fc.date, (fc.u7 - hw).clip(lower=0), fc.u7 + hw, color=BLUE, alpha=0.15, linewidth=0)
    ax.plot(fc.date, fc.u7, color=BLUE, linewidth=2, linestyle=(0, (4, 3)))
    ax.axvline(pd.Timestamp(d["as_of"]), color=INK2, linewidth=0.8)
    ax.text(pd.Timestamp(d["as_of"]), ax.get_ylim()[1] * 0.95, "  forecast", color=INK2, fontsize=8.5)
    ax.xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%b"))
    ax.set_title("Demand forecast: units/day (7-day avg) with 90% band")
    # replenishment forecast for at-risk SKUs
    pr = d["proj"].copy(); pr["date"] = pd.to_datetime(pr.date)
    risk = po[(po.po_units > 0)].sort_values("stockout_revenue_risk", ascending=False).sku.head(2).tolist()
    ax = panel(fig, th, [0.56, 0.42, 0.42, 0.31])
    for i, s in enumerate(risk):
        g = pr[pr.sku == s]
        col = [BLUE, ORANGE][i]
        ax.plot(g.date, g.projected_on_hand, color=col, linewidth=2, linestyle=(0, (4, 3)))
        ax.plot(g.date, g.projected_on_hand_with_po, color=col, linewidth=2)
        ax.text(g.date.iloc[-1], g.projected_on_hand_with_po.iloc[-1], f" {s} with PO", color=INK, fontsize=8, va="center")
        ax.text(g.date.iloc[-1], g.projected_on_hand.iloc[-1], f" {s} no PO", color=INK2, fontsize=8, va="bottom")
    ax.set_xlim(pr.date.min(), pr.date.max() + pd.Timedelta(days=28))
    ax.xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%b %d"))
    ax.set_title("Replenishment forecast: projected units on hand")
    # PO planning table
    t = po.sort_values(["po_units", "stockout_revenue_risk", "overstock_cost_risk_12m"], ascending=False)
    rows = [[r.sku, r.stock_status.title(), f"{int(r.on_hand):,}", f"{int(r.inbound):,}", f"{r.days_of_cover:.0f}", f"{int(r.po_units):,}" if r.po_units else "-",
             money_fmt(r.po_cost) if r.po_units else "-", (r.order_by + (" (overdue)" if r.order_by < d["as_of"] else "")) if r.po_units else "-",
             r.projected_stockout_date if isinstance(r.projected_stockout_date, str) else "-", money_fmt(r.stockout_revenue_risk) if r.stockout_revenue_risk else "-",
             money_fmt(r.overstock_cost_risk_12m) if r.overstock_cost_risk_12m else "-"] for r in t.itertuples()]
    table(fig, th, [0.015, 0.04, 0.97, 0.30], "Purchase order planning, stock-out and overstock cost risk",
          ["SKU", "Status", "On hand", "Inbound", "Days cover", "PO units", "PO cost", "Order by", "Stock-out date", "Stock-out risk", "Overstock risk"], rows,
          [0.08, 0.1, 0.07, 0.07, 0.08, 0.08, 0.08, 0.13, 0.1, 0.1, 0.1], fontsize=8, scale=1.18,
          highlight=lambda i, c: "#b42318" if (c == 7 and "overdue" in rows[i][7]) or (c == 1 and rows[i][1] in ("Out Of Stock", "Reorder Now")) else None)
    save(fig, d["cid"], 7)


# ----------------------------------------------------------------------------
# 08 Product Lifecycle
# ----------------------------------------------------------------------------
def p08_lifecycle(d, th):
    fig = page(th, d, 8)
    life, lw = d["life"], d["life_w"].copy()
    lw["week_start"] = pd.to_datetime(lw.week_start)
    n = life.stage.value_counts()
    kpi_tiles(fig, th, [(f"{s}", f"{n.get(s, 0)} SKU" + ("" if n.get(s, 0) == 1 else "s"), None, True) for s in ("Launch", "Growth", "Mature", "Declining")])
    order = {"Launch": 0, "Growth": 1, "Mature": 2, "Declining": 3}
    life = life.assign(o=life.stage.map(order)).sort_values(["o", "sku"])
    # small multiples
    for i, r in enumerate(life.itertuples()):
        col, row = i % 5, i // 5
        ax = panel(fig, th, [0.04 + col * 0.192, 0.565 - row * 0.165, 0.165, 0.12])
        g = lw[lw.sku == r.sku].set_index("week_start").share_of_sales.rolling(4, min_periods=1).mean() * 100
        ax.plot(g.index, g.values, color=STAGE[r.stage], linewidth=2)
        ax.fill_between(g.index, 0, g.values, color=STAGE[r.stage], alpha=0.12, linewidth=0)
        ax.set_ylim(0, max(g.max() * 1.25, 1)); ax.yaxis.set_major_formatter(mt.PercentFormatter(decimals=0))
        ax.xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%b")); ax.tick_params(labelsize=7)
        ax.set_title(f"{r.sku}  ·  {r.stage}", fontsize=9, pad=4)
    fig.text(0.04, 0.715, "Share of account sales by week (4-week average). Share, not dollars, so Q4 seasonality does not look like growth.", fontsize=8.5, color=INK2)
    rows = [[r.sku, r.stage, f"{r.age_months:.0f} mo", textwrap.shorten(r.rationale, 62), textwrap.shorten(r.playbook, 92)] for r in life.itertuples()]
    table(fig, th, [0.015, 0.04, 0.97, 0.30], "Automatic stage classification and playbook", ["SKU", "Stage", "Age", "Why", "Playbook"], rows,
          [0.08, 0.08, 0.06, 0.3, 0.48], fontsize=8, scale=1.17,
          highlight=lambda i, c: {"Launch": VIOLET, "Growth": "#007a63", "Declining": "#c2410c"}.get(rows[i][1]) if c == 1 else None)
    save(fig, d["cid"], 8)


# ----------------------------------------------------------------------------
# 09 Customer & Returns
# ----------------------------------------------------------------------------
def p09_customer(d, th):
    fig = page(th, d, 9)
    cu, rs, rf, rv, ng = d["cust"], d["reasons"], d["refund_m"], d["review_m"], d["neg"]
    asof = pd.Timestamp(d["as_of"])
    ng["review_date"] = pd.to_datetime(ng.review_date)
    kpi_tiles(fig, th, [("Return rate (90d)", pct(cu.returned_units_l90.sum() / cu.units_l90.sum()), None, False),
                        ("Refunds (90d)", money_fmt(cu.refunds_l90.sum()), None, False), ("Return cost (90d)", money_fmt(cu.return_cost_l90.sum()), None, False),
                        ("1-2 star reviews (90d)", str(int((ng.review_date > asof - pd.Timedelta(days=90)).sum())), None, False)])
    # return reasons for the top-5 SKUs by returns
    top = cu.sort_values("returned_units_l90", ascending=False).sku.head(5).tolist()
    pv = rs[rs.sku.isin(top)].pivot_table(index="sku", columns="reason", values="returned_units", aggfunc="sum").fillna(0).reindex(top[::-1])
    keep = pv.sum().sort_values(ascending=False).index[:6]
    pv = pd.concat([pv[keep], pv.drop(columns=keep).sum(axis=1).rename("OTHER")], axis=1)
    ax = panel(fig, th, [0.08, 0.42, 0.27, 0.30], "x")
    left = np.zeros(len(pv))
    for col, c in zip(pv.columns, CAT):
        ax.barh(pv.index, pv[col], left=left, color=c, height=0.62, edgecolor=th["panel_bg"], linewidth=1.2, label=col.replace("_", " ").title())
        left += pv[col].values
    ax.legend(frameon=False, fontsize=7, loc="lower right")
    ax.set_title("Return reasons, top 5 SKUs (90d)")
    # refund trend
    rf = rf.copy(); rf = rf[rf.year_month <= d["as_of"][:7]]
    acct = rf.groupby("year_month")[["refunds", "gross_sales"]].sum()
    worst = cu.sort_values("return_rate", ascending=False).sku.iloc[0]
    w = rf[rf.sku == worst].set_index("year_month")
    lab = [pd.Timestamp(x + "-01").strftime("%b") for x in acct.index]
    ax = panel(fig, th, [0.41, 0.42, 0.26, 0.30])
    ax.plot(lab, acct.refunds / acct.gross_sales * 100, color=BLUE, linewidth=2, marker="o", markersize=3.5)
    ax.plot(lab, (w.refund_rate * 100).reindex(acct.index).values, color=ORANGE, linewidth=2, marker="o", markersize=3.5)
    ax.text(len(lab) - 0.7, (acct.refunds / acct.gross_sales).iloc[-1] * 100, " Account", fontsize=8, va="center")
    ax.text(len(lab) - 0.7, w.refund_rate.reindex(acct.index).iloc[-1] * 100, f" {worst}", fontsize=8, va="center")
    ax.set_xlim(-0.5, len(lab) + 1.2); ax.yaxis.set_major_formatter(mt.PercentFormatter(decimals=0)); ax.tick_params(axis="x", labelsize=7.5)
    ax.set_title("Refund trend (refunds as % of sales)")
    # review trend: negative share by month, flagged SKUs vs rest
    rv = rv[rv.year_month <= d["as_of"][:7]]
    flag = cu.sort_values("return_rate", ascending=False).sku.head(2).tolist()
    ax = panel(fig, th, [0.73, 0.42, 0.255, 0.30])
    for i, grp in enumerate([flag, [s for s in rv.sku.unique() if s not in flag]]):
        g = rv[rv.sku.isin(grp)].groupby("year_month")[["new_negative_reviews", "new_reviews"]].sum()
        g = g.new_negative_reviews.rolling(3, min_periods=1).sum() / g.new_reviews.rolling(3, min_periods=1).sum() * 100
        lab = [pd.Timestamp(x + "-01").strftime("%b") for x in g.index]
        ax.plot(lab, g.values, color=[ORANGE, BLUE][i], linewidth=2)
        ax.text(len(lab) - 0.7, g.values[-1], " " + (" & ".join(flag) if i == 0 else "Other SKUs"), fontsize=7.5, va="center")
    ax.set_xlim(-0.5, len(lab) + 3.5); ax.yaxis.set_major_formatter(mt.PercentFormatter(decimals=0)); ax.tick_params(axis="x", labelsize=7.5)
    ax.set_title("Review trend: share of 1-2 star reviews (3-mo)")
    # damaging products table
    rows = [[r.sku, f"{int(r.units_l90):,}", pct(r.return_rate), money_fmt(r.refunds_l90), money_fmt(r.return_cost_l90),
             pct(r.return_cost_pct_of_profit) if pd.notna(r.return_cost_pct_of_profit) else "n/a (loss)",
             r.top_return_reason.replace("_", " ").title(), textwrap.shorten(r.top_negative_themes or "-", 50)] for r in cu.head(8).itertuples()]
    table(fig, th, [0.015, 0.04, 0.97, 0.29], "Products damaging profitability through returns and negative feedback",
          ["SKU", "Units 90d", "Return rate", "Refunds", "Return cost", "% of gross profit", "Top return reason", "Negative review themes (6 mo)"], rows,
          [0.08, 0.07, 0.08, 0.08, 0.09, 0.1, 0.17, 0.33], fontsize=8.2, scale=1.3,
          highlight=lambda i, c: "#b42318" if c == 2 and float(rows[i][2][:-1]) > 8 else None)
    save(fig, d["cid"], 9)


# ----------------------------------------------------------------------------
# 10 Scenario Planning
# ----------------------------------------------------------------------------
def p10_scenarios(d, th):
    fig = page(th, d, 10)
    sc, grid = d["sc"].set_index("scenario"), d["grid"]
    base = sc.iloc[0]
    best = sc.profit_change.idxmax()
    kpi_tiles(fig, th, [("Baseline revenue (30d)", money_fmt(base.revenue_30d), None, True), ("Baseline profit (30d)", money_fmt(base.net_profit_30d), None, True),
                        (f"Best: {best}", "+" + money_fmt(sc.profit_change.max()) + "/mo", None, True),
                        ("Sales effect of best", money_fmt(sc.loc[best].revenue_change) + "/mo", None, sc.loc[best].revenue_change >= 0)])
    s2 = sc.iloc[1:]
    ax = panel(fig, th, [0.17, 0.40, 0.30, 0.33], "x")
    ax.barh(s2.index[::-1], s2.profit_change[::-1], color=[BLUE if v >= 0 else RED for v in s2.profit_change[::-1]], height=0.6)
    ax.axvline(0, color=INK2, linewidth=0.8); ax.xaxis.set_major_formatter(mt.FuncFormatter(money_fmt))
    for y, (v, r) in enumerate(zip(s2.profit_change[::-1], s2.revenue_change[::-1])):
        ax.text(v + (s2.profit_change.abs().max() * 0.03 if v >= 0 else -s2.profit_change.abs().max() * 0.03), y,
                f"{money_fmt(v)}  (sales {money_fmt(r)})", va="center", ha="left" if v >= 0 else "right", fontsize=7.8, color=INK)
    lim = s2.profit_change.abs().max() * 1.9
    ax.set_xlim(-lim, lim)
    ax.set_title("What if? Change in next-30-day net profit")
    # heatmap grid
    pv = grid.pivot(index="price_change", columns="ppc_budget_change", values="profit_change").sort_index(ascending=False)
    ax = panel(fig, th, [0.56, 0.40, 0.40, 0.33], "x")
    ax.grid(False)
    lim = np.abs(pv.values).max()
    ax.imshow(pv.values, cmap=DIVERGING, norm=TwoSlopeNorm(0, -lim, lim), aspect="auto")
    for i in range(pv.shape[0]):
        for j in range(pv.shape[1]):
            v = pv.values[i, j]
            ax.text(j, i, money_fmt(v), ha="center", va="center", fontsize=7.6, color="#ffffff" if abs(v) > lim * 0.6 else INK)
    ax.set_xticks(range(pv.shape[1]), [f"{x * 100:+.0f}%" for x in pv.columns]); ax.set_yticks(range(pv.shape[0]), [f"{x * 100:+.0f}%" for x in pv.index])
    ax.set_xlabel("PPC budget change"); ax.set_ylabel("Price change")
    ax.set_title("Profit change: price x PPC budget (next 30 days)")
    # SKU table for the recommended combined scenario
    comb = "Price +5% and ACOS to 25%"
    b = d["sc_sku"][d["sc_sku"].scenario == "Baseline (forecast)"].set_index("sku")
    c = d["sc_sku"][d["sc_sku"].scenario == comb].set_index("sku")
    t = (c.net_profit_30d - b.net_profit_30d).sort_values(ascending=False)
    rows = [[s, money_fmt(b.loc[s].revenue_30d), money_fmt(c.loc[s].revenue_30d), money_fmt(b.loc[s].net_profit_30d), money_fmt(c.loc[s].net_profit_30d),
             ("+" if t[s] >= 0 else "") + money_fmt(t[s]), money_fmt(b.loc[s].ad_spend_30d), money_fmt(c.loc[s].ad_spend_30d)] for s in t.index[:8]]
    table(fig, th, [0.015, 0.04, 0.62, 0.28], f"By product: '{comb}' vs baseline (next 30 days)",
          ["SKU", "Sales now", "Sales after", "Profit now", "Profit after", "Change", "Ads now", "Ads after"], rows,
          [0.13, 0.12, 0.12, 0.12, 0.12, 0.12, 0.12, 0.12], fontsize=8.2, scale=1.28)
    ax = card(fig, th, [0.655, 0.04, 0.33, 0.29], "Model assumptions (editable)")
    txt = ["Baseline = 30-day demand forecast at current unit economics.",
           "Price: units change with elasticity -1.6 (-2.6 when a rival is 15%+ cheaper).",
           "PPC budget: extra spend earns 75% of current ROAS, plus 15% organic halo.",
           "Reduce ACOS: spend on campaigns above target is cut until ACOS = 25%; sales fall with the square root of the spend cut.",
           "Power BI: What-if parameters. Tableau: parameters + calculated fields."]
    yy = 0.82
    for t_ in txt:
        w_ = wrap("• " + t_, 62)
        ax.text(0.03, yy, w_, fontsize=8.3, color=INK, va="top", transform=ax.transAxes)
        yy -= 0.075 * (w_.count("\n") + 1) + 0.03
    save(fig, d["cid"], 10)


def main():
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("client_*.png"):
        old.unlink()
    con = sqlite3.connect(DB)
    for cid, th in THEMES.items():
        d = load(con, cid)
        for fn in (p01_executive, p02_analyst, p03_profit, p04_ppc, p05_seo, p06_competitors, p07_forecast, p08_lifecycle, p09_customer, p10_scenarios):
            fn(d, th)
        print(f"{cid}: 10 pages -> {OUT.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
