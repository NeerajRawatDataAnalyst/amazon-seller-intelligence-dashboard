-- =====================================================================
-- 01_star_schema.sql
-- Builds the star schema from staging tables (stg_*), which are loaded
-- 1:1 from the SP-API / Amazon Ads shaped CSV files.
-- Dialect: SQLite 3.35+ (window functions). Ports to Postgres / BigQuery /
-- Snowflake / Fabric Warehouse with only date-function changes.
-- Grain is noted on every fact table. Every table carries client_id so the
-- same warehouse serves several sellers (multi-tenant).
-- =====================================================================

DROP TABLE IF EXISTS dim_date;
CREATE TABLE dim_date AS
WITH RECURSIVE d(dt) AS (
    SELECT '2025-11-01'
    UNION ALL
    SELECT date(dt, '+1 day') FROM d WHERE dt < '2027-03-31'
)
SELECT dt                                        AS date_key,
       CAST(strftime('%Y', dt) AS INT)           AS year,
       CAST(strftime('%m', dt) AS INT)           AS month,
       strftime('%Y-%m', dt)                     AS year_month,
       date(dt, 'weekday 1', '-7 days')          AS week_start,   -- Monday
       CAST(strftime('%w', dt) AS INT)           AS weekday_num,  -- 0 = Sunday
       CASE CAST(strftime('%w', dt) AS INT) WHEN 0 THEN 'Sun' WHEN 1 THEN 'Mon' WHEN 2 THEN 'Tue'
            WHEN 3 THEN 'Wed' WHEN 4 THEN 'Thu' WHEN 5 THEN 'Fri' ELSE 'Sat' END AS weekday_name,
       'Q' || ((CAST(strftime('%m', dt) AS INT) + 2) / 3) AS quarter
FROM d;
-- fix week_start for Mondays (weekday 1 already lands on the same day)
UPDATE dim_date SET week_start = date_key WHERE weekday_num = 1;

DROP TABLE IF EXISTS dim_client;
CREATE TABLE dim_client (client_id TEXT PRIMARY KEY, client_name TEXT, bi_tool TEXT);
INSERT INTO dim_client VALUES
    ('client_a', 'Northpeak Home & Kitchen', 'Tableau'),
    ('client_b', 'Lumora Pet Supplies',      'Power BI');

DROP TABLE IF EXISTS dim_product;
CREATE TABLE dim_product AS
SELECT p.client_id, p.sku, p.asin, p.brand, p.product_name, p.category,
       p.list_price, p.unit_landed_cost, p.fba_fee_per_unit, p.referral_fee_pct,
       p.cubic_feet, p.lead_time_days,
       l.title, l.image_count, l.has_video, l.has_aplus_content, l.star_rating, l.review_count
FROM stg_products p
LEFT JOIN stg_listings l ON l.client_id = p.client_id AND l.sku = p.sku;

DROP TABLE IF EXISTS dim_campaign;
CREATE TABLE dim_campaign AS
SELECT c.client_id, c.campaign_id, c.campaign_name, c.campaign_type, c.targeting_type,
       c.daily_budget, c.state, g.ad_group_id, g.ad_group_name, g.default_bid, g.sku
FROM stg_ads_campaigns c
JOIN stg_ads_ad_groups g ON g.client_id = c.client_id AND g.campaign_id = c.campaign_id;

-- Grain: one order line (order_id + sku)
DROP TABLE IF EXISTS fact_order_line;
CREATE TABLE fact_order_line AS
SELECT client_id, amazon_order_id AS order_id, substr(purchase_date, 1, 10) AS order_date,
       sku, asin, order_status, quantity,
       item_price AS gross_sales, item_promotion_discount AS promo_discount, ship_state
FROM stg_orders;
CREATE INDEX ix_fol ON fact_order_line(client_id, sku, order_date);

-- Grain: one settlement line. fee_category groups Amazon's amount descriptions.
DROP TABLE IF EXISTS fact_settlement;
CREATE TABLE fact_settlement AS
SELECT s.client_id, s.settlement_id, s.posted_date, s.order_id, s.sku, s.transaction_type,
       s.amount_type, s.amount_description, s.quantity, s.amount,
       COALESCE(o.order_date, s.posted_date) AS order_date,
       CASE
         WHEN s.transaction_type = 'Order'  AND s.amount_description = 'Principal' AND s.amount_type = 'ItemPrice' THEN 'gross_sales'
         WHEN s.transaction_type = 'Order'  AND s.amount_type = 'Promotion'               THEN 'promotions'
         WHEN s.transaction_type = 'Order'  AND s.amount_description = 'Commission'        THEN 'referral_fees'
         WHEN s.transaction_type = 'Order'  AND s.amount_description = 'FBAPerUnitFulfillmentFee' THEN 'fba_fees'
         WHEN s.transaction_type = 'Refund' AND s.amount_type = 'ItemPrice'               THEN 'refunds'
         WHEN s.transaction_type = 'Refund'                                              THEN 'refund_fees'
         WHEN s.amount_description = 'Storage Fee'                                       THEN 'storage_fees'
         WHEN s.amount_description = 'AgedInventorySurcharge'                            THEN 'aged_inventory_fees'
         WHEN s.amount_description = 'Inbound Transportation Fee'                        THEN 'inbound_fees'
         ELSE 'other_fees' END AS fee_category
