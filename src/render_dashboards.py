"""Render dashboard preview images from the warehouse.

These PNGs are pixel previews of the BI dashboards (layout, KPIs, charts) so the
repository shows the result without Tableau / Power BI installed:
    client_a -> Tableau-style workbook pages
    client_b -> Power BI-style report pages

    python src/render_dashboards.py
"""
from __future__ import annotations

import sqlite3
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "warehouse" / "amazon_seller.db"
OUT = ROOT / "dashboard-screenshots"

# Validated categorical + status palette (see docs/design.md)
BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"
STATUS = {"RED": "#dc3c3d", "YELLOW": "#fbb315", "GREEN": "#0aac23"}
INK, INK2, GRID, NEUTRAL = "#191919", "#666666", "#e7e7e7", "#c9c9c9"

THEMES = {
    "client_a": dict(tool="Tableau", page_bg="#ffffff", panel_bg="#ffffff", header_bg="#ffffff", header_ink=INK,
                     accent=BLUE, border="#d9d9d9", title_size=20),
    "client_b": dict(tool="Power BI", page_bg="#eef0f3", panel_bg="#ffffff", header_bg="#1f2a44", header_ink="#ffffff",
                     accent=BLUE, border="#eef0f3", title_size=20),
}

plt.rcParams.update({"font.family": "DejaVu Sans", "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.titleweight": "bold", "axes.titlesize": 11, "axes.titlecolor": INK,
                     "axes.titlelocation": "left", "axes.titlepad": 10, "font.size": 9, "text.parse_math": False})


def money_fmt(x, _=None):
    sign, x = ("-" if x < 0 else ""), abs(x)
    if x >= 1e6:
        return f"{sign}${x / 1e6:.1f}M"
    if x >= 1e4:
        return f"{sign}${x / 1e3:.0f}k"
    if x >= 1e3:
        return f"{sign}${x / 1e3:.1f}k"
    return f"{sign}${x:.0f}"


def style_ax(ax, theme, grid_axis="y"):
    ax.set_facecolor(theme["panel_bg"])
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_visible(False)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def page(theme, client_name, page_title, subtitle):
    fig = plt.figure(figsize=(16, 10), dpi=110, facecolor=theme["page_bg"])
    hdr = fig.add_axes([0, 0.93, 1, 0.07])
    hdr.set_facecolor(theme["header_bg"])
    hdr.set_xticks([]); hdr.set_yticks([])
    for s in hdr.spines.values():
        s.set_visible(False)
    hdr.text(0.015, 0.55, f"{client_name}  |  {page_title}", color=theme["header_ink"], fontsize=theme["title_size"],
             fontweight="bold", va="center")
    hdr.text(0.985, 0.55, subtitle, color=theme["header_ink"] if theme["tool"] == "Power BI" else INK2, fontsize=10,
             va="center", ha="right")
    if theme["tool"] == "Tableau":
        fig.add_artist(plt.Line2D([0.015, 0.985], [0.93, 0.93], color=theme["border"], linewidth=1))
    fig.text(0.015, 0.012, f"{theme['tool']} dashboard preview rendered from the project warehouse. Synthetic data for demonstration.",
             fontsize=8, color=INK2)
    return fig


def kpi_tiles(fig, theme, tiles, top=0.80, height=0.11):
    n = len(tiles)
    w = (0.97 - 0.01 * (n - 1)) / n
    for i, (label, value, delta, good) in enumerate(tiles):
        ax = fig.add_axes([0.015 + i * (w + 0.01), top, w, height])
        ax.set_facecolor(theme["panel_bg"])
        ax.set_xticks([]); ax.set_yticks([])
        for s in ax.spines.values():
            s.set_color(theme["border"])
        if theme["tool"] == "Power BI":
            ax.add_patch(plt.Rectangle((0, 0), 0.02, 1, transform=ax.transAxes, color=theme["accent"]))
        ax.text(0.07, 0.72, label, fontsize=10, color=INK2, transform=ax.transAxes)
        ax.text(0.07, 0.32, value, fontsize=22, fontweight="bold", color=INK, transform=ax.transAxes)
        if delta:
            col = "#006c10" if good else "#b42318"
            ax.text(0.93, 0.36, ("▲ " if delta.startswith("+") else "▼ ") + delta, fontsize=10, color=col,
                    transform=ax.transAxes, ha="right")


