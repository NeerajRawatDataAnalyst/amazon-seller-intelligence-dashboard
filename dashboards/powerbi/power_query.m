// =====================================================================
// Power Query (M) · Client B · load the marts from a folder parameter
// 1. Home → Transform data → Manage Parameters → New: MartsFolder (Text)
//    = full path to data\marts\client_b\  (ending with a backslash)
// 2. For each table below: New Source → Blank Query → Advanced Editor → paste.
// =====================================================================

// ---- fnLoadCsv (create as a function query named fnLoadCsv) ----
(fileName as text, types as list) as table =>
let
    Source   = Csv.Document(File.Contents(MartsFolder & fileName), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed    = Table.TransformColumnTypes(Promoted, types, "en-US")
in
    Typed

// ---- Daily SKU PnL ----
let
    t = fnLoadCsv("daily_sku_pnl.csv", {
        {"date", type date}, {"units", Int64.Type}, {"orders", Int64.Type}, {"sessions", Int64.Type},
        {"gross_sales", Currency.Type}, {"promotions", Currency.Type}, {"refunds", Currency.Type}, {"net_sales", Currency.Type},
        {"referral_fees", Currency.Type}, {"fba_fees", Currency.Type}, {"refund_fees", Currency.Type},
        {"storage_fees", Currency.Type}, {"other_fees", Currency.Type}, {"amazon_fees", Currency.Type},
        {"returned_units", Int64.Type}, {"cogs", Currency.Type}, {"ad_spend", Currency.Type}, {"ad_sales", Currency.Type},
        {"ad_clicks", Int64.Type}, {"ad_impressions", Int64.Type}, {"ad_orders", Int64.Type},
        {"contribution", Currency.Type}, {"net_profit", Currency.Type}})
in
    t

// ---- Date (mark as date table on date_key) ----
let
    t = fnLoadCsv("dim_date.csv", {{"date_key", type date}, {"week_start", type date}, {"year", Int64.Type}, {"month", Int64.Type}})
in
    t

// ---- Product ----
let
    t = fnLoadCsv("dim_product.csv", {{"list_price", Currency.Type}, {"unit_landed_cost", Currency.Type}, {"fba_fee_per_unit", Currency.Type},
                                     {"referral_fee_pct", type number}, {"star_rating", type number}, {"review_count", Int64.Type}})
in
    t

// ---- Campaign Performance ----
let
    t = fnLoadCsv("campaign_performance.csv", {{"spend", Currency.Type}, {"ad_sales", Currency.Type}, {"impressions", Int64.Type},
                                              {"clicks", Int64.Type}, {"ad_orders", Int64.Type}, {"acos", type number}, {"roas", type number},
                                              {"ctr", type number}, {"cpc", Currency.Type}, {"cvr", type number}})
in
    t

// ---- Search Terms ----
let
    t = fnLoadCsv("search_term_analysis_l90.csv", {{"spend", Currency.Type}, {"ad_sales", Currency.Type}, {"clicks", Int64.Type},
                                                  {"ad_orders", Int64.Type}, {"acos", type number}, {"breakeven_acos", type number},
                                                  {"is_wasted_spend", Int64.Type}})
in
    t

// ---- Inventory Health / Forecast Summary / Forecast Daily / AI Alerts ----
// Same pattern: fnLoadCsv("inventory_health.csv", {...}), fnLoadCsv("forecast_summary.csv", {...}),
// fnLoadCsv("forecast_daily.csv", {{"date", type date}, {"units_forecast", type number}, ...}),
// fnLoadCsv("ai_alerts.csv", {{"rank", Int64.Type}, {"est_monthly_impact_usd", Currency.Type}, {"priority_score", type number}})
