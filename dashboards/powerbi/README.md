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

1. **Executive Overview**: KPI cards (Sales L30, Net Profit L30 with Δ %, Net Margin %, Units, TACOS, Red Alerts),
   monthly Gross Sales column chart, monthly Net Profit column chart (conditional colour `Profit Bar Colour`),
   Net Profit by product bar with margin labels, profit waterfall (Sales → promos/refunds → fees → COGS → ads).
2. **PPC & Advertising**: ad KPI cards, ACOS by campaign bar with Break-even ACOS as an error-bar/target line,
   ACOS and TACOS line by month, Wasted Spend by product, negative keyword and harvest tables, keyword drill-through.
3. **Forecast & Inventory**: forecast cards (7/30/90-day sales, profit, ad spend, WAPE), `Units Actual or Forecast`
   line with error band, Days of Cover bar with lead-time constant line, reorder plan table.
4. **AI Business Analyst**: Red/Yellow/Green cards, alerts by area stacked bar, action list table (rank, severity
   icon + label, problem, cause, action, impact), listing quality bar, missing keywords table.
   Add a **drill-through** from any SKU to a "Product 360" page that filters all four areas to that product.

## Build steps

1. Power BI Desktop → Transform data → create the `MartsFolder` parameter and queries from `power_query.m`.
2. Close & Apply; create relationships as above; mark `Date` as date table.
3. New table `_Measures` (enter data, one blank column) and paste measures from `measures.dax` (Tabular Editor can
   paste them all at once).
4. View → Themes → Browse → `theme.json`.
5. Build the four pages at 1600 × 1000 (Canvas settings → Custom).
6. Publish to the Power BI service; schedule refresh after the nightly data load.