def panel(fig, theme, rect):
    ax = fig.add_axes(rect)
    style_ax(ax, theme)
    if theme["tool"] == "Power BI":
        bg = fig.add_axes([rect[0] - 0.012, rect[1] - 0.04, rect[2] + 0.02, rect[3] + 0.075], zorder=-1)
        bg.set_facecolor("#ffffff"); bg.set_xticks([]); bg.set_yticks([])
        for s in bg.spines.values():
            s.set_visible(False)
    return ax


# ----------------------------------------------------------------------------
def load(con, cid):
    g = lambda sql: pd.read_sql(sql, con, params=(cid,))
    return dict(
        name=g("SELECT client_name FROM dim_client WHERE client_id=?").client_name[0],
        as_of=g("SELECT as_of_date FROM v_as_of WHERE client_id=?").as_of_date[0],
        monthly=g("SELECT * FROM v_pnl_monthly WHERE client_id=? ORDER BY year_month"),
        weekly=g("SELECT * FROM v_pnl_weekly WHERE client_id=? ORDER BY week_start"),
        prod=g("SELECT * FROM v_product_profitability WHERE client_id=? AND period='L90' ORDER BY net_profit"),
        prod30=g("SELECT * FROM v_product_profitability WHERE client_id=? AND period='L30'"),
        daily=g("SELECT * FROM v_pnl_daily WHERE client_id=? ORDER BY date"),
        camp=g("SELECT * FROM v_campaign_performance WHERE client_id=? AND period='L30'"),
        st=g("SELECT * FROM v_search_term_analysis WHERE client_id=?"),
        tacos=g("SELECT year_month, SUM(ad_spend)/SUM(total_sales) tacos, SUM(ad_spend)/SUM(ad_sales) acos FROM v_tacos_monthly WHERE client_id=? GROUP BY year_month ORDER BY year_month"),
        inv=g("SELECT h.*, f.units_30d, f.recommended_reorder_units, f.projected_stockout_date, f.days_of_cover_forecast FROM v_inventory_health h JOIN forecast_summary f USING (client_id, sku) WHERE h.client_id=?"),
        fc=g("SELECT date, SUM(units_forecast) u, SUM((units_high - units_forecast) * (units_high - units_forecast)) var_hw, SUM(revenue_forecast) rev FROM forecast_daily WHERE client_id=? GROUP BY date ORDER BY date"),
        fcs=g("SELECT * FROM forecast_summary WHERE client_id=?"),
        alerts=g("SELECT * FROM ai_alerts WHERE client_id=? ORDER BY rank"),
        listing=g("SELECT * FROM v_listing_quality WHERE client_id=? ORDER BY listing_score"),
    )


