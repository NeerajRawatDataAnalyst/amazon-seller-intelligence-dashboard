# Tableau calculated fields · Client A

Paste each block into **Analysis → Create Calculated Field**. Names in `[brackets]` refer to columns of
`daily_sku_pnl.csv` unless noted.

## Parameters

| Parameter | Type | Values | Used by |
|---|---|---|---|
| `p_Period` | String list | `Last 30 days`, `Last 90 days`, `Last 365 days` | every KPI |
| `p_Target ACOS` | Float, 0.05 to 0.80, step 0.01, default 0.30 | | ACOS colour, bid suggestion |
| `p_Lead Time Days` | Integer, default 50 | | inventory sheets |

## Period filter

```
// In Period  (put on Filters shelf = True)
[date] > DATEADD('day',
    CASE [p_Period] WHEN 'Last 30 days' THEN -30 WHEN 'Last 90 days' THEN -90 ELSE -365 END,
    {FIXED : MAX([date])})
```

```
// In Prior Period  (same length, immediately before)
[date] <= DATEADD('day', -CASE [p_Period] WHEN 'Last 30 days' THEN 30 WHEN 'Last 90 days' THEN 90 ELSE 365 END, {FIXED : MAX([date])})
AND [date] > DATEADD('day', -2 * CASE [p_Period] WHEN 'Last 30 days' THEN 30 WHEN 'Last 90 days' THEN 90 ELSE 365 END, {FIXED : MAX([date])})
```

## Sales & profitability

```
// Net Sales
SUM([gross_sales]) - SUM([promotions]) - SUM([refunds])

// Amazon Fees
SUM([referral_fees]) + SUM([fba_fees]) + SUM([refund_fees]) + SUM([storage_fees]) + SUM([other_fees])

// Contribution (before ads)
[Net Sales] - [Amazon Fees] - SUM([cogs])

// Net Profit
[Contribution (before ads)] - SUM([ad_spend])

// Net Margin %
[Net Profit] / [Net Sales]

// Profit per Unit
[Net Profit] / SUM([units])

// Fee % of Sales
[Amazon Fees] / SUM([gross_sales])

// Return Rate
SUM([returned_units]) / SUM([units])

// Sales Δ vs Prior Period
(SUM(IIF([In Period], [gross_sales], 0)) / SUM(IIF([In Prior Period], [gross_sales], 0))) - 1

// Profit Colour   (diverging bar colour; label with Net Margin % so colour is never alone)
IF [Net Profit] < 0 THEN 'Loss' ELSE 'Profit' END
```

## Advertising (Advertising data source)

```
// ACOS
SUM([spend]) / SUM([ad_sales])

// ROAS
SUM([ad_sales]) / SUM([spend])

// CPC
SUM([spend]) / SUM([clicks])

// CTR
SUM([clicks]) / SUM([impressions])

// CVR (click to order)
SUM([ad_orders]) / SUM([clicks])

// TACOS   (blend with daily_sku_pnl on sku, or use tacos_monthly.csv)
SUM([ad_spend]) / SUM([gross_sales])

// Break-even ACOS   (per product, from the profit source)
{FIXED [sku] : ([Net Sales] - [Amazon Fees] - SUM([cogs])) / [Net Sales]}

// ACOS Status
IF [ACOS] > ATTR([breakeven_acos]) THEN 'Above break-even' ELSE 'Profitable' END

// Suggested Bid Change %
IF [ACOS] > ATTR([breakeven_acos]) THEN MAX(-0.40, ATTR([breakeven_acos]) / [ACOS] - 1) ELSE 0 END

// Wasted Spend   (search_term_analysis_l90)
SUM(IIF([is_wasted_spend] = 1, [spend], 0))
```

## Inventory & forecast

```
// Avg Daily Units L30
{FIXED [sku] : SUM(IIF([date] > DATEADD('day', -30, {FIXED : MAX([date])}), [units], 0))} / 30

// Days of Cover   (inventory_health)
SUM([fulfillable_units]) / SUM([avg_daily_units_l30])

// Stock Status Colour
CASE [stock_status] WHEN 'OUT OF STOCK' THEN 'Red' WHEN 'REORDER NOW' THEN 'Red'
WHEN 'OVERSTOCK' THEN 'Yellow' ELSE 'Healthy' END

// Forecast Units (Next N)   (forecast_daily)
SUM(IIF([horizon_day] <= CASE [p_Period] WHEN 'Last 30 days' THEN 30 WHEN 'Last 90 days' THEN 90 ELSE 7 END, [units_forecast], 0))

// Actual vs Forecast   (union history + forecast on one date axis)
IF ISNULL([units_forecast]) THEN 'Actual' ELSE 'Forecast' END
```

## AI analyst (ai_alerts)

```
// Severity Order   (sort Red, Yellow, Green)
CASE [severity] WHEN 'RED' THEN 1 WHEN 'YELLOW' THEN 2 ELSE 3 END

// Severity Label   (shape + text, never colour alone)
CASE [severity] WHEN 'RED' THEN '● Act now' WHEN 'YELLOW' THEN '● Watch' ELSE '● Opportunity' END

// Alert Card Text   (for the text table / tooltip)
[problem] + CHAR(10) + 'Why: ' + [cause] + CHAR(10) + 'Do: ' + [action]
```

## AI layer and scenarios (v2)

```
// Price headroom vs break-even (break_even.csv)
Price Headroom % = [list_price] / [break_even_price] - 1

// Action plan
Weighted Impact          = [expected_monthly_impact] * [confidence]
Overdue                  = [due_date] < TODAY()
Recoverable Profit       = { FIXED : SUM(IF [severity] <> "GREEN" AND [impact_type] = "Recover"
                                        AND [category] <> "Profitability" AND [category] <> "Sales trend"
                                        THEN [expected_monthly_impact] END) }
// (the pipeline value in executive_summary also de-duplicates advertising per SKU; show that number on the tile)

// Live what-if (parameters: p_Price Change float -0.10..0.10 step 0.01, p_PPC Budget Change float -0.5..0.5 step 0.05)
// Data source: scenario inputs = forecast_summary joined to product_profitability (L90) and break_even on sku
Elasticity        = IF [premium_vs_cheapest] > 0.15 THEN -2.6 ELSE -1.6 END
Units Multiplier  = POWER(1 + [p_Price Change], [Elasticity])
Contribution Rate = [contribution] / [gross_sales]
Price Profit      = [Units Multiplier] * ([revenue_30d] * [Contribution Rate]
                    + [revenue_30d] * [p_Price Change] * (1 - [referral_fee_pct] - [promo_pct] - [refund_pct]))
                    - [ad_spend_30d]
Extra Ad Spend    = [ad_spend_30d] * [p_PPC Budget Change]
Extra Ad Sales    = [Extra Ad Spend] * [ROAS L30] * (IF [p_PPC Budget Change] > 0 THEN 0.75 ELSE 1/0.75 END) * 1.15
Scenario Profit   = [Price Profit] + [Extra Ad Sales] * [Contribution Rate] - [Extra Ad Spend]
Scenario vs Baseline = SUM([Scenario Profit]) - SUM([net_profit_30d])
```
