<h1 align="center">Amazon AI Business Intelligence Platform</h1>
<p align="center"><b>An AI business operating system for Amazon sellers: what happened, why, what is losing money, what is growing, what to do, what it is worth, in priority order</b></p>
<p align="center">
  <img src="https://img.shields.io/badge/SQL-star%20schema%20%2B%20KPI%20marts-2563EB?style=flat-square"/>
  <img src="https://img.shields.io/badge/Python-pandas%20%C2%B7%20forecasting-0F172A?style=flat-square&logo=python&logoColor=white"/>
  <img src="https://img.shields.io/badge/Tableau-Client%20A-E97627?style=flat-square&logo=tableau&logoColor=white"/>
  <img src="https://img.shields.io/badge/Power%20BI-Client%20B-F2C811?style=flat-square&logo=powerbi&logoColor=black"/>
  <img src="https://img.shields.io/badge/AI-4%20layers%20%C2%B7%20Claude-191919?style=flat-square"/>
  <img src="https://img.shields.io/badge/checks-27%2F27%20passing-0aac23?style=flat-square"/>
</p>

> **All data is synthetic.** Both sellers, their brands, ASINs, orders and competitors are fictional. The files
> follow the column layout of Amazon SP-API and Amazon Ads API reports, so the same pipeline runs on a real account
> by swapping the ingestion step (see [production architecture](docs/production_architecture.md)).

Most Amazon dashboards show metrics ("ACOS = 44%"). This platform explains them:

> **ACOS increased from 34.0% to 40.5%.** Main reason: cost per click rose 22% ($0.93 to $1.13) in Q4 auctions.
> Broad and auto campaigns account for 82% of the $1,915 wasted in the last 4 weeks; the search term "dog water
> bowl" spent $247 with 0 orders. **Actions:** add zero-order terms as negative exact, cut bids 20% above break-even
> ACOS, move budget to exact match. **Expected saving: $2,051/month.** (Client B, from the AI Business Analyst page)

| The seller asks | The platform answers with |
|---|---|
| What happened? | KPI changes with from / to values, last 30 vs prior 30 days (Descriptive AI) |
| Why did it happen? | Root-cause engine: stock-outs, rank loss, Buy Box loss, PPC cuts, competitor price cuts, CPC, fees, returns (Diagnostic AI) |
| What is losing money? | SKU P&L after every fee, break-even price, campaigns above break-even ACOS, wasted search terms |
| What is growing? | Lifecycle stage per SKU (Launch / Growth / Mature / Declining) on share of account sales, so Q4 is not mistaken for growth |
| What should I do? | Ranked action plan: priority, action, $ impact, difficulty, owner, confidence, due date (Prescriptive AI) |
| What will happen? | 7 / 30 / 90-day forecast, stock-out dates, revenue at risk, what-if scenarios (Predictive AI) |

---

## Impact found in the two demo accounts

Numbers below come from running the platform on the synthetic data (12 months to 30 Nov 2026). They show what the
analysis surfaces and how it is sized; on a real account the same queries produce the real figures.