def executive_page(d, theme, cid):
    fig = page(theme, d["name"], "Executive Overview", f"Last 30 days to {d['as_of']}")
    daily = d["daily"].copy()
    daily["date"] = pd.to_datetime(daily.date)
    cur = daily[daily.date > daily.date.max() - pd.Timedelta(days=30)]
    prev = daily[(daily.date <= daily.date.max() - pd.Timedelta(days=30)) & (daily.date > daily.date.max() - pd.Timedelta(days=60))]
    s, ps = cur.gross_sales.sum(), prev.gross_sales.sum()
    p, pp = cur.net_profit.sum(), prev.net_profit.sum()
    t, pt = cur.ad_spend.sum() / s, prev.ad_spend.sum() / ps
    n_red = (d["alerts"].severity == "RED").sum()
    kpi_tiles(fig, theme, [
        ("Total sales", money_fmt(s), f"{(s / ps - 1) * 100:+.1f}%", s >= ps),
        ("Net profit", money_fmt(p), f"{(p / pp - 1) * 100:+.1f}%", p >= pp),
        ("Net margin", f"{p / cur.net_sales.sum() * 100:.1f}%", f"{(p / cur.net_sales.sum() - pp / prev.net_sales.sum()) * 100:+.1f} pts", p / s >= pp / ps),
        ("Units sold", f"{int(cur.units.sum()):,}", f"{(cur.units.sum() / prev.units.sum() - 1) * 100:+.1f}%", True),
        ("TACOS", f"{t * 100:.1f}%", f"{(t - pt) * 100:+.1f} pts", t <= pt),
        ("Red alerts", f"{n_red}", None, False),
    ])
    # monthly sales and profit (two charts, one axis each)
    m = d["monthly"]
    labels = [pd.Timestamp(x + "-01").strftime("%b %y") for x in m.year_month]
    ax = panel(fig, theme, [0.04, 0.44, 0.44, 0.30])
    ax.bar(labels, m.gross_sales, color=BLUE, width=0.62)
    ax.yaxis.set_major_formatter(mt.FuncFormatter(money_fmt))
    ax.set_title("Monthly sales")
    ax.tick_params(axis="x", labelsize=8)
    ax = panel(fig, theme, [0.54, 0.44, 0.44, 0.30])
    ax.bar(labels, m.net_profit, color=[AQUA if v >= 0 else RED for v in m.net_profit], width=0.62)
    ax.yaxis.set_major_formatter(mt.FuncFormatter(money_fmt))
    ax.set_title("Monthly net profit (after fees, COGS and ads)")
    ax.tick_params(axis="x", labelsize=8)
    # product profitability, diverging
    pr = d["prod"]
    ax = panel(fig, theme, [0.11, 0.06, 0.36, 0.31])
    ax.grid(axis="x", color=GRID); ax.grid(axis="y", visible=False)
    cols = [RED if v < 0 else BLUE for v in pr.net_profit]
    ax.barh(pr.sku, pr.net_profit, color=cols, height=0.62)
    ax.axvline(0, color=INK2, linewidth=0.8)
    ax.xaxis.set_major_formatter(mt.FuncFormatter(money_fmt))
    ax.set_title("Net profit by product, last 90 days")
    for y, (v, mg) in enumerate(zip(pr.net_profit, pr.net_margin)):
        ax.text(max(v, 0) + pr.net_profit.abs().max() * 0.02, y, f"{mg * 100:.0f}% margin" if y == len(pr) - 1 else f"{mg * 100:.0f}%",
                va="center", ha="left", fontsize=8, color=INK2)
    # profit waterfall last 30 days
    c = cur.sum(numeric_only=True)
    steps = [("Sales", c.gross_sales), ("Promos &\nrefunds", -(c.gross_sales - c.net_sales)), ("Amazon\nfees", -c.amazon_fees),
             ("COGS", -c.cogs), ("Ads", -c.ad_spend)]
    ax = panel(fig, theme, [0.54, 0.06, 0.44, 0.31])
    run = 0
    for i, (lab, v) in enumerate(steps):
        bottom = run if v >= 0 else run + v
        ax.bar(i, abs(v), bottom=bottom, color=BLUE if i == 0 else NEUTRAL, width=0.6)
        ax.text(i, bottom + abs(v) + s * 0.015, money_fmt(v), ha="center", fontsize=8, color=INK)
        run += v
    ax.bar(len(steps), run, color=AQUA if run >= 0 else RED, width=0.6)
    ax.text(len(steps), run + s * 0.015, money_fmt(run), ha="center", fontsize=8, color=INK, fontweight="bold")
    ax.set_xticks(range(len(steps) + 1), [x[0] for x in steps] + ["Net\nprofit"], fontsize=8)
    ax.yaxis.set_major_formatter(mt.FuncFormatter(money_fmt))
    ax.set_title("Where the money went, last 30 days")
    fig.savefig(OUT / f"{cid}_01_executive_overview.png", facecolor=fig.get_facecolor())
    plt.close(fig)


