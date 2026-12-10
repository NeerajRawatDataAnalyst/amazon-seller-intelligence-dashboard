<h1 align="center">Amazon Seller Intelligence Dashboard</h1>
<p align="center"><b>An Amazon business analyst in a dashboard: profit, PPC, listings, competitors, forecasts and prioritised Red / Yellow / Green actions</b></p>
<p align="center">
  <img src="https://img.shields.io/badge/SQL-star%20schema%20%2B%20KPI%20marts-2563EB?style=flat-square"/>
  <img src="https://img.shields.io/badge/Python-pandas%20%C2%B7%20forecasting-0F172A?style=flat-square&logo=python&logoColor=white"/>
  <img src="https://img.shields.io/badge/Tableau-Client%20A-E97627?style=flat-square&logo=tableau&logoColor=white"/>
  <img src="https://img.shields.io/badge/Power%20BI-Client%20B-F2C811?style=flat-square&logo=powerbi&logoColor=black"/>
  <img src="https://img.shields.io/badge/Claude-AI%20brief-191919?style=flat-square"/>
  <img src="https://img.shields.io/badge/checks-22%2F22%20passing-0aac23?style=flat-square"/>
</p>

> **All data is synthetic.** Both sellers, their brands, ASINs, orders and competitors are fictional. The files
> follow the column layout of Amazon SP-API and Amazon Ads API reports, so the same pipeline runs on a real account
> by swapping the ingestion step (see [production architecture](docs/production_architecture.md)).

Most Amazon dashboards show numbers. This project is built to answer the questions a seller actually asks:

| Question | Where it is answered |
|---|---|
| Which products make money and which lose it? | SKU P&L after referral, FBA, storage, refund fees, COGS and ads |
| Where am I wasting money? | Wasted search terms, campaigns above break-even ACOS, aged inventory fees |
| Which campaigns, keywords and listings need attention? | ACOS vs break-even, negative/harvest keyword lists, listing quality score, missing keywords |
| Why are sales or profit going up or down? | Profit bridge, and per-SKU split into traffic, conversion and price vs the account trend |
| What will happen next? | 7 / 30 / 90-day sales, profit, ad spend and reorder plan per SKU |
| What should I do this week? | Ranked Red / Yellow / Green alerts, each with problem, cause, action and $ impact |

---

## Two sellers, two BI tools

| | Client A · Northpeak Home & Kitchen | Client B · Lumora Pet Supplies |
|---|---|---|
| BI tool | **Tableau** | **Power BI** |
| Catalogue | 10 SKUs, kitchen & home | 10 SKUs, dog & cat supplies |
| 12-month sales (synthetic) | $1.21M | $1.45M |
| Net margin after ads | 19.5% | 17.5% |
| Orders / settlement lines | 37k / 120k | 47k / 152k |
| AI analyst output | 44 alerts: 17 Red, 18 Yellow, 9 Green | 48 alerts: 16 Red, 22 Yellow, 10 Green |

### Client A · Tableau

<p align="center">
  <img src="dashboard-screenshots/client_a_01_executive_overview.png" width="49%"/>
  <img src="dashboard-screenshots/client_a_02_ppc_advertising.png" width="49%"/>
  <img src="dashboard-screenshots/client_a_03_forecast_inventory.png" width="49%"/>
  <img src="dashboard-screenshots/client_a_04_ai_analyst.png" width="49%"/>
</p>

### Client B · Power BI

<p align="center">
  <img src="dashboard-screenshots/client_b_01_executive_overview.png" width="49%"/>
  <img src="dashboard-screenshots/client_b_02_ppc_advertising.png" width="49%"/>
  <img src="dashboard-screenshots/client_b_03_forecast_inventory.png" width="49%"/>
  <img src="dashboard-screenshots/client_b_04_ai_analyst.png" width="49%"/>
</p>

<sub>Previews are rendered from the warehouse by `src/render_dashboards.py` with the same layout as the Tableau and
Power BI builds described in [`dashboards/`](dashboards/).</sub>

---

## Architecture

```mermaid
flowchart LR
  A[SP-API shaped reports<br/>orders · settlement · returns<br/>FBA inventory · traffic · listings] --> W
  B[Ads API shaped reports<br/>campaigns · targets · search terms] --> W
  C[Market data<br/>keyword ranks · competitor prices] --> W
  W[(SQLite warehouse<br/>staging → star schema)] --> K[KPI marts<br/>P&L · ACOS/TACOS · inventory<br/>listing score · sales drivers]
  K --> F[Forecasting<br/>damped Holt + weekday profile<br/>7/30/90 days · reorder plan]
  K --> R[AI analyst rule engine<br/>Red / Yellow / Green<br/>problem · cause · action · $]
  F --> R
  R --> L[Claude<br/>weekly brief, optional]
  K --> T[Tableau · Client A]
  K --> P[Power BI · Client B]
  F --> T & P
  R --> T & P
```

