"""Data-quality, reconciliation and business-logic checks for the whole pipeline.

    python tests/run_checks.py        (after python run_pipeline.py)

Each check prints PASS/FAIL; the script exits non-zero if any check fails, so it
can gate a CI run or a nightly refresh before dashboards are updated.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
con = sqlite3.connect(ROOT / "warehouse" / "amazon_seller.db")
q = lambda sql: pd.read_sql(sql, con)
results: list[tuple[str, bool, str]] = []


def check(name):
    def deco(fn):
        try:
            ok, detail = fn()
        except Exception as exc:  # a crashing check is a failing check
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        results.append((name, bool(ok), detail))
        return fn
    return deco


RAW_FILES = ["products", "listings", "keyword_universe", "orders", "settlement", "returns", "fba_inventory_daily",
             "fba_inbound_shipments", "sales_traffic_daily", "ads_campaigns", "ads_ad_groups", "ads_targets",
             "ads_keyword_daily", "ads_search_terms_weekly", "keyword_ranks_weekly", "competitor_prices_weekly",
             "ads_placement_weekly", "reviews_weekly", "negative_reviews"]


@check("Raw: all 19 report files exist for both sellers")
def _():
    missing = [f"{c}/{f}" for c in ("client_a", "client_b") for f in RAW_FILES if not (ROOT / "data/raw" / c / f"{f}.csv").exists()]
    return not missing, f"missing={missing}" if missing else "32 files"


@check("Raw: orders carry no buyer personal data columns")
def _():
    cols = set(q("SELECT * FROM stg_orders LIMIT 1").columns)
    bad = cols & {"buyer_email", "buyer_name", "buyer_phone", "ship_address_1", "recipient_name"}
    return not bad, f"columns={sorted(cols)}"


@check("Volume: each seller has 30k+ orders and 365 days")
def _():
    d = q("SELECT client_id, COUNT(*) n, COUNT(DISTINCT order_date) days FROM fact_order_line GROUP BY 1")
    return (d.n > 30000).all() and (d.days == 365).all(), d.to_dict("records")


@check("Reconcile: settlement principal = shipped order value (±0.5%)")
def _():
    d = q("""SELECT o.client_id, o.v orders, s.v settled FROM
             (SELECT client_id, SUM(gross_sales) v FROM fact_order_line WHERE order_status='Shipped' GROUP BY 1) o
             JOIN (SELECT client_id, SUM(amount) v FROM fact_settlement WHERE fee_category='gross_sales' GROUP BY 1) s USING (client_id)""")
    gap = (d.settled / d.orders - 1).abs().max()
    return gap < 0.005, f"max gap {gap:.4%}"


@check("Reconcile: mart ad spend = ads fact spend")
def _():
    a = q("SELECT SUM(ad_spend) v FROM mart_daily_sku_pnl").v[0]
    b = q("SELECT SUM(spend) v FROM fact_ads_target_daily").v[0]
    return abs(a - b) < 1, f"{a:,.2f} vs {b:,.2f}"


@check("Reconcile: net profit = net sales - fees - COGS - ads on every row")
def _():
    d = q("SELECT MAX(ABS(net_sales - amazon_fees - cogs - ad_spend - net_profit)) e FROM mart_daily_sku_pnl").e[0]
    return d < 0.05, f"max error {d:.4f}"


@check("Grain: daily SKU P&L is complete (20 SKUs x 365 days, no duplicates)")
def _():
    d = q("SELECT COUNT(*) n, COUNT(DISTINCT client_id||sku||date) k FROM mart_daily_sku_pnl")
    return d.n[0] == d.k[0] == 20 * 365, d.to_dict("records")


@check("Sanity: no negative inventory, units or spend")
def _():
    d = q("""SELECT (SELECT COUNT(*) FROM fact_inventory_daily WHERE fulfillable_units < 0)
                  + (SELECT COUNT(*) FROM mart_daily_sku_pnl WHERE units < 0 OR ad_spend < 0) bad""")
    return d.bad[0] == 0, f"bad rows={d.bad[0]}"


@check("Sanity: ad-attributed orders never exceed total orders per SKU")
def _():
    d = q("SELECT client_id, sku, SUM(ad_orders) a, SUM(orders) o FROM mart_daily_sku_pnl GROUP BY 1, 2 HAVING a > o")
    return d.empty, f"{len(d)} SKUs over"


@check("KPI: ACOS / ROAS in view match a recomputation from the fact")
def _():
    v = q("SELECT client_id, campaign_id, acos, roas FROM v_campaign_performance WHERE period='L365'").set_index(["client_id", "campaign_id"])
    f = q("SELECT client_id, campaign_id, SUM(spend)/SUM(ad_sales) acos, SUM(ad_sales)/SUM(spend) roas FROM fact_ads_target_daily GROUP BY 1, 2").set_index(["client_id", "campaign_id"])
    j = v.join(f, rsuffix="_f")
    return ((j.acos - j.acos_f).abs() < 1e-3).all() and ((j.roas - j.roas_f).abs() < 0.01).all(), f"{len(j)} campaigns"


@check("KPI: keyword coverage and listing score within bounds")
def _():
    d = q("SELECT MIN(keyword_coverage) a, MAX(keyword_coverage) b, MIN(listing_score) c, MAX(listing_score) e FROM v_listing_quality")
    return d.a[0] >= 0 and d.b[0] <= 1 and d.c[0] >= 0 and d.e[0] <= 100, d.to_dict("records")


@check("Forecast: 90 days for every SKU, no negative values")
def _():
    d = q("SELECT COUNT(*) n, MIN(units_low) lo, MIN(units_forecast) u FROM forecast_daily")
    return d.n[0] == 20 * 90 and d.lo[0] >= 0 and d.u[0] >= 0, d.to_dict("records")


@check("Forecast: rolling back-test beats the naive baseline for each seller")
def _():
    d = q("SELECT client_id, AVG(backtest_wape) m, AVG(naive_wape) n FROM forecast_summary GROUP BY 1")
    return (d.m < d.n).all(), d.round(3).to_dict("records")


def alert(sku, category, severity=("RED",)):
    sev = ",".join(f"'{s}'" for s in severity)
    return q(f"SELECT COUNT(*) n FROM ai_alerts WHERE sku='{sku}' AND category='{category}' AND severity IN ({sev})").n[0] > 0


@check("Analyst: flags the money-losing products (RED Profitability)")
def _():
    hits = {s: alert(s, "Profitability") for s in ("NP-BM-2PK", "LM-PB-360")}
    return all(hits.values()), hits


@check("Analyst: flags the out-of-stock and stock-out-risk products (RED Inventory)")
def _():
    hits = {s: alert(s, "Inventory") for s in ("LM-HR-01", "NP-FS-10")}
    return all(hits.values()), hits


@check("Analyst: flags overstock / aged inventory")
def _():
    hits = {s: alert(s, "Inventory", ("YELLOW", "RED")) for s in ("NP-HK-01", "LM-GB-01")}
    return all(hits.values()), hits


@check("Analyst: flags high return rates with the root cause")
def _():
    hits = {s: alert(s, "Returns") for s in ("NP-WB-32", "LM-NH-M")}
    cause = q("SELECT cause FROM ai_alerts WHERE sku='LM-NH-M' AND category='Returns'").cause[0]
    return all(hits.values()) and "small" in cause.lower(), hits


@check("Analyst: biggest wasted spend for Client B is the cat fountain")
def _():
    top = q("""SELECT sku FROM v_search_term_analysis WHERE client_id='client_b' AND is_wasted_spend=1
               GROUP BY sku ORDER BY SUM(spend) DESC LIMIT 1""").sku[0]
    return top == "LM-CF-2L" and alert("LM-CF-2L", "Advertising"), top


@check("Analyst: weakest listings score lowest and are flagged")
def _():
    low = set(q("SELECT sku FROM v_listing_quality ORDER BY listing_score LIMIT 4").sku)
    hits = {s: alert(s, "Listing & SEO") for s in ("NP-KS-01", "LM-SF-01")}
    return {"NP-KS-01", "LM-SF-01"} <= low and all(hits.values()), {"lowest": sorted(low), **hits}


@check("Analyst: price-undercut products flagged as declining and as competition risk")
def _():
    hits = {f"{s} {c}": alert(s, c) for s in ("NP-GP-SS", "LM-NG-01") for c in ("Sales trend", "Competition")}
    return all(hits.values()), hits


@check("Analyst: every alert has problem, cause and action text")
def _():
    d = q("SELECT COUNT(*) n FROM ai_alerts WHERE COALESCE(problem,'')='' OR COALESCE(cause,'')='' OR COALESCE(action,'')=''")
    return d.n[0] == 0, f"{q('SELECT COUNT(*) n FROM ai_alerts').n[0]} alerts"


@check("Reconcile: placement report sums to the targeting report (spend and sales)")
def _():
    d = q("""SELECT (SELECT ROUND(SUM(spend), 2) FROM fact_ads_placement_weekly) p_sp, (SELECT ROUND(SUM(spend), 2) FROM fact_ads_target_daily) t_sp,
                    (SELECT ROUND(SUM(ad_sales), 2) FROM fact_ads_placement_weekly) p_s, (SELECT ROUND(SUM(ad_sales), 2) FROM fact_ads_target_daily) t_s""").iloc[0]
    return abs(d.p_sp - d.t_sp) < 1 and abs(d.p_s - d.t_s) < 1, d.to_dict()


@check("Action engine: every action has impact, difficulty, owner, confidence and due date; ranks follow impact x confidence")
def _():
    a = q("SELECT * FROM ai_action_plan ORDER BY client_id, priority")
    complete = a[["expected_monthly_impact", "difficulty", "owner", "confidence", "due_date", "predictive"]].notna().all().all()
    ordered = all((g.weighted_impact.diff().dropna() <= 1e-9).all() for _, g in a.groupby("client_id"))
    bounds = a.confidence.between(0, 1).all()
    return complete and ordered and bounds, f"{len(a)} actions"


@check("Root cause: price-undercut SKUs blamed on competitor price, the out-of-stock SKU on inventory")
def _():
    r = q("SELECT sku, sales_root_causes FROM ai_root_cause").set_index("sku").sales_root_causes
    hits = {"LM-NG-01": "Competitor price" in r["LM-NG-01"], "LM-HR-01": "Inventory shortage" in r["LM-HR-01"]}
    return all(hits.values()), hits


@check("Lifecycle: every SKU gets one stage; the undercut SKUs are Declining")
def _():
    l = q("SELECT sku, stage FROM ai_lifecycle").set_index("sku").stage
    return len(l) == 20 and l["NP-GP-SS"] == "Declining" and l["LM-NG-01"] == "Declining", l.value_counts().to_dict()


@check("Scenarios: baseline equals the forecast, grid centre is zero change")
def _():
    b = q("SELECT s.client_id, s.net_profit_30d a, (SELECT SUM(net_profit_30d) FROM forecast_summary f WHERE f.client_id=s.client_id) b FROM ai_scenarios s WHERE scenario LIKE 'Baseline%'")
    g = q("SELECT MAX(ABS(profit_change)) m FROM ai_scenario_grid WHERE price_change=0 AND ppc_budget_change=0").m[0]
    return (abs(b.a - b.b) < 1).all() and g < 0.01, {"baseline_ok": bool((abs(b.a - b.b) < 1).all()), "grid_centre": g}


@check("Outputs: 41 BI marts per seller and 10 dashboard pages per seller")
def _():
    m = {c: len(list((ROOT / "data/marts" / c).glob("*.csv"))) for c in ("client_a", "client_b")}
    s = len(list((ROOT / "dashboard-screenshots").glob("client_*.png")))
    return all(v == 41 for v in m.values()) and s == 20, {**m, "screenshots": s}


if __name__ == "__main__":
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}  ({detail})")
    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed}/{len(results)} checks passed")
    sys.exit(0 if passed == len(results) else 1)
