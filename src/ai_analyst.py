"""AI Business Analyst: turns the KPI layer into prioritised Red / Yellow / Green
alerts that say what the problem is, why it is happening and what to do.

Two layers:
  1. A deterministic rule engine (below). Every alert is traceable to a SQL
     view and a threshold, so the seller can audit why it fired.
  2. Optional narrative: if ANTHROPIC_API_KEY (or an `ant auth login` profile)
     is available and `--llm` is passed, Claude writes the weekly executive
     brief from the alert JSON. Without it, a templated brief is produced.

    python src/ai_analyst.py            # rules + templated brief
    python src/ai_analyst.py --llm      # rules + Claude-written brief
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "warehouse" / "amazon_seller.db"
OUT = ROOT / "outputs"
MARTS = ROOT / "data" / "marts"
SEV_WEIGHT = {"RED": 3, "YELLOW": 2, "GREEN": 1}

# Thresholds a seller can tune (kept in one place on purpose)
T = dict(
    thin_margin=0.10, high_return_rate=0.08, wasted_spend_red=400.0, listing_red=60, listing_yellow=75,
    price_premium=0.15, rank_drop=10, sales_drop_red=-0.20, sales_drop_yellow=-0.10, sales_growth=0.15,
    tacos_jump=0.30,
)


def q(con, sql, **params):
    return pd.read_sql(sql, con, params=params)


def money(x: float) -> str:
    sign, x = ("-" if x < 0 else ""), abs(x)
    return sign + (f"${x:,.0f}" if x >= 100 else f"${x:,.2f}")


def pct(x: float) -> str:
    return f"{x * 100:.1f}%"


class AlertBook:
    def __init__(self, client_id: str):
        self.client_id, self.rows = client_id, []

    def add(self, severity, category, entity, sku, problem, cause, action, impact, metric=None):
        self.rows.append(dict(client_id=self.client_id, severity=severity, category=category, entity=entity, sku=sku,
                              problem=problem, cause=cause, action=action, est_monthly_impact_usd=round(float(impact), 2),
                              metric=metric))

    def frame(self) -> pd.DataFrame:
        df = pd.DataFrame(self.rows)
        df["priority_score"] = df.severity.map(SEV_WEIGHT) * 10_000 + df.est_monthly_impact_usd.abs()
        df = df.sort_values("priority_score", ascending=False).reset_index(drop=True)
        df.insert(0, "rank", df.index + 1)
        df.insert(1, "alert_id", [f"{self.client_id[-1].upper()}-{i + 1:03d}" for i in df.index])
        return df


# ----------------------------------------------------------------------------
# Rules
# ----------------------------------------------------------------------------
def profitability_rules(con, cid, ab: AlertBook):
    pp = q(con, "SELECT * FROM v_product_profitability WHERE client_id=:c AND period='L90'", c=cid)
    port = pp[["net_sales", "amazon_fees", "cogs", "ad_spend"]].sum()
    port_fee, port_ads = port.amazon_fees / port.net_sales, port.ad_spend / port.net_sales
    prod = q(con, "SELECT sku, list_price, fba_fee_per_unit, unit_landed_cost FROM dim_product WHERE client_id=:c", c=cid).set_index("sku")
    for _, r in pp.iterrows():
        fee_pct, ads_pct, cogs_pct = r.amazon_fees / r.net_sales, r.ad_spend / r.net_sales, r.cogs / r.net_sales
        p = prod.loc[r.sku]
        drivers = []
        if fee_pct > port_fee + 0.04:
            drivers.append(f"Amazon fees take {pct(fee_pct)} of sales vs {pct(port_fee)} portfolio average "
                           f"(FBA fee {money(p.fba_fee_per_unit)} on a {money(p.list_price)} price)")
        if ads_pct > port_ads + 0.04:
            drivers.append(f"ad spend is {pct(ads_pct)} of sales vs {pct(port_ads)} average")
        if cogs_pct > 0.38:
            drivers.append(f"landed cost is {pct(cogs_pct)} of sales")
        if r.return_rate > T["high_return_rate"]:
            drivers.append(f"returns at {pct(r.return_rate)}")
        cause = "; ".join(drivers) or "costs are spread evenly; price is too low for the cost structure"
        monthly = r.net_profit / 3
        if r.net_margin < 0:
            actions = []
            if ads_pct > port_ads + 0.04:
                actions.append("cut ad spend to break-even ACOS (pause loose-match/broad, lower bids 25%)")
            if fee_pct > port_fee + 0.04:
                actions.append(f"test a price of {money(p.list_price * 1.12)} or a multi-pack to spread the FBA fee")
            actions.append("stop coupons until margin is positive")
            ab.add("RED", "Profitability", r.product_name, r.sku,
                   f"Losing money: {money(r.net_profit)} net profit on {money(r.net_sales)} sales in the last 90 days ({pct(r.net_margin)} margin).",
                   cause, (lambda t: t[0].upper() + t[1:])("; ".join(actions)) + ".", monthly, r.net_margin)
        elif r.net_margin < T["thin_margin"]:
            ab.add("YELLOW", "Profitability", r.product_name, r.sku,
                   f"Thin margin: {pct(r.net_margin)} net margin ({money(r.profit_per_unit)} profit per unit) over 90 days.",
                   cause, "Review price, ad efficiency and fees before scaling this product.", monthly, r.net_margin)
    top = pp.sort_values("net_profit", ascending=False).head(2)
    for _, r in top.iterrows():
        ab.add("GREEN", "Profitability", r.product_name, r.sku,
               f"Top profit driver: {money(r.net_profit)} net profit in 90 days at {pct(r.net_margin)} margin.",
               f"Healthy unit economics ({money(r.profit_per_unit)} per unit) with TACOS of {pct(r.tacos)}.",
               "Protect stock and Buy Box; raise budgets on exact-match keywords that convert below break-even ACOS.",
               r.net_profit / 3, r.net_margin)


def advertising_rules(con, cid, ab: AlertBook):
    st = q(con, "SELECT * FROM v_search_term_analysis WHERE client_id=:c", c=cid)
    be = st.groupby("sku").breakeven_acos.first()
    # wasted spend per product (search terms with clicks and no sales, all campaigns)
    waste = st[st.is_wasted_spend == 1]
    for sku, g in waste.groupby("sku"):
        spend = g.spend.sum()
        if spend < 100:
            continue
        terms = g.groupby("customer_search_term").spend.sum().sort_values(ascending=False)
        camps = ", ".join(sorted(g.campaign_name.unique()))
        ab.add("RED" if spend >= T["wasted_spend_red"] else "YELLOW", "Advertising", camps, sku,
               f"Wasted spend: {money(spend)} in 90 days on {terms.size} search terms with clicks but zero orders.",
               "Shoppers searching for other products (" + ", ".join(f"'{t}'" for t in terms.index[:3]) + ") match broad/auto targeting.",
               "Add as negative exact: " + ", ".join(f"'{t}'" for t in terms.index[:5]) + ".", spend / 3, spend)
    # campaigns above break-even ACOS, one alert per product
    cp = q(con, "SELECT * FROM v_campaign_performance WHERE client_id=:c AND period='L30'", c=cid)
    for sku, g in cp.groupby("sku"):
        b = be.get(sku, 0.3)
        bad = g[(g.acos > b) & (g.spend > 75)].sort_values("spend", ascending=False)
        if bad.empty:
            continue
        excess = (bad.spend - bad.ad_sales * max(b, 0)).sum()
        worst = bad.acos.max()
        sev = "RED" if worst > 1.5 * b and excess > 300 else "YELLOW"
        detail = "; ".join(f"{n.split(' | ')[-1]} ACOS {pct(a)} on {money(sp)}" for n, a, sp in zip(bad.campaign_name, bad.acos, bad.spend))
        ab.add(sev, "Advertising", ", ".join(bad.campaign_name), sku,
               f"{len(bad)} of {len(g)} campaigns run above the break-even ACOS of {pct(b)} (last 30 days: {detail}).",
               f"Break-even ACOS (contribution margin before ads) is {pct(b)}; "
               f"CPC {money(bad.spend.sum() / bad.clicks.sum())} at {pct(bad.ad_orders.sum() / bad.clicks.sum())} conversion cannot pay for itself.",
               f"Cut bids ~{min(int((1 - b / worst) * 100), 40)}% on the worst targets, shift budget to the exact campaign, add the wasted terms as negatives.",
               excess, worst)
    # harvest + scale opportunities
    hv = st[st.recommendation == "Harvest to exact campaign"].sort_values("ad_sales", ascending=False)
    for sku, g in hv.groupby("sku"):
        g = g.head(3)
        ab.add("GREEN", "Advertising", ", ".join(f"'{t}'" for t in g.customer_search_term), sku,
               f"Keyword opportunity: {len(g)} converting search terms from broad/auto ({int(g.ad_orders.sum())} orders, ACOS {pct(g.spend.sum() / g.ad_sales.sum())}).",
               "These terms convert well below break-even ACOS but are only reached through loose targeting.",
               "Add them as exact-match keywords with their own bids and as negative exact in the source campaign.",
               g.ad_sales.sum() / 3 * 0.2)
    # TACOS creeping up
    tm = q(con, """SELECT sku, SUM(CASE WHEN period='L30' THEN tacos END) t30, SUM(CASE WHEN period='L365' THEN tacos END) t365,
                          SUM(CASE WHEN period='L30' THEN gross_sales END) s30
                   FROM v_product_profitability WHERE client_id=:c GROUP BY sku""", c=cid)
    for _, r in tm.iterrows():
        if r.t365 and r.t30 / r.t365 - 1 > T["tacos_jump"]:
            ab.add("YELLOW", "Advertising", r.sku, r.sku,
                   f"TACOS rose to {pct(r.t30)} in the last 30 days vs {pct(r.t365)} over the year.",
                   "Ads are buying a growing share of sales; organic sales are not keeping up.",
                   "Check organic rank on core keywords and listing conversion before adding budget.", (r.t30 - r.t365) * r.s30)


def inventory_rules(con, cid, ab: AlertBook):
    inv = q(con, """SELECT h.*, f.units_30d, f.revenue_30d, f.net_profit_30d, f.recommended_reorder_units, f.projected_stockout_date,
                           f.reorder_deadline, f.days_of_cover_forecast
                    FROM v_inventory_health h JOIN forecast_summary f ON f.client_id=h.client_id AND f.sku=h.sku
                    WHERE h.client_id=:c""", c=cid)
    store = q(con, """SELECT sku, -SUM(amount) fees FROM fact_settlement WHERE client_id=:c
                      AND fee_category IN ('storage_fees','aged_inventory_fees') AND posted_date >= date((SELECT as_of_date FROM v_as_of WHERE client_id=:c), '-90 days')
                      GROUP BY sku""", c=cid).set_index("sku").fees
    for _, r in inv.iterrows():
        if r.stock_status == "OUT OF STOCK":
            ab.add("RED", "Inventory", r.product_name, r.sku,
                   f"Out of stock now. Forecast demand is {int(r.units_30d):,} units / {money(r.revenue_30d)} over the next 30 days.",
                   "Replenishment was not placed in time (no inbound shipment); ads have stopped serving and organic rank will slip.",
                   f"Place a PO for {int(r.recommended_reorder_units):,} units and air-freight the first ~30% to get back in stock; restart ads at lower bids once live.",
                   r.net_profit_30d)
        elif r.stock_status == "REORDER NOW":
            ab.add("RED" if r.days_of_cover < r.lead_time_days / 2 else "YELLOW", "Inventory", r.product_name, r.sku,
                   f"Stock-out risk: {r.days_of_cover:.0f} days of cover, but replenishment takes {r.lead_time_days} days. Projected stock-out {r.projected_stockout_date}.",
                   f"Selling {r.avg_daily_units_l30:.1f} units/day and nothing is inbound.",
                   f"Place a PO for {int(r.recommended_reorder_units):,} units now; consider air freight for the first 30%; lower ad bids to stretch stock.",
                   r.net_profit_30d)
        elif r.stock_status == "OVERSTOCK":
            ab.add("YELLOW", "Inventory", r.product_name, r.sku,
                   f"Overstock: {int(r.fulfillable_units)} units = {r.days_of_cover:.0f} days of cover ({int(r.age_181_plus)} units older than 180 days).",
                   f"Demand ({r.avg_daily_units_l30:.1f}/day) is far below stock; storage and aged-inventory fees were {money(store.get(r.sku, 0))} in 90 days.",
                   "Pause POs, run a 15-20% coupon or Outlet deal, and remove units older than 270 days before the next surcharge.",
                   store.get(r.sku, 0) / 3 + r.inventory_value_at_cost * 0.01)


def listing_rules(con, cid, ab: AlertBook):
    lq = q(con, "SELECT l.*, p.product_name FROM v_listing_quality l JOIN dim_product p USING (client_id, sku) WHERE l.client_id=:c", c=cid)
    miss = q(con, "SELECT * FROM v_missing_keywords WHERE client_id=:c", c=cid)
    pp = q(con, "SELECT sku, gross_sales FROM v_product_profitability WHERE client_id=:c AND period='L30'", c=cid).set_index("sku").gross_sales
    for _, r in lq.iterrows():
        gaps = []
        if r.title_length < 80: gaps.append(f"title is only {r.title_length} characters")
        if r.bullet_count < 5: gaps.append(f"{r.bullet_count} of 5 bullet points")
        if r.image_count < 7: gaps.append(f"{r.image_count} images (7+ recommended, include lifestyle and infographic)")
        if not r.has_aplus: gaps.append("no A+ content")
        if not r.has_video: gaps.append("no video")
        if r.keyword_coverage < 0.8: gaps.append(f"covers {pct(r.keyword_coverage)} of relevant keyword search volume")
        if r.listing_score < T["listing_yellow"]:
            sev = "RED" if r.listing_score < T["listing_red"] else "YELLOW"
            m = miss[miss.sku == r.sku].sort_values("search_volume_monthly", ascending=False)
            kw = ", ".join(f"'{k}' ({v / 1000:.0f}k/mo)" for k, v in zip(m.keyword[:3], m.search_volume_monthly[:3]))
            ab.add(sev, "Listing & SEO", r.product_name, r.sku,
                   f"Listing quality score {r.listing_score:.0f}/100.", (lambda t: t[0].upper() + t[1:])("; ".join(gaps)) + ".",
                   ("Rewrite the title to lead with the main keyword and key benefit; " if r.title_length < 80 else "")
                   + ("add missing keywords " + kw + "; " if kw else "")
                   + "add images and A+ content. Expected conversion lift 10-25%.",
                   pp.get(r.sku, 0) * 0.12, r.listing_score)
    for sku, g in miss.groupby("sku"):
        if lq[lq.sku == sku].listing_score.iloc[0] < T["listing_yellow"]:
            continue  # already covered above
        g = g.sort_values("search_volume_monthly", ascending=False)
        ab.add("YELLOW", "Listing & SEO", ", ".join(f"'{k}'" for k in g.keyword[:3]), sku,
               f"Missing keywords: {len(g)} relevant keywords ({int(g.search_volume_monthly.sum()):,} searches/month) are not in the title, bullets or backend terms.",
               "Amazon will not index or rank the listing for terms it does not contain" + (" (not indexed today)." if (g.is_indexed == 0).any() else "."),
               "Add them to bullets or backend search terms; add the highest-volume one to the title.", pp.get(sku, 0) * 0.05)
    rk = q(con, "SELECT * FROM v_keyword_rank_trend WHERE client_id=:c AND rank_change >= :d", c=cid, d=T["rank_drop"])
    for sku, g in rk.groupby("sku"):
        g = g.sort_values("search_volume_monthly", ascending=False)
        lines = ", ".join(f"'{k}' #{int(a)} to #{int(b)}" for k, a, b in zip(g.keyword[:3], g.rank_12w_ago[:3], g.rank_now[:3]))
        ab.add("RED" if g.rank_change.max() >= 20 else "YELLOW", "Listing & SEO", sku, sku,
               f"Organic rank falling: {lines} over 12 weeks.",
               "Lower sales velocity and/or a cheaper competitor is pushing the listing down the search results.",
               "Run a short exact-match ranking push on these keywords and fix price/listing gaps first.", pp.get(sku, 0) * 0.1)


def competitor_rules(con, cid, ab: AlertBook):
    cg = q(con, "SELECT g.*, p.product_name FROM v_competitor_price_gap g JOIN dim_product p USING (client_id, sku) WHERE g.client_id=:c", c=cid)
    dr = q(con, "SELECT * FROM v_sales_change_drivers WHERE client_id=:c", c=cid).set_index("sku")
    for _, r in cg.iterrows():
        if r.premium_vs_cheapest > T["price_premium"]:
            conv = dr.loc[r.sku].conversion_vs_account_pct
            sev = "RED" if conv < -0.10 else "YELLOW"
            ab.add(sev, "Competition", r.product_name, r.sku,
                   f"Priced {pct(r.premium_vs_cheapest)} above {r.cheapest_competitor} ({money(r.our_price)} vs {money(r.min_competitor_price)}).",
                   f"Conversion is {pct(abs(conv))} {'below' if conv < 0 else 'above'} the account trend over 8 weeks" + (" as shoppers switch to the cheaper option." if conv < 0 else "."),
                   "Match within 5-8% with a coupon (keeps list price), or defend with bundle/value messaging in images and title.",
                   dr.loc[r.sku].revenue_l56 / 2 * max(-conv, 0))


def returns_rules(con, cid, ab: AlertBook):
    pp = q(con, "SELECT * FROM v_product_profitability WHERE client_id=:c AND period='L90'", c=cid)
    rr = q(con, "SELECT * FROM v_returns_by_reason WHERE client_id=:c", c=cid)
    cm = q(con, """SELECT sku, customer_comments, COUNT(*) n FROM fact_return WHERE client_id=:c AND customer_comments <> ''
                   GROUP BY sku, customer_comments ORDER BY n DESC""", c=cid)
    price = q(con, "SELECT sku, list_price, unit_landed_cost FROM dim_product WHERE client_id=:c", c=cid).set_index("sku")
    for _, r in pp[pp.return_rate > T["high_return_rate"]].iterrows():
        top = rr[rr.sku == r.sku].sort_values("returned_units", ascending=False).head(2)
        comments = cm[cm.sku == r.sku].customer_comments.head(2).tolist()
        reason = ", ".join(f"{a.replace('_', ' ').lower()} ({pct(b)})" for a, b in zip(top.reason, top.share_of_sku_returns))
        cost = r.units * r.return_rate / 3 * (price.loc[r.sku].unit_landed_cost + 5)
        ab.add("RED", "Returns", r.product_name, r.sku,
               f"Return rate {pct(r.return_rate)} in the last 90 days (portfolio is about 3%).",
               f"Top reasons: {reason}." + (f" Customers say: \"{comments[0]}\"" + (f", \"{comments[1]}\"." if len(comments) > 1 else ".") if comments else ""),
               ("Open a quality claim with the supplier on the latest batch and inspect inbound units; " if "defective" in reason else "")
               + ("add a size chart image and 'measure your dog' guide; " if "small" in reason or "large" in reason else "")
               + "watch for an Amazon listing quality alert.", cost)


def sales_trend_rules(con, cid, ab: AlertBook):
    dr = q(con, "SELECT d.*, p.product_name FROM v_sales_change_drivers d JOIN dim_product p USING (client_id, sku) WHERE d.client_id=:c", c=cid)
    for _, r in dr.iterrows():
        rel = r.revenue_vs_account_pct
        effects = {"traffic (sessions)": r.sessions_vs_account_pct, "conversion rate": r.conversion_vs_account_pct}
        main = min(effects, key=effects.get) if rel < 0 else max(effects, key=effects.get)
        why = (f"sessions {'+' if r.sessions_change_pct >= 0 else ''}{pct(r.sessions_change_pct)}, conversion "
               f"{'+' if r.conversion_change_pct >= 0 else ''}{pct(r.conversion_change_pct)}, avg price "
               f"{'+' if r.avg_price_change_pct >= 0 else ''}{pct(r.avg_price_change_pct)}; the whole account moved "
               f"{'+' if r.account_revenue_change_pct >= 0 else ''}{pct(r.account_revenue_change_pct)} (Q4 seasonality)")
        head = (f"Sales {'+' if r.revenue_change_pct >= 0 else ''}{pct(r.revenue_change_pct)} over the last 8 weeks "
                f"({money(r.revenue_l56)} vs {money(r.revenue_prior_56)}), {pct(abs(rel))} {'behind' if rel < 0 else 'ahead of'} the account trend.")
        impact = r.revenue_prior_56 * (1 + r.account_revenue_change_pct) * rel / 2 * 0.25
        if rel <= T["sales_drop_yellow"]:
            if r.oos_days_l56 and r.oos_days_l56 > 0:
                hint, main = f"Out of stock {int(r.oos_days_l56)} of the last 56 days: restock first, then rebuild rank with ads.", "stock-outs"
            else:
                hint = {"traffic (sessions)": "Fewer shoppers reach the page: check organic rank on core keywords, ad impression share and the Buy Box.",
                        "conversion rate": "Shoppers visit but buy less: compare competitor prices and reviews, check the Buy Box and listing content."}[main]
            ab.add("RED" if rel <= T["sales_drop_red"] else "YELLOW", "Sales trend", r.product_name, r.sku,
                   "Declining product. " + head, f"Main driver is {main}: {why}.", hint, impact)
        elif rel >= T["sales_growth"]:
            ab.add("GREEN", "Sales trend", r.product_name, r.sku, "Growing faster than the account. " + head,
                   f"Main driver is {main}: {why}.",
                   "Make sure stock covers the higher run-rate and scale ads that are below break-even ACOS.", impact)


# ----------------------------------------------------------------------------
# Brief
# ----------------------------------------------------------------------------
def headline(con, cid) -> dict:
    d = q(con, """SELECT CASE WHEN date > date(a.as_of_date,'-30 days') THEN 'cur' ELSE 'prev' END p,
                         SUM(gross_sales) sales, SUM(net_sales) net_sales, SUM(net_profit) profit, SUM(ad_spend) ads, SUM(units) units,
                         SUM(amazon_fees) fees, SUM(refunds) refunds, SUM(promotions) promotions, SUM(cogs) cogs,
                         SUM(referral_fees + fba_fees + refund_fees) selling_fees, SUM(storage_fees) storage, SUM(other_fees) other_fees
                  FROM mart_daily_sku_pnl m JOIN v_as_of a USING (client_id)
                  WHERE client_id=:c AND date > date(a.as_of_date,'-60 days') GROUP BY 1""", c=cid).set_index("p")
    cur, prev = d.loc["cur"], d.loc["prev"]
    as_of = q(con, "SELECT as_of_date FROM v_as_of WHERE client_id=:c", c=cid).as_of_date[0]
    name = q(con, "SELECT client_name FROM dim_client WHERE client_id=:c", c=cid).client_name[0]
    return dict(client=name, as_of=as_of, sales=cur.sales, sales_chg=cur.sales / prev.sales - 1, profit=cur.profit,
                profit_chg=cur.profit / prev.profit - 1, margin=cur.profit / cur.net_sales, tacos=cur.ads / cur.sales,
                units=int(cur.units), fees=cur.fees, refunds=cur.refunds,
                bridge={"Sales": cur.sales - prev.sales, "Promotions & coupons": -(cur.promotions - prev.promotions),
                        "Refunds": -(cur.refunds - prev.refunds), "Referral & FBA fees": -(cur.selling_fees - prev.selling_fees),
                        "Storage & aged-inventory fees": -(cur.storage - prev.storage), "Inbound & other fees": -(cur.other_fees - prev.other_fees),
                        "Product cost (COGS)": -(cur.cogs - prev.cogs), "Advertising": -(cur.ads - prev.ads)})


def template_brief(h: dict, alerts: pd.DataFrame, fc: pd.DataFrame) -> str:
    n = alerts.severity.value_counts()
    lines = [f"# Weekly Business Brief: {h['client']}", f"_Data through {h['as_of']}. Synthetic data for demonstration._", "",
             "## Last 30 days at a glance",
             f"- Sales **{money(h['sales'])}** ({'+' if h['sales_chg'] >= 0 else ''}{pct(h['sales_chg'])} vs prior 30 days), "
             f"net profit **{money(h['profit'])}** ({pct(h['margin'])} margin, {'+' if h['profit_chg'] >= 0 else ''}{pct(h['profit_chg'])}).",
             f"- {h['units']:,} units sold; Amazon fees {money(h['fees'])}; refunds {money(h['refunds'])}; TACOS {pct(h['tacos'])}.",
             f"- Next 30 days forecast: **{money(fc.revenue_30d.sum())}** sales, **{money(fc.net_profit_30d.sum())}** net profit, "
             f"{money(fc.ad_spend_30d.sum())} ad spend.",
             f"- Alerts: 🔴 {n.get('RED', 0)} need action · 🟡 {n.get('YELLOW', 0)} to watch · 🟢 {n.get('GREEN', 0)} opportunities.", "",
             "## Why profit changed (last 30 days vs prior 30 days)",
             "| Driver | Effect on profit |", "|---|---:|"]
    for k, v in sorted(h["bridge"].items(), key=lambda kv: -abs(kv[1])):
        lines.append(f"| {k} | {'+' if v >= 0 else '-'}{money(abs(v))} |")
    lines += [f"| **Net profit change** | **{'+' if sum(h['bridge'].values()) >= 0 else '-'}{money(abs(sum(h['bridge'].values())))}** |", "",
             "## What to do this week (highest priority first)"]
    icon = {"RED": "🔴", "YELLOW": "🟡", "GREEN": "🟢"}
    for _, a in alerts.head(10).iterrows():
        lines += [f"{a['rank']}. {icon[a.severity]} **{a.category} · {a.entity}** ({a.sku})",
                  f"   - Problem: {a.problem}", f"   - Cause: {a.cause}", f"   - Action: {a.action}",
                  f"   - Est. monthly impact: {money(abs(a.est_monthly_impact_usd))}"]
    losing = alerts[(alerts.category == "Profitability") & (alerts.severity == "RED")]
    lines += ["", "## Answers to the questions a seller asks",
              f"- **Which products lose money?** " + (", ".join(f"{e} ({s})" for e, s in zip(losing.entity, losing.sku)) or "None this period."),
              f"- **Where am I wasting money?** " + "; ".join(alerts[alerts.category == "Advertising"].query("severity=='RED'").problem.head(3)) ,
              f"- **What opportunities am I missing?** " + "; ".join(alerts[alerts.severity == "GREEN"].problem.head(3))]
    return "\n".join(lines) + "\n"


def llm_brief(h: dict, alerts: pd.DataFrame, fc: pd.DataFrame) -> str | None:
    """Ask Claude to write the brief from the alert data. Returns None on any failure."""
    try:
        import anthropic
    except ImportError:
        return None
    payload = dict(headline=h, forecast_30d=dict(sales=fc.revenue_30d.sum(), profit=fc.net_profit_30d.sum(), ad_spend=fc.ad_spend_30d.sum()),
                   alerts=alerts.head(25).drop(columns=["priority_score"]).to_dict(orient="records"))
    system = ("You are a senior Amazon marketplace business analyst writing a weekly brief for a seller. Use only the numbers in the "
              "JSON you are given; never invent figures. Lead with what changed and why, then the five most important actions with "
              "Red/Yellow/Green labels, each with problem, cause and action. Plain English, under 450 words, Markdown.")
    try:
        client = anthropic.Anthropic()
        resp = client.beta.messages.create(
            model="claude-opus-5-5", max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            output_config={"effort": "medium"},
            system=system,
            messages=[{"role": "user", "content": "Write this week's brief from this data:\n" + json.dumps(payload, default=str)}],
        )
    except Exception as exc:  # no credentials, network, etc. -> fall back to template
        print(f"  LLM brief skipped: {type(exc).__name__}")
        return None
    if resp.stop_reason == "refusal":
        return None
    return "".join(b.text for b in resp.content if b.type == "text")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true", help="write the brief with Claude (needs API credentials)")
    args = ap.parse_args()
    con = sqlite3.connect(DB)
    OUT.mkdir(exist_ok=True)
    all_alerts = []
    for cid in q(con, "SELECT client_id FROM dim_client").client_id:
        ab = AlertBook(cid)
        for rule in (profitability_rules, advertising_rules, inventory_rules, listing_rules, competitor_rules, returns_rules, sales_trend_rules):
            rule(con, cid, ab)
        alerts = ab.frame()
        all_alerts.append(alerts)
        fc = q(con, "SELECT * FROM forecast_summary WHERE client_id=:c", c=cid)
        h = headline(con, cid)
        brief = (llm_brief(h, alerts, fc) if args.llm else None) or template_brief(h, alerts, fc)
        (OUT / f"{cid}_weekly_brief.md").write_text(brief)
        alerts.to_csv(MARTS / cid / "ai_alerts.csv", index=False)
        alerts.to_json(OUT / f"{cid}_alerts.json", orient="records", indent=2)
        print(f"{cid}: {len(alerts)} alerts  " + "  ".join(f"{k}={v}" for k, v in alerts.severity.value_counts().items()))
    pd.concat(all_alerts).to_sql("ai_alerts", con, if_exists="replace", index=False)
    con.commit()


if __name__ == "__main__":
    main()
