"""AI Business Operating System layer.

Turns the KPI marts and the rule-based alerts into the things a seller asks for:

    Layer 1  Descriptive   what happened         -> KPI changes with from / to values
    Layer 2  Diagnostic    why it happened       -> root-cause engine (sales and profit drivers per SKU,
                                                    ACOS / TACOS / CVR decomposition for the account)
    Layer 3  Prescriptive  what to do            -> ranked action plan (impact, difficulty, owner,
                                                    confidence, due date)
    Layer 4  Predictive    what will happen      -> stock-out dates, revenue at risk, scenario planning

Also: AI executive summary, product lifecycle stage, listing suggestions,
competitor actions, purchase-order plan, customer and returns analytics.

Everything is deterministic and traceable to a SQL view. If `--llm` is passed and
Claude credentials are available, Claude rewrites the executive summary in plain
English from the same JSON (it is told not to invent numbers).

    python src/intelligence.py [--llm]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "warehouse" / "amazon_seller.db"
OUT = ROOT / "outputs"
MARTS = ROOT / "data" / "marts"

# --- tunable assumptions (shown on the Scenario page and in the README) ---
ASSUME = dict(
    ppc_marginal_roas_factor=0.75,   # extra budget buys sales at 75% of current ROAS (diminishing returns)
    organic_halo=0.15,               # each $1 of extra ad sales brings $0.15 organic sales
    price_elasticity=-1.6,           # default own-price elasticity of units
    price_elasticity_exposed=-2.6,   # when a competitor is >15% cheaper
    bid_cut_sales_elasticity=0.5,    # cutting spend to r x current keeps r^0.5 of ad sales (lower bids also lower CPC)
    target_acos=0.25,
    capital_cost_yr=0.10,            # cost of cash tied up in stock
)
OWNER = {"Advertising": "PPC", "Inventory": "Inventory", "Listing & SEO": "Listing", "Profitability": "Business",
         "Competition": "Business", "Returns": "Operations", "Sales trend": "Business"}
CONFIDENCE = {"Advertising": .90, "Inventory": .85, "Profitability": .90, "Returns": .80, "Listing & SEO": .60,
              "Competition": .65, "Sales trend": .60}
DIFF_DAYS = {"Easy": 3, "Medium": 10, "Hard": 21}


def q(con, sql, **params):
    return pd.read_sql(sql, con, params=params)


def money(x: float) -> str:
    sign, x = ("-" if x < 0 else ""), abs(x)
    return sign + (f"${x:,.0f}" if x >= 100 else f"${x:,.2f}")


def pct(x: float, signed=False) -> str:
    return (f"{x * 100:+.1f}%" if signed else f"{x * 100:.1f}%")


# ============================================================================
# Layer 1 + 2 at account level: what changed and why (last 30 vs prior 30 days)
# ============================================================================
def account_periods(con, cid):
    d = q(con, """SELECT CASE WHEN m.date > date(a.as_of_date,'-30 days') THEN 'cur' ELSE 'prev' END p,
                         SUM(gross_sales) sales, SUM(net_sales) net_sales, SUM(net_profit) profit, SUM(units) units, SUM(orders) orders,
                         SUM(sessions) sessions, SUM(ad_spend) ads, SUM(ad_sales) ad_sales, SUM(ad_clicks) clicks, SUM(ad_orders) ad_orders,
                         SUM(ad_impressions) imps, SUM(amazon_fees) fees, SUM(refunds) refunds, SUM(returned_units) returns, SUM(cogs) cogs,
                         SUM(promotions) promotions
                  FROM mart_daily_sku_pnl m JOIN v_as_of a USING (client_id)
                  WHERE client_id=:c AND m.date > date(a.as_of_date,'-60 days') GROUP BY 1""", c=cid).set_index("p")
    return d.loc["cur"], d.loc["prev"]


def search_term_split(con, cid):
    """Wasted spend (clicks, no orders) in the last 4 weeks, by match type and search term."""
    st = q(con, """SELECT s.*, c.campaign_name FROM fact_search_term_weekly s
                   JOIN dim_campaign c ON c.client_id=s.client_id AND c.campaign_id=s.campaign_id
                   WHERE s.client_id=:c AND s.week_start > (SELECT date(MAX(week_start),'-28 days') FROM fact_search_term_weekly WHERE client_id=:c)""", c=cid)
    g = st.groupby(["customer_search_term", "campaign_name", "match_type"], as_index=False)[["clicks", "spend", "ad_orders"]].sum()
    waste = g[(g.ad_orders == 0) & (g.clicks >= 5)]
    return st, waste


def kpi_explained(con, cid) -> pd.DataFrame:
    cur, prev = account_periods(con, cid)
    st, waste = search_term_split(con, cid)
    rows = []

    def ratio(a, b):
        return a / b if b else np.nan

    m = {}
    for k, (num, den) in {"ACOS": ("ads", "ad_sales"), "TACOS": ("ads", "sales"), "Ad CVR": ("ad_orders", "clicks"),
                          "CPC": ("ads", "clicks"), "Unit session %": ("units", "sessions"), "Net margin": ("profit", "net_sales"),
                          "Return rate": ("returns", "units")}.items():
        m[k] = (ratio(prev[num], prev[den]), ratio(cur[num], cur[den]))
    aov = (ratio(prev.ad_sales, prev.ad_orders), ratio(cur.ad_sales, cur.ad_orders))
    # ACOS = CPC / (CVR x AOV)  -> log-change split
    dl = {"higher cost per click": np.log(m["CPC"][1] / m["CPC"][0]), "lower ad conversion rate": -np.log(m["Ad CVR"][1] / m["Ad CVR"][0]),
          "lower order value": -np.log(aov[1] / aov[0])}
    tot = np.log(m["ACOS"][1] / m["ACOS"][0])
    share = {k: v / tot for k, v in dl.items()} if abs(tot) > 1e-6 else {k: 0 for k in dl}
    wb = waste.assign(mt=np.where(waste.match_type == "EXACT", "Exact", np.where(waste.match_type == "BROAD", "Broad", "Auto")))
    by_mt = wb.groupby("mt").spend.sum()
    top = wb.sort_values("spend", ascending=False).head(1)
    reasons = []
    main = max(dl, key=lambda k: dl[k] if tot > 0 else -dl[k])
    reasons.append(f"CPC {money(m['CPC'][0])} to {money(m['CPC'][1])} ({pct(m['CPC'][1] / m['CPC'][0] - 1, True)})")
    reasons.append(f"ad conversion rate {pct(m['Ad CVR'][0])} to {pct(m['Ad CVR'][1])}")
    if by_mt.sum() > 0:
        loose = by_mt.drop("Exact", errors="ignore").sum() / by_mt.sum()
        reasons.append(f"broad and auto campaigns account for {pct(loose)} of {money(by_mt.sum())} wasted spend")
    if len(top):
        t = top.iloc[0]
        reasons.append(f"search term '{t.customer_search_term}' spent {money(t.spend)} with 0 orders ({t.campaign_name})")
    saving = waste.spend.sum() * 30 / 28
    rows.append(dict(kpi="ACOS", previous=m["ACOS"][0], current=m["ACOS"][1], fmt="pct",
                     headline=f"ACOS {'increased' if tot > 0 else 'decreased'} from {pct(m['ACOS'][0])} to {pct(m['ACOS'][1])}.",
                     main_driver=main, reasons="; ".join(reasons),
                     actions="Add the zero-order search terms as negative exact; cut bids 20% on targets above break-even ACOS; move budget to exact match.",
                     expected_monthly_saving=round(saving, 2)))
    # TACOS
    rows.append(dict(kpi="TACOS", previous=m["TACOS"][0], current=m["TACOS"][1], fmt="pct",
                     headline=f"TACOS moved from {pct(m['TACOS'][0])} to {pct(m['TACOS'][1])}.",
                     main_driver="ad spend" if cur.ads / prev.ads > cur.sales / prev.sales else "sales growth",
                     reasons=f"ad spend {pct(cur.ads / prev.ads - 1, True)} vs total sales {pct(cur.sales / prev.sales - 1, True)}; "
                             f"organic share of sales {pct(1 - cur.ad_sales / cur.sales)} (was {pct(1 - prev.ad_sales / prev.sales)})",
                     actions="Grow organic rank on exact keywords that convert; cap broad/auto budgets.", expected_monthly_saving=0.0))
    rows.append(dict(kpi="Unit session %", previous=m["Unit session %"][0], current=m["Unit session %"][1], fmt="pct",
                     headline=f"Page conversion moved from {pct(m['Unit session %'][0])} to {pct(m['Unit session %'][1])}.",
                     main_driver="deal events" if cur.sales > prev.sales else "listing / price",
                     reasons=f"sessions {pct(cur.sessions / prev.sessions - 1, True)}, units {pct(cur.units / prev.units - 1, True)}",
                     actions="Check price vs competitors and listing content on products whose conversion fell most.", expected_monthly_saving=0.0))
    rows.append(dict(kpi="Net margin", previous=m["Net margin"][0], current=m["Net margin"][1], fmt="pct",
                     headline=f"Net margin moved from {pct(m['Net margin'][0])} to {pct(m['Net margin'][1])}.",
                     main_driver="", reasons=f"ad spend {pct(cur.ads / prev.ads - 1, True)}, Amazon fees {pct(cur.fees / prev.fees - 1, True)}, "
                                             f"promotions {pct(cur.promotions / max(prev.promotions, 1) - 1, True)}, net sales {pct(cur.net_sales / prev.net_sales - 1, True)}",
                     actions="See the profit bridge on the Profitability page.", expected_monthly_saving=0.0))
    rows.append(dict(kpi="Return rate", previous=m["Return rate"][0], current=m["Return rate"][1], fmt="pct",
                     headline=f"Return rate moved from {pct(m['Return rate'][0])} to {pct(m['Return rate'][1])}.",
                     main_driver="", reasons=f"refunds {money(prev.refunds)} to {money(cur.refunds)}",
                     actions="See Customer & Returns page for the products and reasons.", expected_monthly_saving=0.0))
    df = pd.DataFrame(rows)
    df.insert(0, "client_id", cid)
    return df


# ============================================================================
# Layer 2 per SKU: root-cause engine
# ============================================================================
def sku_root_cause(con, cid) -> pd.DataFrame:
    dr = q(con, "SELECT d.*, p.product_name FROM v_sales_change_drivers d JOIN dim_product p USING (client_id, sku) WHERE d.client_id=:c", c=cid)
    bb = q(con, """SELECT t.sku, AVG(CASE WHEN t.date > date(a.as_of_date,'-56 days') THEN buy_box_percentage END) bb_cur,
                          AVG(CASE WHEN t.date <= date(a.as_of_date,'-56 days') THEN buy_box_percentage END) bb_prev
                   FROM fact_traffic_daily t JOIN v_as_of a USING (client_id)
                   WHERE t.client_id=:c AND t.date > date(a.as_of_date,'-112 days') AND t.sessions > 0 GROUP BY t.sku""", c=cid).set_index("sku")
    ads = q(con, """SELECT m.sku,
                       SUM(CASE WHEN m.date > date(a.as_of_date,'-56 days') THEN ad_spend END) sp_cur, SUM(CASE WHEN m.date <= date(a.as_of_date,'-56 days') THEN ad_spend END) sp_prev,
                       SUM(CASE WHEN m.date > date(a.as_of_date,'-56 days') THEN ad_clicks END) ck_cur, SUM(CASE WHEN m.date <= date(a.as_of_date,'-56 days') THEN ad_clicks END) ck_prev,
                       SUM(CASE WHEN m.date > date(a.as_of_date,'-56 days') THEN units END) u_cur, SUM(CASE WHEN m.date <= date(a.as_of_date,'-56 days') THEN units END) u_prev,
                       SUM(CASE WHEN m.date > date(a.as_of_date,'-56 days') THEN amazon_fees END) fee_cur, SUM(CASE WHEN m.date <= date(a.as_of_date,'-56 days') THEN amazon_fees END) fee_prev,
                       SUM(CASE WHEN m.date > date(a.as_of_date,'-56 days') THEN refunds END) rf_cur, SUM(CASE WHEN m.date <= date(a.as_of_date,'-56 days') THEN refunds END) rf_prev,
                       SUM(CASE WHEN m.date > date(a.as_of_date,'-56 days') THEN promotions END) pr_cur, SUM(CASE WHEN m.date <= date(a.as_of_date,'-56 days') THEN promotions END) pr_prev,
                       SUM(CASE WHEN m.date > date(a.as_of_date,'-56 days') THEN cogs END) cg_cur, SUM(CASE WHEN m.date <= date(a.as_of_date,'-56 days') THEN cogs END) cg_prev,
                       SUM(CASE WHEN m.date > date(a.as_of_date,'-56 days') THEN gross_sales END) gs_cur, SUM(CASE WHEN m.date <= date(a.as_of_date,'-56 days') THEN gross_sales END) gs_prev,
                       SUM(CASE WHEN m.date > date(a.as_of_date,'-56 days') THEN net_profit END) np_cur, SUM(CASE WHEN m.date <= date(a.as_of_date,'-56 days') THEN net_profit END) np_prev
                FROM mart_daily_sku_pnl m JOIN v_as_of a USING (client_id)
                WHERE m.client_id=:c AND m.date > date(a.as_of_date,'-112 days') GROUP BY m.sku""", c=cid).set_index("sku")
    acct_sp = ads.sp_cur.sum() / ads.sp_prev.sum() - 1
    rk = q(con, "SELECT sku, AVG(rank_change) rc, MAX(rank_change) rc_max FROM v_keyword_rank_trend WHERE client_id=:c AND rank_now IS NOT NULL GROUP BY sku", c=cid).set_index("sku")
    comp = q(con, """SELECT sku, MIN(competitor_price) cmin, MIN(price_12w_ago) cmin_old, MAX(our_price) ours,
                            (SELECT competitor_brand FROM v_competitor_benchmark b2 WHERE b2.client_id=b.client_id AND b2.sku=b.sku ORDER BY competitor_price LIMIT 1) brand
                     FROM v_competitor_benchmark b WHERE client_id=:c GROUP BY sku""", c=cid).set_index("sku")
    rev = q(con, """SELECT sku, SUM(CASE WHEN week_start > date((SELECT MAX(week_start) FROM fact_review_weekly WHERE client_id=:c),'-84 days') THEN new_negative_reviews END) neg_cur,
                           SUM(CASE WHEN week_start > date((SELECT MAX(week_start) FROM fact_review_weekly WHERE client_id=:c),'-84 days') THEN new_reviews END) n_cur
                    FROM fact_review_weekly WHERE client_id=:c GROUP BY sku""", c=cid).set_index("sku")
    rows = []
    for _, r in dr.iterrows():
        s, a = r.sku, ads.loc[r.sku]
        causes = []  # (cause, evidence, weight)
        rel = r.revenue_vs_account_pct
        # ---- sales drivers ----
        if r.oos_days_l56 and r.oos_days_l56 > 0:
            causes.append(("Inventory shortage", f"out of stock {int(r.oos_days_l56)} of the last 56 days", 1.0 + r.oos_days_l56 / 56))
        if s in rk.index and rk.loc[s].rc >= 4:
            causes.append(("Lower organic ranking", f"tracked keywords lost {rk.loc[s].rc:.0f} positions on average (worst {rk.loc[s].rc_max:.0f}) in 12 weeks", 0.6 + rk.loc[s].rc / 30))
        if s in bb.index and pd.notna(bb.loc[s].bb_prev) and bb.loc[s].bb_cur < bb.loc[s].bb_prev - 3:
            causes.append(("Buy Box loss", f"Buy Box share {bb.loc[s].bb_prev:.0f}% to {bb.loc[s].bb_cur:.0f}%", 0.7))
        sp_rel = (a.sp_cur / a.sp_prev) / (1 + acct_sp) - 1 if a.sp_prev else 0
        if sp_rel < -0.2 and not (r.oos_days_l56 and r.oos_days_l56 > 20):
            causes.append(("PPC reduction", f"ad spend {pct(a.sp_cur / a.sp_prev - 1, True)} vs account {pct(acct_sp, True)}", 0.5))
        if s in comp.index:
            c = comp.loc[s]
            if c.cmin_old and c.cmin / c.cmin_old - 1 < -0.10:
                causes.append(("Competitor price decrease", f"{c.brand} cut price {pct(c.cmin / c.cmin_old - 1)} to {money(c.cmin)} (ours {money(c.ours)})", 0.9))
        if r.conversion_vs_account_pct < -0.10:
            causes.append(("Lower conversion", f"unit session % {pct(r.conversion_change_pct, True)} ({pct(r.conversion_vs_account_pct, True)} vs account)", 0.55))
        if r.sessions_vs_account_pct < -0.10 and not any(c[0] in ("Lower organic ranking", "Inventory shortage") for c in causes):
            causes.append(("Less traffic", f"sessions {pct(r.sessions_change_pct, True)} ({pct(r.sessions_vs_account_pct, True)} vs account)", 0.5))
        if s in rev.index and rev.loc[s].n_cur and rev.loc[s].neg_cur / rev.loc[s].n_cur > 0.2:
            causes.append(("Negative reviews", f"{int(rev.loc[s].neg_cur)} of {int(rev.loc[s].n_cur)} new reviews are 1-2 stars (12 weeks)", 0.6))
        # ---- profit drivers (per unit, cur vs prev) ----
        pc = []
        if a.u_cur and a.u_prev:
            cpu = lambda x, y: (x / a.u_cur) - (y / a.u_prev)
            if a.ck_cur and a.ck_prev and (a.sp_cur / a.ck_cur) / (a.sp_prev / a.ck_prev) - 1 > 0.08:
                pc.append(("Increased CPC", f"CPC {money(a.sp_prev / a.ck_prev)} to {money(a.sp_cur / a.ck_cur)}", cpu(a.sp_cur, a.sp_prev) * a.u_cur))
            if cpu(a.fee_cur, a.fee_prev) > 0.25:
                pc.append(("Increased Amazon fees", f"fees per unit {money(a.fee_prev / a.u_prev)} to {money(a.fee_cur / a.u_cur)} (Q4 storage rates)", cpu(a.fee_cur, a.fee_prev) * a.u_cur))
            if cpu(a.rf_cur, a.rf_prev) > 0.15:
                pc.append(("More returns / refunds", f"refunds per unit {money(a.rf_prev / a.u_prev)} to {money(a.rf_cur / a.u_cur)}", cpu(a.rf_cur, a.rf_prev) * a.u_cur))
            if cpu(a.pr_cur, a.pr_prev) > 0.25:
                pc.append(("Deeper discounts", f"promotions per unit {money(a.pr_prev / a.u_prev)} to {money(a.pr_cur / a.u_cur)}", cpu(a.pr_cur, a.pr_prev) * a.u_cur))
        causes.sort(key=lambda c: -c[2])
        pc.sort(key=lambda c: -c[2])
        sales_line = (f"Sales {pct(r.revenue_change_pct, True)} in 8 weeks ({pct(rel, True)} vs the account trend)")
        prof_chg = (a.np_cur or 0) - (a.np_prev or 0)
        rows.append(dict(client_id=cid, sku=s, product_name=r.product_name, revenue_change_pct=r.revenue_change_pct,
                         revenue_vs_account_pct=rel, profit_l56=a.np_cur, profit_prior_56=a.np_prev, profit_change=prof_chg,
                         what_happened=sales_line + f"; net profit {money(a.np_prev)} to {money(a.np_cur)}.",
                         sales_root_causes=" | ".join(f"{c[0]}: {c[1]}" for c in causes[:3]) or "No single driver: moving with the account.",
                         primary_sales_cause=causes[0][0] if causes else "Market / seasonality",
                         profit_root_causes=" | ".join(f"{c[0]}: {c[1]} ({money(-c[2])} profit)" for c in pc[:3]) or "Unit economics stable.",
                         primary_profit_cause=pc[0][0] if pc else ("Volume" if abs(prof_chg) > 0 else "")))
    return pd.DataFrame(rows)


# ============================================================================
# Lifecycle
# ============================================================================
STAGE_PLAYBOOK = {
    "Launch": "Buy reviews velocity (Vine), exact-match ranking campaigns, accept TACOS up to 25% for 90 days.",
    "Growth": "Protect stock, scale exact-match budgets below break-even ACOS, defend the Buy Box.",
    "Mature": "Optimise for profit: trim TACOS, test +3-5% price, cut wasted spend.",
    "Declining": "Find the cause (price, rank, reviews). Fix it or harvest: cut ads, run down stock, avoid new POs.",
}


def lifecycle(con, cid) -> pd.DataFrame:
    w = q(con, """SELECT m.sku, d.week_start, SUM(gross_sales) sales FROM mart_daily_sku_pnl m JOIN dim_date d ON d.date_key=m.date
                  WHERE m.client_id=:c GROUP BY 1,2 ORDER BY 2""", c=cid)
    p = q(con, "SELECT sku, product_name, launch_date FROM stg_products WHERE client_id=:c", c=cid).set_index("sku")
    as_of = pd.Timestamp(q(con, "SELECT as_of_date FROM v_as_of WHERE client_id=:c", c=cid).as_of_date[0])
    w["week_start"] = pd.to_datetime(w.week_start)
    w = w[w.week_start <= as_of - pd.Timedelta(days=6)]
    pv = w.pivot(index="week_start", columns="sku", values="sales").fillna(0)
    acct = pv.sum(axis=1)
    share = pv.div(acct, axis=0)           # share of account sales removes seasonality
    rows = []
    for s in pv.columns:
        sh = share[s]
        last12, prev12, first12 = sh.iloc[-12:].mean(), sh.iloc[-24:-12].mean(), sh.iloc[:12].mean()
        trend12 = last12 / prev12 - 1 if prev12 else 0
        trend_yr = last12 / first12 - 1 if first12 else 0
        age_m = (as_of - pd.Timestamp(p.loc[s].launch_date)).days / 30.4
        if age_m < 12:
            stage, why = "Launch", f"launched {age_m:.0f} months ago"
        elif trend12 > 0.20 or (trend_yr > 0.30 and trend12 > 0):
            stage, why = "Growth", f"share of account sales {pct(trend12, True)} vs prior 12 weeks, {pct(trend_yr, True)} vs a year ago"
        elif trend12 < -0.15:
            stage, why = "Declining", f"share of account sales {pct(trend12, True)} vs prior 12 weeks"
        else:
            stage, why = "Mature", f"share of account sales stable ({pct(trend12, True)} vs prior 12 weeks)"
        rows.append(dict(client_id=cid, sku=s, product_name=p.loc[s].product_name, launch_date=p.loc[s].launch_date,
                         age_months=round(age_m, 1), sales_share_l12w=round(last12, 4), share_trend_12w=round(trend12, 4),
                         share_trend_1y=round(trend_yr, 4), stage=stage, rationale=why, playbook=STAGE_PLAYBOOK[stage]))
    weekly = share.reset_index().melt(id_vars="week_start", var_name="sku", value_name="share_of_sales")
    weekly.insert(0, "client_id", cid)
    return pd.DataFrame(rows), weekly


# ============================================================================
# Inventory: PO plan, stock-out and overstock cost risk, replenishment curve
# ============================================================================
def po_plan(con, cid):
    f = q(con, """SELECT f.*, h.fulfillable_units, h.inbound_units, h.stock_status, h.avg_daily_units_l30, h.days_of_cover, p.unit_landed_cost,
                         p.cubic_feet, p.lead_time_days, h.age_181_plus
                  FROM forecast_summary f JOIN v_inventory_health h USING (client_id, sku) JOIN dim_product p USING (client_id, sku)
                  WHERE f.client_id=:c""", c=cid)
    as_of = pd.Timestamp(f.as_of_date[0])
    rows = []
    for r in f.itertuples():
        daily_profit = r.net_profit_30d / 30
        daily_rev = r.revenue_30d / 30
        arrival = as_of + pd.Timedelta(days=int(r.lead_time_days))
        so = pd.Timestamp(r.projected_stockout_date) if isinstance(r.projected_stockout_date, str) and r.projected_stockout_date else None
        gap = max((arrival - so).days, 0) if so is not None and so < arrival else 0
        if r.fulfillable_units == 0:
            so, gap = as_of, int(r.lead_time_days)
        stock_rev_risk, stock_profit_risk = gap * daily_rev, gap * daily_profit
        cover = (r.fulfillable_units + r.inbound_units) / max(r.units_90d / 90, 0.01)
        excess = max(r.fulfillable_units + r.inbound_units - (r.units_90d / 90) * 120, 0)
        storage_12m = excess * r.cubic_feet * (0.78 * 9 + 2.40 * 3) * 0.5     # average excess over the year
        aged = (r.age_181_plus + max(excess - r.age_181_plus, 0) * 0.5) * r.cubic_feet * 1.5 * 6
        over_risk = storage_12m + aged + excess * r.unit_landed_cost * ASSUME["capital_cost_yr"]
        rows.append(dict(client_id=cid, sku=r.sku, stock_status=r.stock_status, on_hand=r.fulfillable_units, inbound=r.inbound_units,
                         demand_30d=round(r.units_30d), demand_90d=round(r.units_90d), days_of_cover=round(cover, 1),
                         po_units=int(r.recommended_reorder_units), po_cost=round(r.recommended_reorder_units * r.unit_landed_cost, 2),
                         order_by=r.reorder_deadline, arrival_if_ordered_today=arrival.date().isoformat(),
                         projected_stockout_date=so.date().isoformat() if so is not None else None,
                         stockout_days_before_arrival=gap, stockout_revenue_risk=round(stock_rev_risk, 2),
                         stockout_profit_risk=round(stock_profit_risk, 2), excess_units=round(excess),
                         overstock_cost_risk_12m=round(over_risk, 2)))
    plan = pd.DataFrame(rows)
    # projected on-hand for the next 90 days (replenishment forecast)
    fd = q(con, "SELECT sku, date, units_forecast FROM forecast_daily WHERE client_id=:c", c=cid)
    inb = q(con, "SELECT sku, expected_arrival, SUM(quantity) qty FROM stg_fba_inbound_shipments WHERE client_id=:c AND expected_arrival > (SELECT as_of_date FROM v_as_of WHERE client_id=:c) GROUP BY 1,2", c=cid)
    curves = []
    for s, g in fd.groupby("sku"):
        g = g.sort_values("date").copy()
        arr = inb[inb.sku == s].set_index("expected_arrival").qty
        oh = plan.set_index("sku").loc[s].on_hand
        po = plan.set_index("sku").loc[s]
        po_arr = po.arrival_if_ordered_today
        vals, vals_po = [], []
        a, b = oh, oh
        for d_, u in zip(g.date, g.units_forecast):
            a = max(a + arr.get(d_, 0) - u, 0)
            b = max(b + arr.get(d_, 0) + (po.po_units if d_ == po_arr else 0) - u, 0)
            vals.append(a); vals_po.append(b)
        curves.append(pd.DataFrame(dict(client_id=cid, sku=s, date=g.date, projected_on_hand=np.round(vals), projected_on_hand_with_po=np.round(vals_po))))
    return plan, pd.concat(curves)


# ============================================================================
# Scenario planning (next 30 days, vs forecast baseline)
# ============================================================================
def scenario_inputs(con, cid):
    f = q(con, "SELECT sku, revenue_30d, net_profit_30d, ad_spend_30d, units_30d FROM forecast_summary WHERE client_id=:c", c=cid).set_index("sku")
    pp = q(con, "SELECT sku, net_sales, gross_sales, contribution, ad_spend, units FROM v_product_profitability WHERE client_id=:c AND period='L90'", c=cid).set_index("sku")
    cp = q(con, "SELECT sku, SUM(ad_sales) ad_sales, SUM(spend) spend FROM v_campaign_performance WHERE client_id=:c AND period='L30' GROUP BY sku", c=cid).set_index("sku")
    gap = q(con, "SELECT sku, premium_vs_cheapest FROM v_competitor_price_gap WHERE client_id=:c", c=cid).set_index("sku")
    be = q(con, "SELECT sku, referral_fee_pct, promo_pct, refund_pct FROM v_break_even WHERE client_id=:c", c=cid).set_index("sku")
    d = f.join(pp[["net_sales", "gross_sales", "contribution"]]).join(cp).join(gap).join(be)
    d["cm_rate"] = d.contribution / d.gross_sales           # contribution (before ads) per $ of gross sales
    d["roas"] = d.ad_sales / d.spend
    d["elasticity"] = np.where(d.premium_vs_cheapest > 0.15, ASSUME["price_elasticity_exposed"], ASSUME["price_elasticity"])
    return d


def run_scenario(d: pd.DataFrame, price_chg=0.0, ppc_chg=0.0, target_acos=None, cid=None, camp=None) -> pd.DataFrame:
    out = d[["revenue_30d", "net_profit_30d", "ad_spend_30d"]].copy()
    rev, prof, ads = d.revenue_30d.copy(), d.net_profit_30d.copy(), d.ad_spend_30d.copy()
    # price change: units move with elasticity; contribution per unit rises by the net-of-fees price change
    if price_chg:
        u_mult = (1 + price_chg) ** d.elasticity
        base_contrib = d.revenue_30d * d.cm_rate
        unit_net = (1 - d.referral_fee_pct - d.promo_pct - d.refund_pct)
        new_contrib = u_mult * (base_contrib + d.revenue_30d * price_chg * unit_net)
        rev = d.revenue_30d * u_mult * (1 + price_chg)
        prof = new_contrib - ads
    # PPC budget change: diminishing returns + organic halo
    if ppc_chg:
        d_spend = ads * ppc_chg
        mroas = d.roas * (ASSUME["ppc_marginal_roas_factor"] if ppc_chg > 0 else 1 / ASSUME["ppc_marginal_roas_factor"])
        d_sales = d_spend * mroas * (1 + ASSUME["organic_halo"])
        prof = prof + d_sales * d.cm_rate - d_spend
        rev = rev + d_sales
        ads = ads + d_spend
    # target ACOS: scale spend on campaigns above target down to the target
    if target_acos is not None and camp is not None:
        e = ASSUME["bid_cut_sales_elasticity"]
        c = camp[camp.acos > target_acos].copy()
        c["new_spend"] = (target_acos * c.ad_sales / c.spend ** e) ** (1 / (1 - e))
        c["new_spend"] = np.minimum(c.new_spend, c.spend)
        c["lost_sales"] = c.ad_sales * (1 - (c.new_spend / c.spend) ** e)
        g = c.groupby("sku")[["spend", "new_spend", "lost_sales"]].sum()
        tot = camp.groupby("sku")[["spend", "ad_sales"]].sum()
        # apply the last-30-day cut ratios to the forecast baseline
        cut_share = ((g.spend - g.new_spend) / tot.spend).reindex(d.index).fillna(0)
        lost_share = (g.lost_sales / tot.ad_sales).reindex(d.index).fillna(0)
        saved = ads * cut_share
        lost = ads * d.roas * lost_share
        rev = rev - lost
        prof = prof - lost * d.cm_rate + saved
        ads = ads - saved
    out["revenue"], out["net_profit"], out["ad_spend"] = rev, prof, ads
    return out


def scenarios(con, cid):
    d = scenario_inputs(con, cid)
    camp = q(con, "SELECT sku, campaign_name, spend, ad_sales, acos FROM v_campaign_performance WHERE client_id=:c AND period='L30' AND spend > 0", c=cid)
    defs = [("Baseline (forecast)", {}), ("PPC budget +20%", dict(ppc_chg=0.20)), ("PPC budget -20%", dict(ppc_chg=-0.20)),
            ("Price +5%", dict(price_chg=0.05)), ("Price -5%", dict(price_chg=-0.05)),
            (f"Reduce ACOS to {int(ASSUME['target_acos'] * 100)}%", dict(target_acos=ASSUME["target_acos"], camp=camp)),
            ("Price +5% and ACOS to 25%", dict(price_chg=0.05, target_acos=ASSUME["target_acos"], camp=camp))]
    rows, sku_rows = [], []
    base = None
    for name, kw in defs:
        r = run_scenario(d, **kw)
        t = r[["revenue", "net_profit", "ad_spend"]].sum()
        if base is None:
            base = t
        rows.append(dict(client_id=cid, scenario=name, revenue_30d=round(t.revenue, 2), net_profit_30d=round(t.net_profit, 2), ad_spend_30d=round(t.ad_spend, 2),
                         revenue_change=round(t.revenue - base.revenue, 2), profit_change=round(t.net_profit - base.net_profit, 2),
                         tacos=round(t.ad_spend / t.revenue, 4)))
        for s, x in r.iterrows():
            sku_rows.append(dict(client_id=cid, scenario=name, sku=s, revenue_30d=round(x.revenue, 2), net_profit_30d=round(x.net_profit, 2), ad_spend_30d=round(x.ad_spend, 2)))
    grid = []
    for pc in (-0.10, -0.05, 0.0, 0.05, 0.10):
        for bc in (-0.30, -0.20, -0.10, 0.0, 0.10, 0.20, 0.30, 0.50):
            t = run_scenario(d, price_chg=pc, ppc_chg=bc)[["revenue", "net_profit"]].sum()
            grid.append(dict(client_id=cid, price_change=pc, ppc_budget_change=bc, revenue_30d=round(t.revenue, 2), net_profit_30d=round(t.net_profit, 2),
                             profit_change=round(t.net_profit - base.net_profit, 2)))
    return pd.DataFrame(rows), pd.DataFrame(sku_rows), pd.DataFrame(grid)


# ============================================================================
# SEO suggestions, competitor actions, customer analytics
# ============================================================================
def listing_suggestions(con, cid) -> pd.DataFrame:
    lq = q(con, "SELECT l.*, s.title, s.bullet_1, s.bullet_2, s.bullet_3, s.bullet_4, s.bullet_5 FROM v_listing_quality l JOIN stg_listings s USING (client_id, sku) WHERE l.client_id=:c", c=cid)
    kc = q(con, "SELECT * FROM v_keyword_coverage WHERE client_id=:c AND relevance_score >= 0.8", c=cid)
    brand = q(con, "SELECT brand FROM stg_products WHERE client_id=:c LIMIT 1", c=cid).brand[0]
    rows = []
    for r in lq.itertuples():
        k = kc[kc.sku == r.sku].sort_values("search_volume_monthly", ascending=False)
        missing_title = k[k.in_title == 0].keyword.tolist()
        missing_all = k[(k.in_title + k.in_bullets + k.in_backend) == 0].keyword.tolist()
        title = r.title
        if r.title_length < 120 and missing_title:
            core = r.title.replace(brand, "").strip()
            parts = [w.title() for w in missing_title[:3]]
            if not any(core.lower() in w.lower() for w in parts):
                parts.insert(0, core)
            title = (f"{brand} " + ", ".join(parts))[:195]   # draft; `--llm` lets Claude write final copy
        bullets = [f"Add a bullet led by '{m}'" for m in missing_all[:2]]
        if r.bullet_count < 5:
            bullets.append(f"Fill all 5 bullets (has {r.bullet_count}): benefit first, then proof (material, size, warranty)")
        desc = "Add A+ content: comparison chart vs your other SKUs, brand story, lifestyle modules" if not r.has_aplus else (
            "Expand description to 1,000+ characters with use cases" if r.description_length < 1000 else "OK")
        imgs = []
        if r.image_count < 7:
            imgs.append(f"Add {7 - r.image_count} images: lifestyle, infographic with dimensions, comparison, in-use close-up")
        if not r.has_video:
            imgs.append("Add a 30-45 s product video")
        rows.append(dict(client_id=cid, sku=r.sku, listing_score=r.listing_score, title_now=r.title, title_suggested=title if title != r.title else "OK",
                         keywords_to_add=", ".join(missing_all[:5]), bullet_suggestions="; ".join(bullets) or "OK",
                         description_suggestion=desc, image_suggestions="; ".join(imgs) or "OK",
                         expected_cvr_lift=round(min((100 - r.listing_score) / 100 * 0.35, 0.25), 3)))
    return pd.DataFrame(rows)


def competitor_actions(con, cid) -> pd.DataFrame:
    b = q(con, "SELECT * FROM v_competitor_benchmark WHERE client_id=:c", c=cid)
    lq = q(con, "SELECT sku, image_count, star_rating, review_count, keyword_coverage FROM v_listing_quality WHERE client_id=:c", c=cid).set_index("sku")
    rv = q(con, """SELECT sku, MAX(cumulative_reviews) - MIN(cumulative_reviews) growth FROM fact_review_weekly
                   WHERE client_id=:c AND week_start > date((SELECT MAX(week_start) FROM fact_review_weekly WHERE client_id=:c),'-84 days') GROUP BY sku""", c=cid).set_index("sku")
    ks = q(con, """SELECT sku, est_organic_click_share FROM v_keyword_share_weekly k WHERE client_id=:c
                   AND week_start=(SELECT MAX(week_start) FROM v_keyword_share_weekly WHERE client_id=:c)""", c=cid).set_index("sku")
    rows = []
    for s, g in b.groupby("sku"):
        me = lq.loc[s]
        cheapest = g.sort_values("competitor_price").iloc[0]
        recs = []
        if cheapest.our_premium > 0.15:
            recs.append(f"Match price: {cheapest.competitor_brand} is {pct(cheapest.our_premium)} cheaper ({money(cheapest.competitor_price)}); run a coupon to within 5-8%")
        if me.image_count < 7:
            recs.append(f"Improve images: {int(me.image_count)} vs 7+ for top listings")
        if me.keyword_coverage < 0.8:
            recs.append(f"Add keywords: covers {pct(me.keyword_coverage)} of search volume")
        if g.review_growth_12w.mean() > 2 * max(rv.growth.get(s, 0), 1):
            recs.append(f"Grow reviews: competitors added {g.review_growth_12w.mean():.0f} reviews each in 12 weeks vs {int(rv.growth.get(s, 0))} for us (Vine, request-a-review)")
        if me.star_rating < g.competitor_rating.mean() - 0.2:
            recs.append(f"Fix quality: rating {me.star_rating} vs competitor average {g.competitor_rating.mean():.1f}")
        rows.append(dict(client_id=cid, sku=s, our_price=g.our_price.iloc[0], cheapest_competitor=cheapest.competitor_brand,
                         cheapest_price=cheapest.competitor_price, avg_competitor_price=round(g.competitor_price.mean(), 2),
                         our_rating=me.star_rating, avg_competitor_rating=round(g.competitor_rating.mean(), 2), our_reviews=me.review_count,
                         avg_competitor_reviews=round(g.competitor_reviews.mean()), our_review_growth_12w=int(rv.growth.get(s, 0)),
                         avg_competitor_review_growth_12w=round(g.review_growth_12w.mean()),
                         est_organic_click_share=ks.est_organic_click_share.get(s, 0),
                         recommendations=" | ".join(recs) or "Hold position"))
    return pd.DataFrame(rows)


def customer_returns(con, cid) -> pd.DataFrame:
    f = q(con, "SELECT f.*, p.unit_landed_cost FROM v_fee_breakdown_l90 f JOIN dim_product p USING (client_id, sku) WHERE f.client_id=:c", c=cid)
    un = q(con, """SELECT sku, SUM(CASE WHEN is_sellable=0 THEN quantity ELSE 0 END) unsellable FROM fact_return r JOIN v_as_of a USING (client_id)
                   WHERE r.client_id=:c AND r.return_date > date(a.as_of_date,'-90 days') GROUP BY sku""", c=cid).set_index("sku")
    th = q(con, """SELECT sku, theme, COUNT(*) n FROM fact_negative_review WHERE client_id=:c AND review_date > date((SELECT MAX(review_date) FROM fact_negative_review WHERE client_id=:c),'-180 days')
                   GROUP BY sku, theme ORDER BY n DESC""", c=cid)
    rr = q(con, "SELECT sku, reason, returned_units FROM v_returns_by_reason WHERE client_id=:c ORDER BY returned_units DESC", c=cid)
    rows = []
    for r in f.itertuples():
        unsell = un.unsellable.get(r.sku, 0)
        cost = r.refunds + r.refund_fees + unsell * r.unit_landed_cost - (r.returned_units - unsell) * 0  # resellable units go back to stock
        gross_profit = r.net_profit + cost
        t = th[th.sku == r.sku].head(2)
        rs = rr[rr.sku == r.sku].head(1)
        rows.append(dict(client_id=cid, sku=r.sku, units_l90=r.units, returned_units_l90=r.returned_units,
                         return_rate=round(r.returned_units / r.units, 4) if r.units else 0, refunds_l90=r.refunds,
                         return_cost_l90=round(cost, 2), return_cost_pct_of_profit=round(cost / gross_profit, 4) if gross_profit > 0 else None,
                         top_return_reason=rs.reason.iloc[0] if len(rs) else "", top_negative_themes=", ".join(f"{a} ({b})" for a, b in zip(t.theme, t.n))))
    return pd.DataFrame(rows).sort_values("return_cost_l90", ascending=False)


# ============================================================================
# Layer 3: ranked action engine, with all four AI layers per action
# ============================================================================
def short_action(a) -> tuple[str, str]:
    """(short action, difficulty)"""
    c, act, p = a.category, a.action, a.problem
    if c == "Advertising" and p.startswith("Wasted spend"):
        n = act.count("'") // 2
        return f"Add {n} negative keywords", "Easy"
    if c == "Advertising" and "break-even ACOS" in p:
        return "Cut bids above break-even ACOS", "Easy"
    if c == "Advertising" and p.startswith("Keyword opportunity"):
        return "Harvest search terms to exact match", "Easy"
    if c == "Advertising":
        return "Rebalance ads toward organic rank", "Medium"
    if c == "Inventory" and ("Out of stock" in p or "Stock-out" in p):
        units = act.split("PO for ")[1].split(" units")[0] if "PO for " in act else ""
        units = units.replace(",", "")
        return (f"Reorder {int(units):,} units" if units.isdigit() else "Reorder now"), "Easy"
    if c == "Inventory":
        return "Liquidate overstock and pause POs", "Medium"
    if c == "Profitability" and p.startswith("Losing"):
        return "Fix unit economics (price, ads, coupons)", "Medium"
    if c == "Profitability" and p.startswith("Thin"):
        return "Review price and ad efficiency", "Medium"
    if c == "Profitability":
        return "Scale exact-match budget on best seller", "Easy"
    if c == "Listing & SEO" and p.startswith("Listing quality"):
        return "Rewrite listing (title, bullets, images, A+)", "Medium"
    if c == "Listing & SEO" and p.startswith("Missing"):
        return "Add missing keywords to listing", "Easy"
    if c == "Listing & SEO":
        return "Ranking push on lost keywords", "Medium"
    if c == "Competition":
        return "Match competitor price with coupon", "Easy"
    if c == "Returns":
        return "Supplier quality claim + listing fix", "Hard"
    if c == "Sales trend" and a.severity == "GREEN":
        return "Scale stock and ads on growing product", "Easy"
    return "Diagnose decline and fix main driver", "Medium"


def predictive_text(a, plan: pd.DataFrame) -> str:
    if a.category == "Inventory" and a.sku in plan.sku.values:
        r = plan.set_index("sku").loc[a.sku]
        if r.stockout_days_before_arrival > 0:
            when = "now" if r.on_hand == 0 else f"on {r.projected_stockout_date}"
            return (f"Stock-out {when}; even if ordered today, {int(r.stockout_days_before_arrival)} days without stock. "
                    f"Revenue at risk {money(r.stockout_revenue_risk)}, profit at risk {money(r.stockout_profit_risk)}.")
        if r.excess_units > 0:
            return f"{int(r.excess_units):,} excess units will cost about {money(r.overstock_cost_risk_12m)} over 12 months in storage, aged-inventory fees and cash."
    if a.severity == "GREEN":
        return f"Doing this is expected to add about {money(abs(a.expected_monthly_impact))} per month."
    return f"If nothing changes, about {money(abs(a.expected_monthly_impact))} per month keeps being lost ({money(abs(a.expected_monthly_impact) * 12)} a year)."


def action_plan(con, cid, plan: pd.DataFrame) -> pd.DataFrame:
    al = q(con, "SELECT * FROM ai_alerts WHERE client_id=:c", c=cid)
    as_of = pd.Timestamp(q(con, "SELECT as_of_date FROM v_as_of WHERE client_id=:c", c=cid).as_of_date[0])
    al["impact_type"] = np.where(al.severity == "GREEN", "Grow", "Recover")
    al.loc[al.category == "Inventory", "impact_type"] = "Protect"
    # "top profit driver" alerts carry the product's profit, not an uplift: value the action at 10% of it
    top = (al.category == "Profitability") & (al.severity == "GREEN")
    al["expected_monthly_impact"] = al.est_monthly_impact_usd.abs()
    al.loc[top, "expected_monthly_impact"] *= 0.10
    sa = al.apply(short_action, axis=1, result_type="expand")
    al["action_short"], al["difficulty"] = sa[0], sa[1]
    al["owner"] = al.category.map(OWNER)
    al["confidence"] = al.category.map(CONFIDENCE)
    al.loc[al.severity == "GREEN", "confidence"] -= 0.10
    al["weighted_impact"] = al.expected_monthly_impact * al.confidence
    urgency = np.where(al.severity == "RED", 0, np.where(al.severity == "YELLOW", 7, 14))
    al["due_date"] = [(as_of + pd.Timedelta(days=int(u + DIFF_DAYS[d]))).date().isoformat() for u, d in zip(urgency, al.difficulty)]
    al["descriptive"] = al.problem
    al["diagnostic"] = al.cause
    al["prescriptive"] = al.action
    al["predictive"] = [predictive_text(a, plan) for a in al.itertuples()]
    al = al.sort_values(["weighted_impact"], ascending=False).reset_index(drop=True)
    al.insert(0, "priority", al.index + 1)
    cols = ["client_id", "priority", "alert_id", "severity", "category", "sku", "entity", "action_short", "expected_monthly_impact",
            "impact_type", "difficulty", "owner", "confidence", "weighted_impact", "due_date", "descriptive", "diagnostic", "prescriptive", "predictive"]
    return al[cols]


def recoverable_profit(ap: pd.DataFrame) -> float:
    """Monthly profit that fixing Red/Yellow problems would recover, without double counting:
    losses on loss-making SKUs are the *result* of ads/fees/returns problems, so only cause-level
    actions are summed, and for advertising the larger of 'wasted spend' and 'spend above break-even' per SKU is used."""
    r = ap[(ap.severity != "GREEN") & (ap.impact_type == "Recover") & (~ap.category.isin(["Profitability", "Sales trend"]))].copy()
    adv = r[r.category == "Advertising"].groupby("sku").expected_monthly_impact.max().sum()
    other = r[r.category != "Advertising"].expected_monthly_impact.sum()
    return float(adv + other)


# ============================================================================
# AI executive summary
# ============================================================================
def exec_summary(con, cid, kx, rc, ap, plan, life) -> dict:
    cur, prev = account_periods(con, cid)
    name = q(con, "SELECT client_name FROM dim_client WHERE client_id=:c", c=cid).client_name[0]
    as_of = q(con, "SELECT as_of_date FROM v_as_of WHERE client_id=:c", c=cid).as_of_date[0]
    s_chg, p_chg = cur.sales / prev.sales - 1, cur.profit / prev.profit - 1
    cost_chg = {"advertising cost": (cur.ads - prev.ads, cur.ads / prev.ads - 1), "Amazon fees": (cur.fees - prev.fees, cur.fees / prev.fees - 1),
                "promotions": (cur.promotions - prev.promotions, cur.promotions / max(prev.promotions, 1) - 1),
                "refunds": (cur.refunds - prev.refunds, cur.refunds / max(prev.refunds, 1) - 1)}
    big = max(cost_chg, key=lambda k: cost_chg[k][0])
    so30 = plan[(plan.projected_stockout_date.notna()) & (pd.to_datetime(plan.projected_stockout_date) <= pd.Timestamp(as_of) + pd.Timedelta(days=30))]
    so_txt = [f"{r.sku} {'is out of stock now' if r.on_hand == 0 else 'runs out ' + pd.Timestamp(r.projected_stockout_date).strftime('%b %d')}" for r in so30.itertuples()]
    so_risk = so30.stockout_revenue_risk.sum()
    camp = q(con, "SELECT v.sku, v.campaign_name, v.spend, v.ad_sales, b.breakeven_acos FROM v_campaign_performance v JOIN (SELECT sku, MAX(breakeven_acos) breakeven_acos FROM v_search_term_analysis WHERE client_id=:c GROUP BY sku) b USING (sku) WHERE v.client_id=:c AND v.period='L30'", c=cid)
    camp["profit"] = camp.ad_sales * camp.breakeven_acos - camp.spend    # contribution earned by ad sales minus spend
    neg = camp[camp.profit < 0].sort_values("profit")
    rec = recoverable_profit(ap)
    pri = ap[ap.severity != "GREEN"].head(3)
    growing = life[life.stage.isin(["Growth", "Launch"])].sku.tolist()
    lines = {
        "descriptive": [f"Sales {'increased' if s_chg >= 0 else 'decreased'} {pct(abs(s_chg))} in the last 30 days to {money(cur.sales)}.",
                        f"Net profit {'increased' if p_chg >= 0 else 'declined'} {pct(abs(p_chg))} to {money(cur.profit)} ({pct(cur.profit / cur.net_sales)} margin)."],
        "diagnostic": [f"The largest cost driver was {big} ({pct(cost_chg[big][1], True)}, +{money(cost_chg[big][0])}).",
                       kx[kx.kpi == "ACOS"].headline.iloc[0] + " Main driver: " + kx[kx.kpi == "ACOS"].main_driver.iloc[0] + "."],
        "predictive": [(f"{len(so30)} SKU{'s are' if len(so30) != 1 else ' is'} out of stock or will stock out within 30 days ({'; '.join(so_txt)}); "
                        f"revenue at risk before new stock lands: {money(so_risk)}.") if len(so30) else "No stock-outs expected in the next 30 days.",
                       f"Next 30 days forecast: {money(q(con, 'SELECT SUM(revenue_30d) v FROM forecast_summary WHERE client_id=:c', c=cid).v[0])} sales."],
        "prescriptive": [f"{len(neg)} campaigns are spending {money(neg.spend.sum())}/month with negative profitability.",
                         f"Estimated recoverable profit: {money(rec)}/month."],
    }
    priorities = [f"{r.action_short} ({r.sku})" for r in pri.itertuples()]
    return dict(client_id=cid, client=name, as_of=as_of, sales=cur.sales, sales_chg=s_chg, profit=cur.profit, profit_chg=p_chg,
                orders=int(cur.orders), units=int(cur.units), tacos=cur.ads / cur.sales, margin=cur.profit / cur.net_sales,
                prev_tacos=prev.ads / prev.sales, prev_margin=prev.profit / prev.net_sales, orders_chg=cur.orders / prev.orders - 1,
                lines=lines, priorities=priorities, recoverable=rec, negative_campaigns=len(neg), negative_campaign_spend=neg.spend.sum(),
                stockout_30d=so30.sku.tolist(), stockout_revenue_risk=so_risk, growing=growing,
                top_opportunities=ap[ap.severity == "GREEN"].head(4)[["action_short", "sku", "expected_monthly_impact"]].to_dict("records"),
                top_risks=ap[ap.severity == "RED"].head(4)[["action_short", "sku", "expected_monthly_impact"]].to_dict("records"))


def summary_markdown(s: dict) -> str:
    out = [f"# AI Executive Summary: {s['client']}", f"_Data through {s['as_of']} (last 30 days vs prior 30). Synthetic data._", ""]
    for layer, title in (("descriptive", "What happened"), ("diagnostic", "Why it happened"), ("predictive", "What will happen"), ("prescriptive", "What it is worth")):
        out.append(f"**{title}.** " + " ".join(s["lines"][layer]))
        out.append("")
    out.append("**Priority:**")
    out += [f"{i}. {p}" for i, p in enumerate(s["priorities"], 1)]
    return "\n".join(out) + "\n"


def llm_summary(s: dict) -> str | None:
    try:
        import anthropic
    except ImportError:
        return None
    try:
        resp = anthropic.Anthropic().beta.messages.create(
            model="claude-opus-5-5", max_tokens=16000, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            output_config={"effort": "medium"},
            system="You are an Amazon business analyst. Rewrite this executive summary for the seller in under 180 words, Markdown. "
                   "Keep the structure: what happened, why, what will happen, priorities. Use only numbers in the JSON.",
            messages=[{"role": "user", "content": json.dumps(s, default=str)}])
    except Exception as exc:
        print(f"  LLM summary skipped: {type(exc).__name__}")
        return None
    if resp.stop_reason == "refusal":
        return None
    return "".join(b.text for b in resp.content if b.type == "text")


# ============================================================================
def main() -> None:
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--llm", action="store_true")
    args = ap_.parse_args()
    con = sqlite3.connect(DB)
    tables: dict[str, list] = {}
    summaries = {}
    for cid in q(con, "SELECT client_id FROM dim_client").client_id:
        kx = kpi_explained(con, cid)
        rc = sku_root_cause(con, cid)
        life, life_w = lifecycle(con, cid)
        plan, curves = po_plan(con, cid)
        sc, sc_sku, grid = scenarios(con, cid)
        ap = action_plan(con, cid, plan)
        ls = listing_suggestions(con, cid)
        ca = competitor_actions(con, cid)
        cr = customer_returns(con, cid)
        s = exec_summary(con, cid, kx, rc, ap, plan, life)
        summaries[cid] = s
        md = (llm_summary(s) if args.llm else None) or summary_markdown(s)
        (OUT / f"{cid}_executive_summary.md").write_text(md)
        ex = pd.DataFrame([dict(client_id=cid, layer=k, line_no=i + 1, text=t) for k, v in s["lines"].items() for i, t in enumerate(v)]
                          + [dict(client_id=cid, layer="priority", line_no=i + 1, text=t) for i, t in enumerate(s["priorities"])])
        kp = pd.DataFrame([dict(client_id=cid, as_of=s["as_of"], sales_30d=s["sales"], sales_change=s["sales_chg"], net_profit_30d=s["profit"],
                                profit_change=s["profit_chg"], orders_30d=s["orders"], tacos=s["tacos"], net_margin=s["margin"],
                                recoverable_profit_monthly=round(s["recoverable"], 2), negative_campaigns=s["negative_campaigns"],
                                negative_campaign_spend=round(s["negative_campaign_spend"], 2), stockout_revenue_risk=round(s["stockout_revenue_risk"], 2))])
        for name, df in (("ai_summary_kpis", kp), ("ai_kpi_explained", kx), ("ai_root_cause", rc), ("ai_lifecycle", life), ("ai_lifecycle_weekly", life_w),
                         ("ai_po_plan", plan), ("ai_inventory_projection", curves), ("ai_scenarios", sc), ("ai_scenarios_sku", sc_sku),
                         ("ai_scenario_grid", grid), ("ai_action_plan", ap), ("ai_listing_suggestions", ls), ("ai_competitor_actions", ca),
                         ("ai_customer_returns", cr), ("ai_executive_summary", ex)):
            tables.setdefault(name, []).append(df)
            df.to_csv(MARTS / cid / f"{name.removeprefix('ai_')}.csv", index=False)
        ap.to_json(OUT / f"{cid}_action_plan.json", orient="records", indent=2)
        print(f"{cid}: {len(ap)} ranked actions, recoverable {money(s['recoverable'])}/mo, stages "
              + ", ".join(f"{k}={v}" for k, v in life.stage.value_counts().items()))
    for name, dfs in tables.items():
        pd.concat(dfs).to_sql(name, con, if_exists="replace", index=False)
    # marts that come straight from SQL views
    for view, fname in (("v_fee_breakdown_l90", "fee_breakdown_l90"), ("v_break_even", "break_even"), ("v_placement_performance", "placement_performance_l28"),
                        ("v_competitor_benchmark", "competitor_benchmark"), ("v_keyword_share_weekly", "keyword_share_weekly"),
                        ("v_review_trend_monthly", "review_trend_monthly"), ("v_refund_trend_monthly", "refund_trend_monthly")):
        for cid in summaries:
            pd.read_sql(f"SELECT * FROM {view} WHERE client_id=?", con, params=(cid,)).to_csv(MARTS / cid / f"{fname}.csv", index=False)
    (OUT / "executive_summaries.json").write_text(json.dumps(summaries, indent=2, default=lambda o: float(o) if isinstance(o, (np.floating, np.integer)) else str(o)))
    con.commit()


if __name__ == "__main__":
    main()