def ppc_page(d, theme, cid):
    fig = page(theme, d["name"], "PPC & Advertising", f"Sponsored Products, last 30 days to {d['as_of']}")
    cp = d["camp"]
    be = d["st"].groupby("sku").breakeven_acos.first()
    sp, sales = cp.spend.sum(), cp.ad_sales.sum()
    clicks, imps, orders = cp.clicks.sum(), cp.impressions.sum(), cp.ad_orders.sum()
    total_sales = d["prod30"].gross_sales.sum()
    waste = d["st"][d["st"].is_wasted_spend == 1].spend.sum()
    kpi_tiles(fig, theme, [
        ("Ad spend", money_fmt(sp), None, True), ("Ad sales", money_fmt(sales), None, True),
        ("ACOS", f"{sp / sales * 100:.1f}%", None, True), ("ROAS", f"{sales / sp:.2f}", None, True),
        ("TACOS", f"{sp / total_sales * 100:.1f}%", None, True), ("CPC", f"${sp / clicks:.2f}", None, True),
        ("CTR", f"{clicks / imps * 100:.2f}%", None, True), ("CVR", f"{orders / clicks * 100:.1f}%", None, True),
    ])
    # ACOS by campaign vs break-even
    cp = cp.copy()
    cp["be"] = cp.sku.map(be)
    cp = cp.sort_values("spend", ascending=True).tail(14)
    ax = panel(fig, theme, [0.14, 0.40, 0.34, 0.34])
    ax.grid(axis="x", color=GRID); ax.grid(axis="y", visible=False)
    cols = [RED if a > b else BLUE for a, b in zip(cp.acos, cp.be)]
    ax.barh(cp.campaign_name, cp.acos * 100, color=cols, height=0.6)
    ax.scatter(cp.be * 100, range(len(cp)), marker="|", s=220, color=INK, linewidths=2, zorder=3, label="Break-even ACOS")
    ax.set_xlim(0, min(cp.acos.max() * 100 * 1.1, 160))
    ax.tick_params(axis="y", labelsize=7.5)
    ax.xaxis.set_major_formatter(mt.PercentFormatter(decimals=0))
    ax.set_title("ACOS by campaign (top 14 by spend) vs break-even")
    ax.legend(frameon=False, loc="lower right", fontsize=8)
    # monthly TACOS / ACOS (same unit, one axis)
    tm = d["tacos"]
    lab = [pd.Timestamp(x + "-01").strftime("%b") for x in tm.year_month]
    ax = panel(fig, theme, [0.55, 0.40, 0.43, 0.34])
    ax.plot(lab, tm.acos * 100, color=ORANGE, linewidth=2, marker="o", markersize=4)
    ax.plot(lab, tm.tacos * 100, color=BLUE, linewidth=2, marker="o", markersize=4)
    ax.text(len(lab) - 0.8, tm.acos.iloc[-1] * 100, " ACOS", color=INK, va="center", fontsize=9)
    ax.text(len(lab) - 0.8, tm.tacos.iloc[-1] * 100, " TACOS", color=INK, va="center", fontsize=9)
    ax.set_xlim(-0.5, len(lab) + 0.6)
    ax.yaxis.set_major_formatter(mt.PercentFormatter(decimals=0))
    ax.set_ylim(0, tm.acos.max() * 100 * 1.25)
    ax.set_title("ACOS and TACOS by month")
    # wasted spend by product
    w = d["st"][d["st"].is_wasted_spend == 1].groupby("sku").spend.sum().sort_values()
    ax = panel(fig, theme, [0.08, 0.06, 0.25, 0.25])
    ax.grid(axis="x", color=GRID); ax.grid(axis="y", visible=False)
    ax.barh(w.index, w.values, color=ORANGE, height=0.6)
    ax.xaxis.set_major_formatter(mt.FuncFormatter(money_fmt))
    ax.set_title(f"Wasted spend by product, 90 days ({money_fmt(waste)})")
    # negative keyword table
    neg = (d["st"][d["st"].recommendation == "Add as negative exact"]
           .groupby(["customer_search_term", "campaign_name"], as_index=False)[["clicks", "spend"]].sum()
           .sort_values("spend", ascending=False).head(9))
    ax = fig.add_axes([0.38, 0.05, 0.60, 0.28]); ax.axis("off")
    ax.set_title("Negative keyword candidates (clicks, no orders, 90 days)", loc="left")
    rows = [[t[:34], c.split(" | ")[1] + " " + c.split(" | ")[2], f"{int(k)}", f"${s:,.0f}"] for t, c, k, s in
            zip(neg.customer_search_term, neg.campaign_name, neg.clicks, neg.spend)]
    tb = ax.table(cellText=rows, colLabels=["Search term", "Campaign", "Clicks", "Spend"], loc="upper left",
                  colWidths=[0.42, 0.28, 0.12, 0.14], cellLoc="left")
    tb.auto_set_font_size(False); tb.set_fontsize(8.5); tb.scale(1, 1.45)
    for (r, c_), cell in tb.get_celld().items():
        cell.set_edgecolor(GRID)
        if r == 0:
            cell.set_text_props(fontweight="bold", color=INK2); cell.set_facecolor("#f5f6f8")
    fig.savefig(OUT / f"{cid}_02_ppc_advertising.png", facecolor=fig.get_facecolor())
    plt.close(fig)