| Layer | Files | What it does |
|---|---|---|
| Data | `data_generation/` | Generates 12 months of realistic data with planted problems (loss makers, PPC waste, stock-outs, overstock, weak listings, returns spikes, price undercuts) |
| SQL | `sql/01_star_schema.sql`, `sql/02_kpi_views.sql` | Star schema (9 fact tables, 4 dimensions, multi-tenant `client_id`) and 18 KPI views/marts |
| Forecast | `src/forecasting.py` | Product-level forecast, prediction band, rolling back-test, safety stock, reorder quantities and deadlines |
| AI analyst | `src/ai_analyst.py` | 7 rule families, $-impact prioritisation, weekly brief (templated, or written by Claude with `--llm`) |
| BI | `dashboards/tableau/`, `dashboards/powerbi/` | Tableau calculated fields + dashboard spec; Power BI M queries, 65 DAX measures, model, theme |
| Quality | `tests/run_checks.py` | 22 checks: reconciliations (settlement vs orders), grain, KPI recomputation, forecast vs naive, and that every planted problem is caught |

---

## What the analyst found (example insights)

**Client A · Northpeak Home & Kitchen**
- 🔴 **Glass containers (best seller #2) will stock out around 24 Dec**: 19 days of cover against a 50-day lead
  time and nothing inbound. Reorder ~1,350 units now and air-freight part of it; ~$4.6k/month profit at risk.
- 🔴 **Silicone baking mat loses money** (-15% margin over 90 days). Fees take a much larger share of a $12.99
  price than the portfolio average and every campaign runs far above its 10.7% break-even ACOS. Test a higher
  price or a 3-pack and cut bids before spending more.
- 🔴 **Water bottle return rate 17.6%**, mostly "defective" with comments about leaking lids after a new supplier
  batch: a supplier quality issue, not a marketing one.
- 🔴 **Garlic press is declining**: sales 41% behind the account trend; traffic is stable but conversion fell 27%
  after a competitor priced 25% lower, and the main keyword rank slid from #49 to #103.
- 🟢 Converting search terms from broad/auto campaigns (ACOS 15-20%) to move into exact match.

**Client B · Lumora Pet Supplies**
- 🔴 **Pet hair remover (top profit SKU) is out of stock**: ~$27k of sales over the next 30 days at risk.
- 🔴 **Cat fountain wastes ~$1.9k per quarter on searches like "dog water bowl" and "fountain pump replacement"**:
  ready-made negative keyword list in the dashboard.
- 🔴 **Dog harness returns 21%**, driven by "too small" / "too large": add a size chart and measuring guide.
- 🔴 **Poop bags lose money** at a $13.99 price with $4.55 FBA fee: margin before ads is only ~10%, so any ACOS
  above that loses money.
- 🟡 **Why profit fell 57% while sales rose 14%**: the profit bridge shows Q4 storage rates (+$7.6k), more fees and
  COGS from volume, higher Q4 CPCs and Black Friday coupons.

Full output: [`outputs/client_a_weekly_brief.md`](outputs/client_a_weekly_brief.md),
[`outputs/client_b_weekly_brief.md`](outputs/client_b_weekly_brief.md), and every alert in
`data/marts/<client>/ai_alerts.csv`.

---

## How the AI analyst works

Every alert comes from a rule over a SQL view, so the seller can always see why it fired. Each alert has a
severity, a category, the entity (SKU, campaign or keyword), **problem**, **cause**, **action** and an estimated
monthly $ impact, and the list is ranked by severity then impact.

| Rule family | Fires when | Cause it reports |
|---|---|---|
| Profitability | 90-day net margin < 0 (Red) or < 10% (Yellow); top profit drivers (Green) | The cost line that is out of line with the portfolio: fees, ads, COGS or returns |
| Advertising | Campaign ACOS above the product's break-even ACOS; search terms with 10+ clicks and no orders; TACOS rising | CPC and conversion, irrelevant search terms, organic decline |
| Inventory | Out of stock; cover below lead time; over 150 days of cover or aged stock | Velocity vs stock and inbound; storage fees paid |
| Listing & SEO | Listing score < 75; relevant keywords missing; organic rank down 10+ places | Title length, images, A+, video, keyword coverage by search volume |
| Competition | Priced 15%+ above the cheapest competitor | Conversion change vs the account trend |
| Returns | Return rate > 8% | Top return reasons and customer comments |
| Sales trend | SKU 10%+ behind (or 15%+ ahead of) the account trend over 8 weeks | Split into traffic, conversion and price; stock-outs |

Comparing each SKU with the account trend keeps Q4 seasonality from hiding a declining product.

**Optional LLM layer.** `python src/ai_analyst.py --llm` sends the alert JSON (not raw data) to Claude
(`claude-opus-5-5`) to write the weekly brief in plain English. The prompt forbids new numbers, so the narrative
stays grounded in the rule output. Without credentials it falls back to the templated brief.

---

## Forecasting

- Daily units per SKU, cleaned of stock-out days and deal-event spikes (Prime-style events, Black Friday).
- Weekday profile from the last 26 weeks, damped Holt smoothing (level + trend) on the de-seasonalised series.
- Prediction band from one-step errors; safety stock at a 95% cycle service level over the lead time.
- Money forecasts from each SKU's recent unit economics: revenue = units × price, profit = units × 90-day profit
  per unit, ad spend = revenue × 30-day TACOS.
- **Rolling back-test** (6 monthly cut-offs, 28 days ahead, weekly WAPE): **14.1% vs 15.4%** for a naive 28-day
  average on Client A and **13.8% vs 14.5%** on Client B.
- A month-of-year index made the back-test worse with only 12 months of history (it double counts trend), so it is
  off; with 2+ years of data the next step is ETS/Prophet with holiday regressors.

---

## KPI definitions

| KPI | Definition |
|---|---|
| Net sales | Gross sales − promotions − refunds |
| Amazon fees | Referral + FBA fulfilment + refund administration + storage + aged-inventory + inbound fees |
| Net profit | Net sales − Amazon fees − COGS (landed cost, restocked returns added back) − ad spend |
| ACOS / ROAS | Ad spend ÷ ad-attributed sales / the inverse |
| TACOS | Ad spend ÷ total sales (organic + ad) |
| CPC · CTR · CVR | Spend ÷ clicks · clicks ÷ impressions · ad orders ÷ clicks |
| Break-even ACOS | Contribution margin before ads ÷ net sales; above it, each ad sale loses money |
| Wasted spend | Spend on search terms with 10+ clicks and zero orders (90 days) |
| Days of cover | Fulfillable units ÷ average daily units (last 30 days) |
| Listing score | 0-100 from title length, 5 bullets, 7+ images, video, A+, description, rating, reviews and keyword coverage |

---

## Run it

```bash
pip install -r requirements.txt
python run_pipeline.py          # ~30 s: data → warehouse → forecast → AI analyst → previews → 22 checks
python run_pipeline.py --llm    # same, with the brief written by Claude (needs: ant auth login, or ANTHROPIC_API_KEY)
```

Raw data and the SQLite file are regenerated deterministically (fixed seeds) and not committed; 200-row samples of
every raw report are in [`data/sample/`](data/sample/). The BI-ready marts are committed in
[`data/marts/`](data/marts/).

### Finishing the BI files

- **Tableau (Client A):** follow [`dashboards/tableau/README.md`](dashboards/tableau/README.md), build from
  `data/marts/client_a/`, and publish to Tableau Public.
- **Power BI (Client B):** follow [`dashboards/powerbi/README.md`](dashboards/powerbi/README.md): load with
  `power_query.m`, paste `measures.dax`, apply `theme.json`, publish.

## Repository layout

```
├── data_generation/       catalog.py (fictional sellers & scenarios), generate_data.py
├── sql/                   01_star_schema.sql, 02_kpi_views.sql
├── src/                   build_warehouse.py, forecasting.py, ai_analyst.py, render_dashboards.py
├── tests/                 run_checks.py (22 checks)
├── data/marts/            BI-ready CSVs per client (19 each)    data/sample/  raw report samples
├── dashboards/tableau/    calculated fields, dashboard spec      dashboards/powerbi/  M, DAX, theme, model
├── dashboard-screenshots/ rendered previews (8)
├── outputs/               weekly briefs + alert JSON per client
└── docs/                  production_architecture.md (SP-API / Ads API integration plan)
```

## Going live on a real account

The ingestion plan, report types, refresh cadence and cost are in
[`docs/production_architecture.md`](docs/production_architecture.md): SP-API Reports (orders, settlements, returns,
inventory, sales & traffic), Listings and Pricing APIs, and Amazon Ads API reporting v3 (targeting and search-term
reports), loaded nightly into Postgres / BigQuery / Fabric and refreshed into Tableau or Power BI after the checks pass.

---

<sub>Built by Neeraj Rawat as a portfolio project. Synthetic data; not affiliated with Amazon.</sub>
