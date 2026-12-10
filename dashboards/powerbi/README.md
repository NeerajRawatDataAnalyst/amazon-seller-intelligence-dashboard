# Client B · Lumora Pet Supplies · Power BI report

Client B runs on **Power BI**. The pipeline produces everything the report needs:

| File | Use in Power BI |
|---|---|
| `data/marts/client_b/*.csv` | Tables of the semantic model |
| [`power_query.m`](power_query.m) | Typed loads with a `MartsFolder` parameter (swap to a SQL source in production) |
| [`measures.dax`](measures.dax) | 65 DAX measures: P&L, time intelligence, ACOS/TACOS/ROAS, inventory, forecast, alerts |
| [`theme.json`](theme.json) | Report theme (colour palette, fonts, card style) |
| `../../dashboard-screenshots/client_b_*.png` | Target look for each report page |

> The `.pbix` itself is not committed: build it in Power BI Desktop from the files above (about 45 minutes),
> then save as `.pbip` if you want the model and report in Git as text. Published link: _add your Power BI link here_.

## Semantic model

```
                 Date (dim_date) ──┐
                                   │ 1:* date_key = date
 Product (dim_product) ──1:*── Daily SKU PnL ──── fact grain: sku × day
        │  sku                     
        ├──1:*── Campaign Performance (sku)       period column: L30 / L90 / L365 → slicer
        ├──1:*── Keyword Performance (sku)
        ├──1:*── Search Terms (sku)
        ├──1:1── Inventory Health (sku)
        ├──1:1── Forecast Summary (sku)
        ├──1:*── Forecast Daily (sku)  ── Date (inactive, use USERELATIONSHIP for the forecast line)
        └──1:*── AI Alerts (sku)
```

Single-direction filters from dimensions to facts. Mark `Date` as the date table. Hide raw numeric columns and
expose measures only. Optional row-level security for agencies managing several sellers: role filter on
`Product[brand]` or a `client_id` column.

## Report pages (match the preview images)

Ten pages, listed with their visuals and source tables in [`../platform_spec.md`](../platform_spec.md):
01 Executive Command Center, 02 AI Business Analyst, 03 Profitability Analytics, 04 PPC Control Tower,
05 SEO & Listing Optimization, 06 Competitor Intelligence, 07 Forecast & Inventory, 08 Product Lifecycle,
09 Customer & Returns, 10 Scenario Planning.

Power BI specifics:
- **Page navigator** (Insert → Buttons → Navigator → Page navigator) under the title on every page.
- **AI Executive Summary**: a table visual on `Executive Summary` with `layer` as group, or a Smart Narrative
  visual bound to the measures below. With a Copilot/Fabric capacity the narrative can also be generated in-report.
- **Ranked action plan**: table on `Action Plan` sorted by `[Weighted Impact]`; conditional icons on `severity`;
  drill-through to a **Product 360** page.
- **Scenario Planning**: Modeling → New parameter → Numeric range: `Price Change` (-0.10..0.10, step 0.01) and
  `PPC Budget Change` (-0.5..0.5, step 0.05). The measures `[Scenario Profit]` and `[Scenario vs Baseline]` react
  to the sliders; the precomputed grid (`scenario_grid`) feeds the matrix heat map.
- Extra tables to load: `summary_kpis`, `action_plan`, `executive_summary`, `kpi_explained`, `root_cause`, `lifecycle`,
  `lifecycle_weekly`, `po_plan`, `inventory_projection`, `scenarios`, `scenarios_sku`, `scenario_grid`,
  `fee_breakdown_l90`, `break_even`, `placement_performance_l28`, `competitor_benchmark`, `competitor_actions`,
  `keyword_share_weekly`, `listing_suggestions`, `customer_returns`, `review_trend_monthly`, `refund_trend_monthly`
  (same `fnLoadCsv` pattern; relate on `sku` to Product).

## Build steps

1. Power BI Desktop → Transform data → create the `MartsFolder` parameter and queries from `power_query.m`.
2. Close & Apply; create relationships as above; mark `Date` as date table.
3. New table `_Measures` (enter data, one blank column) and paste measures from `measures.dax` (Tabular Editor can
   paste them all at once).
4. View → Themes → Browse → `theme.json`.
5. Build the ten pages at 1600 × 1000 (Canvas settings → Custom).
6. Publish to the Power BI service; schedule refresh after the nightly data load.