def forecast_page(d, theme, cid):
    fig = page(theme, d["name"], "Forecast & Inventory", f"History to {d['as_of']}, forecast 90 days")
    fcs = d["fcs"]
    kpi_tiles(fig, theme, [
        ("Next 7 days sales", money_fmt(fcs.revenue_7d.sum()), None, True),
        ("Next 30 days sales", money_fmt(fcs.revenue_30d.sum()), None, True),
        ("Next 90 days sales", money_fmt(fcs.revenue_90d.sum()), None, True),
        ("Next 30 days profit", money_fmt(fcs.net_profit_30d.sum()), None, True),
        ("Next 30 days ad spend", money_fmt(fcs.ad_spend_30d.sum()), None, True),
        ("Back-test WAPE", f"{fcs.backtest_wape.mean() * 100:.0f}%", f"{(fcs.backtest_wape.mean() - fcs.naive_wape.mean()) * 100:+.1f} pts vs naive", True),
    ])
    daily = d["daily"].copy(); daily["date"] = pd.to_datetime(daily.date)
    hist = daily.set_index("date").units.rolling(7).mean().dropna()
    fc = d["fc"].copy(); fc["date"] = pd.to_datetime(fc.date)
    # account-level band: SKU errors are independent, so half-widths add in quadrature
    hw = np.sqrt(fc.var_hw) / np.sqrt(7)  # band for a 7-day average
    fc["u7"] = fc.u.rolling(7, min_periods=1).mean()
    fc["lo"], fc["hi"] = (fc.u7 - hw).clip(lower=0), fc.u7 + hw
    ax = panel(fig, theme, [0.05, 0.42, 0.93, 0.32])
    ax.plot(hist.index, hist.values, color=BLUE, linewidth=2)
    ax.fill_between(fc.date, fc.lo, fc.hi, color=BLUE, alpha=0.15, linewidth=0)
    ax.plot(fc.date, fc.u7, color=BLUE, linewidth=2, linestyle=(0, (4, 3)))
    ax.axvline(pd.Timestamp(d["as_of"]), color=INK2, linewidth=0.8)
    ax.text(pd.Timestamp(d["as_of"]), ax.get_ylim()[1] * 0.95, "  forecast →", color=INK2, fontsize=9)
    ax.text(hist.index[5], hist.max() * 0.98, "Actual units, 7-day average", color=INK, fontsize=9)
    ax.set_title("Units per day (7-day average): actual and 90-day forecast with 90% band")
    # days of cover
    inv = d["inv"].sort_values("days_of_cover")
    ax = panel(fig, theme, [0.08, 0.06, 0.36, 0.28])
    ax.grid(axis="x", color=GRID); ax.grid(axis="y", visible=False)
    cols = [STATUS["RED"] if s in ("OUT OF STOCK", "REORDER NOW") else STATUS["YELLOW"] if s == "OVERSTOCK" else BLUE for s in inv.stock_status]
    ax.barh(inv.sku, inv.days_of_cover.clip(upper=250), color=cols, height=0.62)
    ax.axvline(50, color=INK, linewidth=1)
    ax.text(51, len(inv) - 0.6, "lead time 50 days", fontsize=8, color=INK)
    for y, (v, s) in enumerate(zip(inv.days_of_cover, inv.stock_status)):
        if s != "HEALTHY":
            ax.text(min(v, 250) + 3, y, s.title(), va="center", fontsize=7.5, color=INK)
    ax.set_title("Days of stock cover by product")
    # forecast table
    t = fcs.merge(inv[["sku", "stock_status"]], on="sku").sort_values("revenue_30d", ascending=False)
    ax = fig.add_axes([0.50, 0.05, 0.48, 0.29]); ax.axis("off")
    ax.set_title("Product forecast and reorder plan", loc="left")
    rows = [[r.sku, f"{int(r.units_7d)}", f"{int(r.units_30d)}", f"{int(r.units_90d)}", money_fmt(r.net_profit_30d),
             f"{int(r.recommended_reorder_units):,}" if r.recommended_reorder_units else "-", r.stock_status.title()] for r in t.itertuples()]
    tb = ax.table(cellText=rows, colLabels=["SKU", "7d units", "30d units", "90d units", "30d profit", "Reorder", "Status"],
                  loc="upper left", cellLoc="left", colWidths=[0.15, 0.11, 0.12, 0.12, 0.14, 0.11, 0.2])
    tb.auto_set_font_size(False); tb.set_fontsize(8.5); tb.scale(1, 1.28)
    for (r, c_), cell in tb.get_celld().items():
        cell.set_edgecolor(GRID)
        if r == 0:
            cell.set_text_props(fontweight="bold", color=INK2); cell.set_facecolor("#f5f6f8")
        elif c_ == 6 and rows[r - 1][6] != "Healthy":
            cell.set_text_props(fontweight="bold")
    fig.savefig(OUT / f"{cid}_03_forecast_inventory.png", facecolor=fig.get_facecolor())
    plt.close(fig)