| Finding | Client A · Northpeak Home & Kitchen | Client B · Lumora Pet Supplies |
|---|---|---|
| Sales / net profit, last 90 days | $348,935 / $56,609 | $393,080 / $52,009 |
| **Recoverable profit (de-duplicated)** | **$10,851 / month (~$130k / year)** | **$13,446 / month (~$161k / year)** |
| Loss-making products | 2 SKUs lost $4,076 in 90 days on $24,640 sales (baking mat, herb keeper) | 2 SKUs lost $2,818 in 90 days on $66,824 sales (poop bags, scratching post) |
| Wasted ad spend (search terms, 10+ clicks, 0 orders) | $3,339 in 90 days on 51 terms, 9.6% of search-term spend | $4,188 in 90 days on 43 terms, 9.9% of search-term spend |
| Ready-made negative keyword list | 49 terms ($3,025 of the waste) | 38 terms ($3,822 of the waste) |
| Campaigns above break-even ACOS (last 30 days) | 29 of 30; $5,928 of $16,723 ad spend above break-even | 25 of 30; $6,479 of $19,055 ad spend above break-even |
| Keyword harvest opportunities | 18 converting search terms, $7,285 ad sales, to move to exact match | 20 converting search terms, $9,317 ad sales |
| Stock-out risk | Glass containers run out 24 Dec, 26 days without stock even if ordered today: $22,756 revenue at risk | Pet hair remover (top seller) out of stock now, ~50 days to restock: $45,474 revenue, $13,975 profit at risk |
| Overstock | Herb keeper: 531 units, $2,974 at cost, $3,357 storage fees in 12 months | Slicker brush + nail grinder: 2,286 units, $16,373 at cost, $2,776 storage fees in 12 months |
| Returns problem | Water bottle 17.6% return rate (leaking lids, new supplier batch), $6,023 refunds since 1 Sep | Dog harness 21.1% return rate (sizing), $10,564 refunds since 1 Sep |
| Weak listings (score < 75) | Knife sharpener 42, herb keeper 62 | Slow feeder 32, slicker brush 56, scratching post 66 |
| Best what-if scenario (next 30 days) | Price +5% and ACOS to 25%: **+$6,539 profit** (sales -$14,849) | Price +5% and ACOS to 25%: **+$6,949 profit** (sales -$16,910) |
| Scenario to avoid | PPC budget +20%: sales +$5,405 but profit -$1,352 | PPC budget +20%: sales +$7,710 but profit -$1,599 |
| Forecast accuracy (rolling back-test, weekly WAPE) | 14.1% vs 15.4% naive | 13.8% vs 14.5% naive |

Recoverable profit counts each problem once: a loss-making SKU's loss is the result of its ad, fee and return
problems, so only those cause-level fixes are summed, and for advertising the larger of "wasted spend" and "spend
above break-even" is used per SKU.

---

## Ten pages per seller

| # | Page | What it shows |
|---|---|---|
| 01 | Executive Command Center | Revenue, profit, orders, TACOS, margin, growth; **AI executive summary**; top risks; top opportunities; profit waterfall |
| 02 | AI Business Analyst | "What changed and why" (ACOS explained); priority #1 through the four AI layers; ranked action plan with impact, difficulty, owner, confidence, due date |
| 03 | Profitability Analytics | Profit by SKU, fees breakdown per $1 of sales, break-even price, return and refund impact |
| 04 | PPC Control Tower | Campaign, keyword / target, search term and placement level; negative and harvest lists |
| 05 | SEO & Listing Optimization | Listing quality score, keyword ranking movers, keyword gap and index status, AI title / bullet / description / image suggestions |
| 06 | Competitor Intelligence | Price ladder, rating comparison, review growth, estimated keyword share, AI recommendations |
| 07 | Forecast & Inventory | Demand forecast with band, replenishment forecast with and without PO, PO plan, stock-out and overstock cost risk |
| 08 | Product Lifecycle | Automatic Launch / Growth / Mature / Declining stage with a playbook per stage |
| 09 | Customer & Returns | Return reasons, refund trend, review trend, negative feedback themes, products damaging profit |
| 10 | Scenario Planning | What if PPC budget +/-20%, price +/-5%, ACOS to 25%; price x budget profit grid |

### Client A · Tableau

<p align="center">
  <img src="dashboard-screenshots/client_a_01_executive_command_center.png" width="49%"/>
  <img src="dashboard-screenshots/client_a_02_ai_business_analyst.png" width="49%"/>
  <img src="dashboard-screenshots/client_a_03_profitability_analytics.png" width="49%"/>
  <img src="dashboard-screenshots/client_a_04_ppc_control_tower.png" width="49%"/>
  <img src="dashboard-screenshots/client_a_05_seo_listing_optimization.png" width="49%"/>
  <img src="dashboard-screenshots/client_a_06_competitor_intelligence.png" width="49%"/>
  <img src="dashboard-screenshots/client_a_07_forecast_inventory.png" width="49%"/>
  <img src="dashboard-screenshots/client_a_08_product_lifecycle.png" width="49%"/>
  <img src="dashboard-screenshots/client_a_09_customer_returns.png" width="49%"/>
  <img src="dashboard-screenshots/client_a_10_scenario_planning.png" width="49%"/>
