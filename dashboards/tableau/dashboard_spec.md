# Tableau dashboard spec · Client A

Four dashboards, fixed size 1600 × 1000, one global filter row (Period parameter, Category, SKU) at the top.
Preview images: `dashboard-screenshots/client_a_01..04_*.png`.

## 1 · Executive Overview

| Sheet | Marks | Rows / Columns | Notes |
|---|---|---|---|
| KPI tiles (6) | Text | — | Total sales, Net Profit, Net Margin %, Units, TACOS, count of Red alerts. Δ vs prior period with ▲/▼ shape. |
| Monthly Sales | Bar | `MONTH(date)` / `SUM(gross_sales)` | Single colour `#257de0`. |
| Monthly Net Profit | Bar | `MONTH(date)` / `Net Profit` | Colour by `Profit Colour`. Separate chart (no dual axis). |
| Profit by Product | Bar (horizontal) | `sku` sorted by `Net Profit` / `Net Profit` | Diverging colour, label = Net Margin %. Click → filters all sheets (action). |
| Profit Waterfall | Gantt bar | Measure Names / running total | Sales → promos & refunds → Amazon fees → COGS → ads → Net profit. |

**Actions:** product bar → filter dashboard 3 and 4; tooltip on every bar shows units, net sales, fees, ads.

## 2 · PPC & Advertising

| Sheet | Marks | Detail |
|---|---|---|
| Ad KPI tiles (8) | Text | Spend, Ad sales, ACOS, ROAS, TACOS, CPC, CTR, CVR |
| ACOS vs Break-even | Bar + reference line per cell | `campaign_name` / `ACOS`; reference line = `breakeven_acos`; colour = `ACOS Status` |
| ACOS & TACOS trend | Line (Measure Values) | `tacos_monthly.csv`, both measures share one % axis |
| Wasted Spend by Product | Bar | `Wasted Spend` by `sku` |
| Negative keyword candidates | Text table | filter `recommendation = 'Add as negative exact'`, sort by spend |
| Harvest candidates | Text table | filter `recommendation = 'Harvest to exact campaign'` |
| Keyword drill-down | Text table | `keyword_performance_l30.csv`: impressions, clicks, CTR, CPC, CVR, ACOS, Suggested Bid Change % |

**Actions:** campaign bar → filters keyword and search-term tables.

## 3 · Forecast & Inventory

| Sheet | Marks | Detail |
|---|---|---|
| Forecast KPI tiles | Text | Next 7 / 30 / 90 day sales, 30-day profit, ad spend, back-test WAPE |
| Actual + Forecast | Line + band | union of `daily_sku_pnl` units and `forecast_daily`; band = `units_low`..`units_high` (area) |
| Days of Cover | Bar | `inventory_health`; reference line at `p_Lead Time Days`; colour = Stock Status Colour + label |
| Reorder plan | Text table | `forecast_summary`: units 7/30/90d, recommended reorder units, projected stock-out, reorder deadline |
| Declining products | Bar | `sales_change_drivers.revenue_vs_account_pct` (diverging) with sessions / conversion breakdown in tooltip |

## 4 · AI Business Analyst

| Sheet | Marks | Detail |
|---|---|---|
| Alert counts | Text tiles | Red / Yellow / Green counts + monthly profit at stake |
| Alerts by area | Stacked bar | `category` × `severity` (status colours, legend shown) |
| Action list | Text table | `ai_alerts` sorted by `rank`: Severity Label, category, SKU, problem, cause, action, est. monthly impact |
| Listing quality | Bar | `listing_quality.listing_score` with tooltip of title length, images, A+ and keyword coverage |
| Missing keywords | Text table | `missing_keywords.csv` with search volume |

**Accessibility:** every status colour is paired with a text label or symbol; a table view sits beside each chart.