def analyst_page(d, theme, cid):
    fig = page(theme, d["name"], "AI Business Analyst", "Prioritised actions: problem, cause, action")
    a = d["alerts"]
    counts = a.severity.value_counts()
    kpi_tiles(fig, theme, [
        ("Red: act now", str(counts.get("RED", 0)), None, False),
        ("Yellow: watch", str(counts.get("YELLOW", 0)), None, False),
        ("Green: opportunities", str(counts.get("GREEN", 0)), None, True),
        ("Monthly profit at stake (Red)", money_fmt(a[a.severity == "RED"].est_monthly_impact_usd.abs().sum()), None, False),
    ], top=0.81, height=0.10)
    # status counts by category
    pv = a.pivot_table(index="category", columns="severity", values="rank", aggfunc="count").reindex(columns=["RED", "YELLOW", "GREEN"]).fillna(0)
    pv = pv.loc[pv.sum(axis=1).sort_values().index]
    ax = panel(fig, theme, [0.09, 0.47, 0.22, 0.28])
    ax.grid(axis="x", color=GRID); ax.grid(axis="y", visible=False)
    left = np.zeros(len(pv))
    for sev in ["RED", "YELLOW", "GREEN"]:
        ax.barh(pv.index, pv[sev], left=left, color=STATUS[sev], height=0.6, edgecolor=theme["panel_bg"], linewidth=2, label=sev.title())
        left += pv[sev].values
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    ax.set_title("Alerts by area")
    # top actions table
    ax = fig.add_axes([0.35, 0.05, 0.63, 0.72]); ax.axis("off")
    ax.set_title("Top 10 actions this week", loc="left")
    top = a.head(10)
    y = 0.98
    for r in top.itertuples():
        ax.add_patch(plt.Rectangle((0, y - 0.085), 0.008, 0.08, color=STATUS[r.severity], transform=ax.transAxes))
        ax.text(0.02, y - 0.012, f"{r.rank}. {r.severity.title()} · {r.category} · {r.sku}", fontsize=9.5, fontweight="bold", color=INK, transform=ax.transAxes, va="top")
        ax.text(0.98, y - 0.012, f"{money_fmt(abs(r.est_monthly_impact_usd))}/mo", fontsize=9, color=INK2, transform=ax.transAxes, va="top", ha="right")
        body = textwrap.shorten(r.problem, 150) + "\nAction: " + textwrap.shorten(r.action, 140)
        ax.text(0.02, y - 0.038, body, fontsize=8, color=INK2, transform=ax.transAxes, va="top", linespacing=1.35)
        y -= 0.098
    # listing quality
    lq = d["listing"]
    ax = panel(fig, theme, [0.09, 0.06, 0.22, 0.32])
    ax.grid(axis="x", color=GRID); ax.grid(axis="y", visible=False)
    cols = [STATUS["RED"] if v < 60 else STATUS["YELLOW"] if v < 75 else BLUE for v in lq.listing_score]
    ax.barh(lq.sku, lq.listing_score, color=cols, height=0.62)
    ax.set_xlim(0, 100)
    ax.set_title("Listing quality score (0-100)")
    fig.savefig(OUT / f"{cid}_04_ai_analyst.png", facecolor=fig.get_facecolor())
    plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True)
    con = sqlite3.connect(DB)
    for cid, theme in THEMES.items():
        d = load(con, cid)
        executive_page(d, theme, cid)
        ppc_page(d, theme, cid)
        forecast_page(d, theme, cid)
        analyst_page(d, theme, cid)
        print(f"{cid}: 4 pages -> {OUT.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