</p>

### Client B · Power BI

<p align="center">
  <img src="dashboard-screenshots/client_b_01_executive_command_center.png" width="49%"/>
  <img src="dashboard-screenshots/client_b_02_ai_business_analyst.png" width="49%"/>
  <img src="dashboard-screenshots/client_b_03_profitability_analytics.png" width="49%"/>
  <img src="dashboard-screenshots/client_b_04_ppc_control_tower.png" width="49%"/>
  <img src="dashboard-screenshots/client_b_05_seo_listing_optimization.png" width="49%"/>
  <img src="dashboard-screenshots/client_b_06_competitor_intelligence.png" width="49%"/>
  <img src="dashboard-screenshots/client_b_07_forecast_inventory.png" width="49%"/>
  <img src="dashboard-screenshots/client_b_08_product_lifecycle.png" width="49%"/>
  <img src="dashboard-screenshots/client_b_09_customer_returns.png" width="49%"/>
  <img src="dashboard-screenshots/client_b_10_scenario_planning.png" width="49%"/>
</p>

<sub>Previews are rendered from the warehouse by `src/render_dashboards.py` with the same layout as the Tableau and
Power BI builds described in [`dashboards/`](dashboards/).</sub>

---

## The four AI layers

| Layer | Question | How it is produced | Example (Client B) |
|---|---|---|---|
| 1 Descriptive | What happened? | KPI from / to values per period, per SKU | "Sales +14.0% to $147,893; net profit -56.6% to $9,280." |
| 2 Diagnostic | Why did it happen? | Root-cause engine (`src/intelligence.py`): tests each candidate cause against the data and ranks the ones that hold | "Nail grinder: Whiskerly cut price 18% to $26.31 (ours $34.99); organic rank lost; conversion down." |
| 3 Prescriptive | What should I do? | Action engine: impact, difficulty, owner, confidence, due date, ranked by impact x confidence | "1. Reorder 3,050 units (LM-HR-01), $8.4k/mo, Easy, Inventory, 85%, due Dec 03." |
| 4 Predictive | What will happen? | Forecast, projected stock-out dates, revenue at risk, scenarios | "Out of stock now; even if ordered today, 50 days without stock. Revenue at risk $45,474." |

**Root-cause engine.** For sales: inventory shortage (stock-out days), lower ranking (tracked keyword positions),
Buy Box loss, PPC reduction (spend vs account), competitor price decrease (12-week price change of the cheapest
rival), lower conversion, less traffic, negative reviews. For profit: higher CPC, higher Amazon fees per unit, more
returns and refunds per unit, deeper discounts. Every SKU is compared with the account trend so seasonality is
not reported as a cause.

**Action engine.** Every Red / Yellow / Green alert becomes an action with a monthly $ impact, a difficulty (Easy /
Medium / Hard), an owner (PPC, Inventory, Listing, Business, Operations), a confidence score (how directly the
data proves the impact: 90% for wasted spend measured from clicks, 60% for a conversion lift from a listing
rewrite) and a due date from urgency and difficulty.

**AI executive summary.** Written from the same JSON: what happened, why, what will happen, what it is worth,
and the top three priorities ([Client A](outputs/client_a_executive_summary.md),
[Client B](outputs/client_b_executive_summary.md)). With `--llm`, Claude rewrites it in plain English and is told
not to add numbers.

## Architecture

```mermaid
flowchart LR
  A[SP-API shaped reports<br/>orders · settlement · returns<br/>FBA inventory · traffic · listings] --> W
  B[Ads API shaped reports<br/>campaigns · targets · search terms] --> W
  C[Market data<br/>keyword ranks · competitor prices<br/>ratings · reviews · placements] --> W
  W[(SQLite warehouse<br/>staging → star schema)] --> K[KPI marts<br/>P&L · ACOS/TACOS · inventory<br/>listing score · sales drivers]
  K --> F[Forecasting<br/>damped Holt + weekday profile<br/>7/30/90 days · reorder plan]
  K --> R[AI analyst rule engine<br/>Red / Yellow / Green<br/>problem · cause · action · $]
  F --> R
  R --> I[AI layer<br/>root causes · ranked actions<br/>lifecycle · scenarios · summary]
  F --> I
  I --> L[Claude<br/>executive summary, optional]
  I --> T & P
  K --> T[Tableau · Client A]
  K --> P[Power BI · Client B]
  F --> T & P
  R --> T & P
```