FROM stg_settlement s
LEFT JOIN (SELECT DISTINCT client_id, order_id, order_date FROM fact_order_line) o
       ON o.client_id = s.client_id AND o.order_id = s.order_id AND s.transaction_type = 'Order';
CREATE INDEX ix_fs ON fact_settlement(client_id, sku, order_date);

-- Grain: one returned unit
DROP TABLE IF EXISTS fact_return;
CREATE TABLE fact_return AS
SELECT client_id, return_date, order_id, sku, quantity, reason, detailed_disposition,
       CASE WHEN detailed_disposition = 'SELLABLE' THEN 1 ELSE 0 END AS is_sellable, customer_comments
FROM stg_returns;

-- Grain: target (keyword / auto target) x day
DROP TABLE IF EXISTS fact_ads_target_daily;
CREATE TABLE fact_ads_target_daily AS
SELECT a.client_id, a.date, a.campaign_id, a.ad_group_id, a.target_id, a.keyword_text, a.match_type,
       g.sku, a.impressions, a.clicks, a.cost AS spend,
       a.attributed_orders_7d AS ad_orders, a.attributed_units_7d AS ad_units, a.attributed_sales_7d AS ad_sales
FROM stg_ads_keyword_daily a
JOIN stg_ads_ad_groups g ON g.client_id = a.client_id AND g.ad_group_id = a.ad_group_id;
CREATE INDEX ix_fad ON fact_ads_target_daily(client_id, sku, date);

-- Grain: target x customer search term x week
DROP TABLE IF EXISTS fact_search_term_weekly;
CREATE TABLE fact_search_term_weekly AS
SELECT s.client_id, s.week_start, s.campaign_id, s.ad_group_id, s.target_id, s.keyword_text, s.match_type,
       s.customer_search_term, g.sku, s.impressions, s.clicks, s.cost AS spend,
       s.attributed_orders_7d AS ad_orders, s.attributed_sales_7d AS ad_sales
FROM stg_ads_search_terms_weekly s
JOIN stg_ads_ad_groups g ON g.client_id = s.client_id AND g.ad_group_id = s.ad_group_id;

-- Grain: sku x day
DROP TABLE IF EXISTS fact_inventory_daily;
CREATE TABLE fact_inventory_daily AS
SELECT client_id, snapshot_date AS date, sku, your_price, afn_fulfillable_quantity AS fulfillable_units,
       afn_reserved_quantity AS reserved_units, afn_inbound_shipped_quantity + afn_inbound_working_quantity AS inbound_units,
       afn_unsellable_quantity AS unsellable_units, inv_age_0_to_90_days AS age_0_90,
       inv_age_91_to_180_days AS age_91_180, inv_age_181_to_365_days + inv_age_365_plus_days AS age_181_plus
FROM stg_fba_inventory_daily;

-- Grain: sku x day (Business Report: Detail Page Sales and Traffic by Child Item)
DROP TABLE IF EXISTS fact_traffic_daily;
CREATE TABLE fact_traffic_daily AS
SELECT client_id, date, sku, sessions, page_views, buy_box_percentage, units_ordered,
       ordered_product_sales, unit_session_percentage
FROM stg_sales_traffic_daily;

-- Grain: sku x keyword x week
DROP TABLE IF EXISTS fact_keyword_rank_weekly;
CREATE TABLE fact_keyword_rank_weekly AS
SELECT client_id, week_start, sku, keyword, search_volume_monthly, organic_rank, sponsored_rank,
       CASE WHEN is_indexed IN (1, 'True', 'true') THEN 1 ELSE 0 END AS is_indexed
FROM stg_keyword_ranks_weekly;

-- Grain: sku x competitor x week
DROP TABLE IF EXISTS fact_competitor_price_weekly;
CREATE TABLE fact_competitor_price_weekly AS
SELECT client_id, week_start, sku, our_price, competitor_brand, competitor_asin, competitor_price,
       competitor_rating, competitor_reviews, competitor_bsr
FROM stg_competitor_prices_weekly;

-- ---------------------------------------------------------------------
-- v2 facts: placements, reviews, negative review themes
-- ---------------------------------------------------------------------
-- Grain: campaign x placement x week (Sponsored Products placement report)
DROP TABLE IF EXISTS fact_ads_placement_weekly;
CREATE TABLE fact_ads_placement_weekly AS
SELECT p.client_id, p.week_start, p.campaign_id, c.campaign_name, g.sku, p.placement,
       p.impressions, p.clicks, p.cost AS spend, p.attributed_orders_7d AS ad_orders, p.attributed_sales_7d AS ad_sales
FROM stg_ads_placement_weekly p
JOIN stg_ads_campaigns c ON c.client_id = p.client_id AND c.campaign_id = p.campaign_id
JOIN stg_ads_ad_groups g ON g.client_id = p.client_id AND g.campaign_id = p.campaign_id;

-- Grain: sku x week
DROP TABLE IF EXISTS fact_review_weekly;
CREATE TABLE fact_review_weekly AS
SELECT client_id, week_start, sku, new_reviews, new_negative_reviews, avg_new_rating, cumulative_reviews, star_rating
FROM stg_reviews_weekly;

-- Grain: one 1-2 star review, tagged with a theme (text classification output)
DROP TABLE IF EXISTS fact_negative_review;
CREATE TABLE fact_negative_review AS
SELECT client_id, review_date, sku, stars, theme FROM stg_negative_reviews;
