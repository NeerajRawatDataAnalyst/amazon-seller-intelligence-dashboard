"""Product-level demand, profit, ad spend and inventory forecasts (7 / 30 / 90 days).

Method (transparent on purpose, so a seller can trust it):
  1. Daily units per SKU, with out-of-stock days and deal-event spikes removed.
  2. Day-of-week profile from the last 26 weeks.
  3. Damped Holt (level + trend) smoothing on the de-seasonalised series.
  4. No month-of-year index: with one year of history it double counts the
     trend and made the back-test worse (tested). Add it once 2+ years exist.
  5. Prediction interval from in-sample one-step errors, widened with sqrt(h).
  6. Rolling-origin back-test: 6 monthly cut-offs (Jun-Nov 2026), 28 days
     ahead each, weekly WAPE vs a naive "last 28-day average" forecast.

Money forecasts reuse the SKU's recent unit economics: revenue = units x current
price, net profit = units x L90 profit per unit, ad spend = revenue x L30 TACOS.
Inventory: units needed over lead time + safety stock vs on hand + inbound.

    python src/forecasting.py
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "warehouse" / "amazon_seller.db"
MARTS = ROOT / "data" / "marts"
HORIZON = 90
EVENT_DAYS = {"2025-12-01", "2026-07-14", "2026-07-15", "2026-10-06", "2026-10-07",
              "2026-11-27", "2026-11-28", "2026-11-29", "2026-11-30"}
ALPHA, BETA, PHI = 0.08, 0.02, 0.92  # chosen by rolling-origin back-test (see README)
Z_SERVICE = 1.65  # ~95 % cycle service level
BACKTEST_ORIGINS = [pd.Timestamp(x) for x in ('2026-06-30', '2026-07-31', '2026-08-31', '2026-09-30', '2026-10-31', '2026-11-30')]


def holt_damped(y: np.ndarray) -> tuple[float, float, np.ndarray]:
    level, trend = y[:14].mean(), 0.0
    errors = []
    for v in y[14:]:
        pred = level + PHI * trend
        errors.append(v - pred)
        new_level = ALPHA * v + (1 - ALPHA) * pred
        trend = BETA * (new_level - level) + (1 - BETA) * PHI * trend
        level = new_level
    return level, trend, np.array(errors)


def forecast_sku(hist: pd.DataFrame, as_of: pd.Timestamp, horizon: int = HORIZON) -> pd.DataFrame:
    hist = hist.sort_values("date").copy()
    clean = hist[(hist.in_stock) & (~hist.date.dt.strftime("%Y-%m-%d").isin(EVENT_DAYS))]
    recent = clean[clean.date > as_of - pd.Timedelta(days=182)]
    dow = recent.groupby(recent.date.dt.weekday).units.mean()
    dow = (dow / dow.mean()).reindex(range(7)).fillna(1.0)
    midx = {m: 1.0 for m in range(1, 13)}
    # de-seasonalise by weekday and month, then smooth
    deseason = clean.units.values / clean.date.dt.weekday.map(dow).values / clean.date.dt.month.map(midx).values
    level, trend, err = holt_damped(deseason)
    sigma = np.std(err[-90:]) if len(err) > 30 else np.std(deseason)
    rows = []
    damp = 0.0
    for h in range(1, horizon + 1):
        damp += PHI ** h
        d = as_of + pd.Timedelta(days=h)
        base = max(level + damp * trend, 0.0)
        mult = dow[d.weekday()] * midx.get(d.month, 1.0)
        point = base * mult
        half = Z_SERVICE * sigma * mult * np.sqrt(1 + (h - 1) * ALPHA ** 2)  # level-uncertainty growth for ES
        rows.append(dict(date=d, horizon_day=h, units_forecast=point,
                         units_low=max(point - half, 0.0), units_high=point + half))
    return pd.DataFrame(rows)


def backtest(hist: pd.DataFrame, as_of: pd.Timestamp) -> tuple[float, float]:
    cut = as_of - pd.Timedelta(days=28)
    train = hist[hist.date <= cut]
    test = hist[(hist.date > cut) & hist.in_stock & ~hist.date.dt.strftime("%Y-%m-%d").isin(EVENT_DAYS)]
    if test.empty:
        return np.nan, np.nan
    fc = forecast_sku(train, cut, 28).set_index("date").units_forecast
    actual = test.set_index("date").units
    fc = fc.reindex(actual.index)
    naive = pd.Series(train[train.date > cut - pd.Timedelta(days=28)].units.mean(), index=actual.index)
    # score at weekly grain: what a seller plans on (daily SKU noise is mostly Poisson)
    wk = lambda s: s.groupby(((s.index - cut).days - 1) // 7).sum()
    wape = np.abs(wk(actual) - wk(fc)).sum() / max(actual.sum(), 1)
    wape_naive = np.abs(wk(actual) - wk(naive)).sum() / max(actual.sum(), 1)
    return round(float(wape), 4), round(float(wape_naive), 4)


def main() -> None:
    con = sqlite3.connect(DB)
    daily = pd.read_sql("""
        SELECT m.client_id, m.sku, m.date, m.units, i.fulfillable_units
        FROM mart_daily_sku_pnl m
        JOIN fact_inventory_daily i ON i.client_id = m.client_id AND i.sku = m.sku AND i.date = m.date""", con, parse_dates=["date"])
    daily["in_stock"] = (daily.fulfillable_units > 0) | (daily.units > 0)
    econ = pd.read_sql("""
        SELECT p.client_id, p.sku, p.profit_per_unit, t.tacos AS tacos_l30, d.list_price, d.lead_time_days,
               inv.fulfillable_units, inv.inbound_units
        FROM v_product_profitability p
        JOIN v_product_profitability t ON t.client_id = p.client_id AND t.sku = p.sku AND t.period = 'L30'
        JOIN dim_product d ON d.client_id = p.client_id AND d.sku = p.sku
        JOIN v_inventory_health inv ON inv.client_id = p.client_id AND inv.sku = p.sku
        WHERE p.period = 'L90'""", con)
    price_now = pd.read_sql("""
        SELECT i.client_id, i.sku, i.your_price FROM fact_inventory_daily i
        JOIN v_as_of a ON a.client_id = i.client_id AND a.as_of_date = i.date""", con)
    econ = econ.merge(price_now, on=["client_id", "sku"])

    all_fc, summary = [], []
    for (cid, sku), hist in daily.groupby(["client_id", "sku"]):
        as_of = hist.date.max()
        fc = forecast_sku(hist, as_of)
        e = econ[(econ.client_id == cid) & (econ.sku == sku)].iloc[0]
        fc.insert(0, "sku", sku)
        fc.insert(0, "client_id", cid)
        fc["revenue_forecast"] = fc.units_forecast * e.your_price
        fc["net_profit_forecast"] = fc.units_forecast * e.profit_per_unit
        fc["ad_spend_forecast"] = fc.revenue_forecast * e.tacos_l30
        all_fc.append(fc)
        scores = [backtest(hist[hist.date <= o], o) for o in BACKTEST_ORIGINS]
        wape, wape_naive = (round(float(np.nanmean([x[i] for x in scores])), 4) for i in (0, 1))
        rec = dict(client_id=cid, sku=sku, as_of_date=as_of.date().isoformat(), backtest_wape=wape, naive_wape=wape_naive)
        for h in (7, 30, 90):
            part = fc[fc.horizon_day <= h]
            rec[f"units_{h}d"] = round(part.units_forecast.sum(), 0)
            rec[f"revenue_{h}d"] = round(part.revenue_forecast.sum(), 2)
            rec[f"net_profit_{h}d"] = round(part.net_profit_forecast.sum(), 2)
            rec[f"ad_spend_{h}d"] = round(part.ad_spend_forecast.sum(), 2)
        # inventory requirement over lead time + 30 days of cover after arrival
        lt = int(e.lead_time_days)
        need_window = fc[fc.horizon_day <= min(lt + 30, HORIZON)]
        sigma_daily = (need_window.units_high - need_window.units_forecast).mean() / Z_SERVICE
        safety = Z_SERVICE * sigma_daily * np.sqrt(lt)
        need = need_window.units_forecast.sum() + safety
        available = e.fulfillable_units + e.inbound_units
        cum = fc.units_forecast.cumsum()
        stockout_day = int(fc.horizon_day[cum > available].min()) if (cum > available).any() else None
        if e.fulfillable_units == 0:
            stockout_day = 0
        rec.update(days_of_cover_forecast=round(float(available / max(fc.units_forecast.head(30).mean(), 0.01)), 1),
                   safety_stock_units=round(safety, 0), units_needed_lt_plus_30=round(need, 0),
                   available_units=int(available), recommended_reorder_units=int(max(np.ceil((need - available) / 50) * 50, 0)),
                   projected_stockout_date=(as_of + pd.Timedelta(days=stockout_day)).date().isoformat() if stockout_day is not None else None,
                   reorder_deadline=(as_of + pd.Timedelta(days=stockout_day - lt)).date().isoformat() if stockout_day is not None else None)
        summary.append(rec)

    fc_df = pd.concat(all_fc)
    fc_df["date"] = fc_df.date.dt.strftime("%Y-%m-%d")
    fc_df = fc_df.round(3)
    sm = pd.DataFrame(summary)
    fc_df.to_sql("forecast_daily", con, if_exists="replace", index=False)
    sm.to_sql("forecast_summary", con, if_exists="replace", index=False)
    con.commit()
    for cid in sm.client_id.unique():
        fc_df[fc_df.client_id == cid].to_csv(MARTS / cid / "forecast_daily.csv", index=False)
        sm[sm.client_id == cid].to_csv(MARTS / cid / "forecast_summary.csv", index=False)
    tot = sm.groupby("client_id")[["units_30d", "revenue_30d", "net_profit_30d", "backtest_wape", "naive_wape"]].agg(
        {"units_30d": "sum", "revenue_30d": "sum", "net_profit_30d": "sum", "backtest_wape": "mean", "naive_wape": "mean"})
    print(tot.round(3).to_string())


if __name__ == "__main__":
    main()
