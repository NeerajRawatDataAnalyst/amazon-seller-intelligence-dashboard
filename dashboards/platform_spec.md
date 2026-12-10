# Ten-page platform spec (both BI tools)

The same ten pages are built in Tableau for Client A and Power BI for Client B. Every visual reads a CSV in
`data/marts/<client>/` (refreshed by `python run_pipeline.py`); the tool only does layout, filters and formatting,
so the logic stays in SQL and Python and is identical in both tools.

Canvas 1600 x 1000. A page navigator row sits under the header on every page; global filters (Category, SKU,
Period) sit in one row above the charts. Status colours (Red / Yellow / Green) always carry a text label.

| # | Page | Visuals | Mart files |
|---|---|---|---|
| 01 | Executive Command Center | 6 KPI cards (Revenue, Net profit, Orders, TACOS, Net margin, Recoverable profit) with vs-prior deltas; **AI Executive Summary** text card (what happened / why / what will happen / what it is worth / priority 1-3); Top risks list; Top opportunities list; monthly revenue; monthly net profit; profit waterfall | `daily_sku_pnl`, `pnl_monthly`, `executive_summary`, `action_plan` |
| 02 | AI Business Analyst | Status count cards; "What changed and why" card (KPI from / to, main reasons, actions, expected saving); Priority #1 card through the 4 AI layers; ranked action table (priority, status, action, SKU, impact, difficulty, owner, confidence, due date) with drill-through to the problem / cause / action text | `kpi_explained`, `action_plan`, `root_cause`, `ai_alerts` |
| 03 | Profitability Analytics | KPI cards; net profit by SKU (diverging, margin labels); 100% stacked bar of where each $1 of sales goes (COGS, referral, FBA, storage, refunds, promotions, other fees, ads, profit); unit economics table with break-even price, headroom, refund %, return cost | `product_profitability`, `fee_breakdown_l90`, `break_even` |
| 04 | PPC Control Tower | 9 ad KPI cards; campaign ACOS vs break-even; placement ACOS (Top of Search / Rest of Search / Product Pages) by campaign type; keyword / target table; search-term negative list; search-term harvest list. Hierarchy drill: campaign > ad group > target > search term | `campaign_performance`, `placement_performance_l28`, `keyword_performance_l30`, `search_term_analysis_l90`, `tacos_monthly` |
| 05 | SEO & Listing Optimization | KPI cards (avg listing score, keywords indexed, top-10 keywords, missing keywords); listing score bar; keyword rank movers; keyword gap with index status; AI suggestion cards (title, bullets, description, images) | `listing_quality`, `keyword_rank_trend`, `missing_keywords`, `keyword_share_weekly`, `listing_suggestions` |
| 06 | Competitor Intelligence | Price ladder (our price vs each rival); rating comparison; review growth 12 weeks; estimated keyword share; AI recommendation table (match price, improve images, add keywords, grow reviews, fix quality) | `competitor_benchmark`, `competitor_actions`, `keyword_share_weekly` |
| 07 | Forecast & Inventory | Forecast cards; demand forecast line with 90% band; replenishment forecast (projected on hand with and without the PO); PO planning table with order-by date, stock-out date, stock-out revenue risk, overstock cost risk | `forecast_daily`, `forecast_summary`, `po_plan`, `inventory_projection`, `inventory_health` |
| 08 | Product Lifecycle | Stage count cards; small multiples of share of account sales per SKU coloured by stage; stage table with rationale and playbook | `lifecycle`, `lifecycle_weekly` |
| 09 | Customer & Returns | KPI cards; return reasons (top 5 SKUs); refund rate trend vs account; share of 1-2 star reviews trend; table of products damaging profitability with negative review themes | `customer_returns`, `returns_by_reason_l90`, `refund_trend_monthly`, `review_trend_monthly` |
| 10 | Scenario Planning | Profit change by scenario; price x PPC budget profit grid (heat map); SKU table for the selected scenario; assumptions card. Live sliders: Power BI What-if parameters, Tableau parameters | `scenarios`, `scenarios_sku`, `scenario_grid` |

## Interactions

- Clicking a SKU anywhere filters every page (Tableau filter action / Power BI cross-filter + sync slicers).
- Right-click a SKU, **Product 360** drill-through: profit, ads, inventory, listing, competitors, returns and its
  actions on one page.
- Action table rows link to the evidence: the alert's SQL view, filtered to that SKU.
