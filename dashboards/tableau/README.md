# Client A · Northpeak Home & Kitchen · Tableau workbook

Client A runs on **Tableau**. Everything the workbook needs is produced by the pipeline:

| File | Use in Tableau |
|---|---|
| `data/marts/client_a/*.csv` | Data sources (one per sheet group, see below) |
| [`calculated_fields.md`](calculated_fields.md) | Every calculated field, parameter and LOD expression, ready to paste |
| [`dashboard_spec.md`](dashboard_spec.md) | Sheet-by-sheet build spec: marks, shelves, filters, actions, colours |
| `../../dashboard-screenshots/client_a_*.png` | Target look for each dashboard page |

> The `.twbx` file itself is not committed: it is built in Tableau Desktop / Tableau Public from the files above
> (about 2-3 hours for all ten pages). Published version: _add your Tableau Public link here_.

## Build steps (Tableau Public or Desktop 2024.x+)

1. **Connect** → Text file → `data/marts/client_a/daily_sku_pnl.csv`.
2. **Relationships** (logical layer, not joins) from `daily_sku_pnl`:
   - `dim_product` on `sku`
   - `dim_date` on `date = date_key`
   - `forecast_daily` on `sku` (and `date` for the forecast sheet only)
   - `inventory_health`, `listing_quality`, `product_profitability`, `ai_alerts` on `sku`
   - AI layer marts on `sku`: `action_plan`, `root_cause`, `lifecycle`, `po_plan`, `break_even`, `fee_breakdown_l90`,
     `listing_suggestions`, `competitor_actions`, `customer_returns`; `executive_summary`, `kpi_explained`,
     `scenarios` and `scenario_grid` as standalone sources
   - Add `campaign_performance`, `keyword_performance_l30`, `search_term_analysis_l90` as a second data source
     (Advertising), related on `sku`.
3. Set `date`, `date_key`, `week_start` to **Date** type; `sku` and `campaign_id` to **String**.
4. Create the parameters and calculated fields in `calculated_fields.md`.
5. Build the sheets and ten dashboards in `dashboard_spec.md` (1600 × 1000 fixed size).
6. Apply the colour palette below and publish: **File → Save to Tableau Public As…**
   (Tableau Public saves an extract automatically).

## Colour palette

| Role | Hex |
|---|---|
| Primary series (sales, healthy) | `#257de0` |
| Secondary series (ACOS, wasted spend) | `#f47230` |
| Profit / positive | `#00b894` |
| Loss / negative | `#ec4647` |
| Status Red / Yellow / Green | `#dc3c3d` / `#fbb315` / `#0aac23` (always paired with a text label) |
| Neutral (cost steps) | `#c9c9c9` |

## Refresh in production

With live data, the same marts are written by the pipeline into a database (Postgres, BigQuery, Snowflake or
Fabric) instead of CSV. Point the Tableau data source at those tables and schedule an extract refresh after the
nightly SP-API / Ads API load (see `docs/production_architecture.md`).
