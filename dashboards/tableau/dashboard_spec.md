# Tableau dashboard spec · Client A

Ten dashboards, fixed size 1600 x 1000, a navigation row of buttons (Tableau navigation objects) under the title,
and one global filter row (Period parameter, Category, SKU). Preview images: `dashboard-screenshots/client_a_01..10_*.png`.
The tool-neutral page list is in [`../platform_spec.md`](../platform_spec.md); this file is the Tableau build detail.

## 01 · Executive Command Center

| Sheet | Marks | Detail |
|---|---|---|
| KPI tiles (6) | Text | Revenue, Net Profit, Orders, TACOS, Net Margin, Recoverable Profit (`action_plan`); vs-prior delta with ▲/▼ shape |
| AI Executive Summary | Text | `executive_summary.csv` rows ordered by `layer`, `line_no`; layer names as bold headers |
| Top risks / Top opportunities | Text table | `action_plan` filtered `severity = RED` / `GREEN`, top 4 by `weighted_impact`; status shape + label |
| Monthly revenue / Monthly net profit | Bar | two separate sheets (no dual axis) |
| Profit waterfall | Gantt bar | Sales → promos & refunds → Amazon fees → COGS → ads → Net profit |

## 02 · AI Business Analyst

| Sheet | Marks | Detail |
|---|---|---|
| Status tiles | Text | Red / Yellow / Green counts, recoverable profit, actions due in 7 days |
| What changed and why | Text | `kpi_explained` filtered by the `p_KPI` parameter (ACOS default): headline, reasons, actions, expected saving |
| Four AI layers | Text | `action_plan` priority 1 (or the row clicked in the table): descriptive, diagnostic, prescriptive, predictive |
| Ranked action plan | Text table | priority, Severity Label, action_short, sku, expected_monthly_impact, difficulty, owner, confidence, due_date; sort by `weighted_impact` desc; filter action → Four AI layers sheet |

## 03 · Profitability Analytics

| Sheet | Marks | Detail |
|---|---|---|
| Profit by product | Bar (horizontal) | `product_profitability` L90, diverging colour, margin label |
| Cost per $1 of sales | Stacked bar (100%) | `fee_breakdown_l90` pivoted (Measure Names): each cost ÷ gross sales, Net Profit last |
| Unit economics | Text table | `break_even`: price, break-even price, `Price Headroom %`, COGS / FBA / ads per unit, refund %, return cost |

## 04 · PPC Control Tower

| Sheet | Marks | Detail |
|---|---|---|
| Ad KPI tiles (9) | Text | Spend, Ad sales, ACOS, ROAS, TACOS, CPC, CTR, CVR, Wasted spend |
| Campaign ACOS vs break-even | Bar + reference line | colour = `ACOS Status` |
| Placement ACOS | Side-by-side bar | `placement_performance_l28`: campaign type x placement |
| Keyword / target | Text table | `keyword_performance_l30` with Suggested Bid Change % |
| Negative list / Harvest list | Text table | `search_term_analysis_l90` by `recommendation` |

Hierarchy: campaign_name > ad_group > keyword_text > customer_search_term (drill-down on the campaign sheet).

## 05 · SEO & Listing Optimization

| Sheet | Marks | Detail |
|---|---|---|
| Listing score | Bar | status colour at 60 / 75 with label |
| Rank movers | Text table | `keyword_rank_trend` sorted by `rank_change` desc |
| Keyword gap & index | Text table | `missing_keywords` with `is_indexed` flag |
| AI suggestions | Text | `listing_suggestions` for the selected SKU: title now / suggested, bullets, description, images |

## 06 · Competitor Intelligence

| Sheet | Marks | Detail |
|---|---|---|
| Price ladder | Circle + line | `competitor_benchmark`: competitor prices (circles) and our price (diamond) per SKU |
| Rating comparison / Review growth | Bar | `competitor_actions`: ours vs rival average |
| Keyword share | Bar | `keyword_share_weekly` latest week |
| AI recommendations | Text table | `competitor_actions.recommendations` |

## 07 · Forecast & Inventory

| Sheet | Marks | Detail |
|---|---|---|
| Demand forecast | Line + band | actuals + `forecast_daily` with `units_low`..`units_high` area |
| Replenishment forecast | Line | `inventory_projection`: projected_on_hand (dashed) and projected_on_hand_with_po (solid) |
| PO planning | Text table | `po_plan`: PO units, PO cost, order by (red when overdue), stock-out date, stock-out and overstock cost risk |

## 08 · Product Lifecycle

| Sheet | Marks | Detail |
|---|---|---|
| Stage tiles | Text | count of SKUs per stage |
| Share of sales | Area (small multiples) | `lifecycle_weekly`, 4-week moving average, colour = stage |
| Stage table | Text table | `lifecycle`: stage, age, rationale, playbook |

## 09 · Customer & Returns

| Sheet | Marks | Detail |
|---|---|---|
| Return reasons | Stacked bar | `returns_by_reason_l90`, top 5 SKUs |
| Refund trend | Line | `refund_trend_monthly`: account vs worst SKU |
| Review trend | Line | `review_trend_monthly`: share of 1-2 star reviews, flagged SKUs vs rest |
| Damaging products | Text table | `customer_returns` sorted by return cost |

## 10 · Scenario Planning

| Sheet | Marks | Detail |
|---|---|---|
| Scenario bars | Bar | `scenarios.profit_change` by scenario (diverging) |
| Price x budget grid | Highlight table | `scenario_grid`: rows price_change, columns ppc_budget_change, colour = profit_change (diverging) |
| Live what-if | Text | parameters `p_Price Change`, `p_PPC Budget Change` drive `Scenario Profit` (see calculated_fields.md) |
| SKU table | Text table | `scenarios_sku` for the scenario picked in `p_Scenario` vs baseline |

**Accessibility:** every status colour is paired with a text label or symbol; a table view sits beside each chart.