| Layer | Files | What it does |
|---|---|---|
| Data | `data_generation/` | Generates 12 months of realistic data with planted problems (loss makers, PPC waste, stock-outs, overstock, weak listings, returns spikes, price undercuts) |
| SQL | `sql/01_star_schema.sql`, `sql/02_kpi_views.sql`, `sql/03_intelligence_views.sql` | Star schema (12 fact tables, 4 dimensions, multi-tenant `client_id`) and 25 KPI views/marts (fees, break-even price, placements, keyword share, competitor benchmark, review and refund trends) |
| Forecast | `src/forecasting.py` | Product-level forecast, prediction band, rolling back-test, safety stock, reorder quantities and deadlines |
| AI analyst | `src/ai_analyst.py` | 7 rule families producing Red / Yellow / Green alerts with problem, cause, action and $ impact |
| AI layer | `src/intelligence.py` | Root-cause engine, KPI explanations, ranked action engine, lifecycle stages, PO plan, scenarios, listing and competitor recommendations, executive summary |
| BI | `dashboards/tableau/`, `dashboards/powerbi/` | 10-page specs for both tools; Tableau calculated fields and parameters; Power BI M queries, DAX measures, What-if parameters, theme |
| Quality | `tests/run_checks.py` | 27 checks: reconciliations (settlement vs orders, placements vs targeting), grain, KPI recomputation, forecast vs naive, every planted problem caught, action ranking and scenario baseline |

---

## What the analyst found (detail)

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

Full output: executive summaries and weekly briefs in [`outputs/`](outputs/), the ranked action plans
(`outputs/<client>_action_plan.json`), and every alert in `data/marts/<client>/ai_alerts.csv`.

---

## How the alert rules work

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
| Break-even price | (COGS + FBA + other fees + ad spend per unit) ÷ (1 − referral % − promo % − refund %) |
| Keyword share (est.) | Search-volume-weighted organic click share from rank, using a rank-to-CTR curve |
| Lifecycle stage | Launch (< 12 months), Growth (share of account sales +20% vs prior 12 weeks), Declining (−15%), else Mature |
| Recoverable profit | Monthly impact of Red / Yellow cause-level actions, each problem counted once |

---

## Run it

```bash
pip install -r requirements.txt
python run_pipeline.py          # ~35 s: data → warehouse → forecast → alerts → AI layer → 20 pages → 27 checks
python run_pipeline.py --llm    # same, with brief and summary written by Claude (needs: ant auth login, or ANTHROPIC_API_KEY)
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
├── sql/                   01_star_schema.sql, 02_kpi_views.sql, 03_intelligence_views.sql
├── src/                   build_warehouse.py, forecasting.py, ai_analyst.py, intelligence.py, render_dashboards.py
├── tests/                 run_checks.py (27 checks)
├── data/marts/            BI-ready CSVs per client (41 each)    data/sample/  raw report samples
├── dashboards/tableau/    calculated fields, parameters, 10-page spec   dashboards/powerbi/  M, DAX, What-if, theme
├── dashboard-screenshots/ rendered previews (10 pages x 2 sellers)
├── outputs/               executive summaries, weekly briefs, action plans, alert JSON
└── docs/                  production_architecture.md (SP-API / Ads API integration plan)
```

## Going live on a real account

The ingestion plan, report types, refresh cadence and cost are in
[`docs/production_architecture.md`](docs/production_architecture.md): SP-API Reports (orders, settlements, returns,
inventory, sales & traffic), Listings and Pricing APIs, and Amazon Ads API reporting v3 (targeting and search-term
reports), loaded nightly into Postgres / BigQuery / Fabric and refreshed into Tableau or Power BI after the checks pass.

---

<sub>Built by Neeraj Rawat as a portfolio project. Synthetic data; not affiliated with Amazon.</sub>
