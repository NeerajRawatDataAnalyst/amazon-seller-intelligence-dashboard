# From portfolio to production: connecting a real seller account

The portfolio runs on synthetic files that mirror Amazon's report formats. In a client engagement only the
**ingestion** layer changes; the SQL, forecasting, analyst rules and dashboards stay the same.

## Data sources and APIs

| Data | API | Report / endpoint | Refresh |
|---|---|---|---|
| Orders | SP-API Reports | `GET_FLAT_FILE_ALL_ORDERS_DATA_BY_ORDER_DATE_GENERAL` | hourly / nightly |
| Fees, refunds, payouts | SP-API Reports / Finances | `GET_V2_SETTLEMENT_REPORT_DATA_FLAT_FILE_V2`, Finances `listFinancialEvents` (pre-settlement) | nightly |
| Returns | SP-API Reports | `GET_FBA_FULFILLMENT_CUSTOMER_RETURNS_DATA` | nightly |
| FBA inventory, aged stock | SP-API Reports / FBA Inventory | `GET_FBA_MYI_UNSUPPRESSED_INVENTORY_DATA`, `GET_FBA_INVENTORY_PLANNING_DATA` | nightly |
| Storage fees | SP-API Reports | `GET_FBA_STORAGE_FEE_CHARGES_DATA` | monthly |
| Sessions, conversion, Buy Box | SP-API Reports | `GET_SALES_AND_TRAFFIC_REPORT` (by child ASIN, daily) | nightly |
| Listing content | SP-API Listings Items / Catalog Items | `getListingsItem`, `searchCatalogItems` | weekly |
| Competitor prices | SP-API Product Pricing | `getCompetitiveSummary` / `getItemOffersBatch` (plus a rank-tracker export if the seller has one) | daily |
| Campaigns, ad groups, keywords | Amazon Ads API | `/sp/campaigns/list`, `/sp/keywords/list`, `/sp/targets/list` | nightly |
| Ad performance | Amazon Ads API Reporting v3 | `spTargeting`, `spSearchTerm`, `spAdvertisedProduct` report types, daily grain | nightly |
| Keyword search volume / rank | Brand Analytics (`GET_BRAND_ANALYTICS_SEARCH_TERMS_REPORT`, Brand Registry) or a third-party tool export | weekly |

Access needs: a Seller Central developer profile (private app, self-authorised for the seller), Login with Amazon
(LWA) client id/secret and refresh token, and an Amazon Ads API client with the advertiser's profile id. The
seller grants access; credentials live in a secrets manager, never in the repo.

## Target architecture

```mermaid
flowchart LR
  subgraph Amazon
    SP[SP-API reports] 
    ADS[Ads API reports v3]
  end
  SCH[Scheduler<br/>cron / GitHub Actions / Airflow] --> ING[Python ingestion<br/>request, poll, download, decompress]
  SP --> ING
  ADS --> ING
  ING --> RAW[(Raw zone<br/>files by report and date)]
  RAW --> WH[(Warehouse<br/>Postgres / BigQuery / Snowflake / Fabric)]
  WH --> SQL[SQL models<br/>star schema + KPI marts]
  SQL --> FC[Forecasting]
  SQL --> AI[AI analyst rules]
  FC --> AI
  AI --> LLM[Claude: weekly brief<br/>and Q&A]
  SQL --> BI[Tableau / Power BI]
  FC --> BI
  AI --> BI
  AI --> NOTIFY[Email / Slack alert digest]
```

## Operating notes

- **Rate limits**: SP-API reports are asynchronous (create report, poll, download document); Ads API reports
  likewise. Ingestion retries with back-off and is idempotent per report date.
- **Attribution lag**: ad sales use a 7-day window, so the last 7 days are re-pulled every night.
- **Settlement timing**: fees post days after the order; the P&L uses order date and is restated as settlements
  arrive. Pre-settlement fees come from Finances events.
- **COGS**: Amazon does not know landed cost; it comes from the seller's product master (sheet or ERP) with
  effective dates.
- **Data quality**: `tests/run_checks.py` runs after every load (reconciliations, grain, sanity); dashboards
  refresh only when checks pass.
- **Cost**: for one seller, a small managed Postgres or BigQuery plus a scheduled runner costs roughly
  $20-60/month; Claude API cost for a weekly brief is cents per run.
