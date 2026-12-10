-- =====================================================================
-- 02_kpi_views.sql
-- Business logic layer: profit, advertising, inventory, listing and
-- competitor KPIs. Tables prefixed mart_ are materialised because the BI
-- tools read them directly; v_ objects are views.
--
-- Profit definition (order-date basis, per SKU per day):
--   net_sales      = gross_sales - promotions - refunds
--   amazon_fees    = referral + FBA fulfilment + refund admin + storage
--                    + aged inventory + inbound placement fees
--   cogs           = shipped units x landed cost - restocked returns x cost
--   contribution   = net_sales - amazon_fees - cogs           (before ads)
--   net_profit     = contribution - ad_spend
-- =====================================================================

DROP VIEW IF EXISTS v_as_of;
CREATE VIEW v_as_of AS
SELECT client_id, MAX(order_date) AS as_of_date FROM fact_order_line GROUP BY client_id;

-- ---------------------------------------------------------------------
-- Daily SKU P&L (grain: client x sku x day) -- the core profit mart
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS mart_daily_sku_pnl;
CREATE TABLE mart_daily_sku_pnl AS
WITH grid AS (
    SELECT p.client_id, p.sku, d.date_key AS date, p.unit_landed_cost
    FROM dim_product p
    JOIN dim_date d ON d.date_key BETWEEN '2025-12-01' AND (SELECT MAX(as_of_date) FROM v_as_of)
),
ord AS (
    SELECT client_id, sku, order_date AS date,
           SUM(CASE WHEN order_status = 'Shipped' THEN quantity ELSE 0 END) AS units,
           COUNT(DISTINCT CASE WHEN order_status = 'Shipped' THEN order_id END) AS orders
    FROM fact_order_line GROUP BY 1, 2, 3
),
fee AS (
    SELECT client_id, sku, order_date AS date,
           SUM(CASE WHEN fee_category = 'gross_sales'        THEN amount ELSE 0 END) AS gross_sales,
           -SUM(CASE WHEN fee_category = 'promotions'        THEN amount ELSE 0 END) AS promotions,
           -SUM(CASE WHEN fee_category = 'refunds'           THEN amount ELSE 0 END) AS refunds,
           -SUM(CASE WHEN fee_category = 'referral_fees'     THEN amount ELSE 0 END) AS referral_fees,
           -SUM(CASE WHEN fee_category = 'fba_fees'          THEN amount ELSE 0 END) AS fba_fees,
           -SUM(CASE WHEN fee_category = 'refund_fees'       THEN amount ELSE 0 END) AS refund_fees,
           -SUM(CASE WHEN fee_category IN ('storage_fees', 'aged_inventory_fees') THEN amount ELSE 0 END) AS storage_fees,
           -SUM(CASE WHEN fee_category IN ('inbound_fees', 'other_fees') THEN amount ELSE 0 END) AS other_fees
    FROM fact_settlement WHERE sku IS NOT NULL GROUP BY 1, 2, 3
),
ret AS (
    SELECT client_id, sku, return_date AS date, SUM(quantity) AS returned_units,
           SUM(CASE WHEN is_sellable = 1 THEN quantity ELSE 0 END) AS restocked_units
    FROM fact_return GROUP BY 1, 2, 3
),
ads AS (
    SELECT client_id, sku, date, SUM(spend) AS ad_spend, SUM(ad_sales) AS ad_sales,
           SUM(clicks) AS ad_clicks, SUM(impressions) AS ad_impressions, SUM(ad_orders) AS ad_orders
    FROM fact_ads_target_daily GROUP BY 1, 2, 3
),
trf AS (
    SELECT client_id, sku, date, sessions, page_views FROM fact_traffic_daily
)
SELECT g.client_id, g.sku, g.date,
       COALESCE(o.units, 0)          AS units,
       COALESCE(o.orders, 0)         AS orders,
       COALESCE(t.sessions, 0)       AS sessions,
       COALESCE(f.gross_sales, 0)    AS gross_sales,
       COALESCE(f.promotions, 0)     AS promotions,
       COALESCE(f.refunds, 0)        AS refunds,
       COALESCE(f.gross_sales, 0) - COALESCE(f.promotions, 0) - COALESCE(f.refunds, 0) AS net_sales,
       COALESCE(f.referral_fees, 0)  AS referral_fees,
       COALESCE(f.fba_fees, 0)       AS fba_fees,
       COALESCE(f.refund_fees, 0)    AS refund_fees,
       COALESCE(f.storage_fees, 0)   AS storage_fees,
       COALESCE(f.other_fees, 0)     AS other_fees,
       COALESCE(f.referral_fees, 0) + COALESCE(f.fba_fees, 0) + COALESCE(f.refund_fees, 0)
         + COALESCE(f.storage_fees, 0) + COALESCE(f.other_fees, 0) AS amazon_fees,
       COALESCE(r.returned_units, 0) AS returned_units,
       ROUND((COALESCE(o.units, 0) - COALESCE(r.restocked_units, 0)) * g.unit_landed_cost, 2) AS cogs,
       COALESCE(a.ad_spend, 0)       AS ad_spend,
       COALESCE(a.ad_sales, 0)       AS ad_sales,
       COALESCE(a.ad_clicks, 0)      AS ad_clicks,
       COALESCE(a.ad_impressions, 0) AS ad_impressions,
       COALESCE(a.ad_orders, 0)      AS ad_orders
FROM grid g
LEFT JOIN ord o ON o.client_id = g.client_id AND o.sku = g.sku AND o.date = g.date
LEFT JOIN fee f ON f.client_id = g.client_id AND f.sku = g.sku AND f.date = g.date
LEFT JOIN ret r ON r.client_id = g.client_id AND r.sku = g.sku AND r.date = g.date
LEFT JOIN ads a ON a.client_id = g.client_id AND a.sku = g.sku AND a.date = g.date
LEFT JOIN trf t ON t.client_id = g.client_id AND t.sku = g.sku AND t.date = g.date;

ALTER TABLE mart_daily_sku_pnl ADD COLUMN contribution REAL;
ALTER TABLE mart_daily_sku_pnl ADD COLUMN net_profit REAL;
UPDATE mart_daily_sku_pnl SET contribution = ROUND(net_sales - amazon_fees - cogs, 2),
                              net_profit   = ROUND(net_sales - amazon_fees - cogs - ad_spend, 2);
CREATE INDEX ix_mdsp ON mart_daily_sku_pnl(client_id, sku, date);

-- ---------------------------------------------------------------------
-- Daily / weekly / monthly business P&L
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS v_pnl_daily;
CREATE VIEW v_pnl_daily AS
SELECT client_id, date, SUM(units) units, SUM(orders) orders, SUM(sessions) sessions,
       ROUND(SUM(gross_sales), 2) gross_sales, ROUND(SUM(net_sales), 2) net_sales,
       ROUND(SUM(amazon_fees), 2) amazon_fees, ROUND(SUM(cogs), 2) cogs, ROUND(SUM(ad_spend), 2) ad_spend,
       ROUND(SUM(net_profit), 2) net_profit,
       ROUND(SUM(net_profit) / NULLIF(SUM(net_sales), 0), 4) net_margin,
       ROUND(SUM(ad_spend) / NULLIF(SUM(gross_sales), 0), 4) tacos
FROM mart_daily_sku_pnl GROUP BY client_id, date;

DROP VIEW IF EXISTS v_pnl_weekly;
CREATE VIEW v_pnl_weekly AS
SELECT m.client_id, d.week_start, SUM(units) units, ROUND(SUM(gross_sales), 2) gross_sales,
       ROUND(SUM(net_sales), 2) net_sales, ROUND(SUM(amazon_fees), 2) amazon_fees, ROUND(SUM(cogs), 2) cogs,
       ROUND(SUM(ad_spend), 2) ad_spend, ROUND(SUM(net_profit), 2) net_profit,
       ROUND(SUM(net_profit) / NULLIF(SUM(net_sales), 0), 4) net_margin
FROM mart_daily_sku_pnl m JOIN dim_date d ON d.date_key = m.date
GROUP BY m.client_id, d.week_start;

DROP VIEW IF EXISTS v_pnl_monthly;
CREATE VIEW v_pnl_monthly AS
SELECT client_id, substr(date, 1, 7) AS year_month,
       SUM(units) units, ROUND(SUM(gross_sales), 2) gross_sales, ROUND(SUM(promotions), 2) promotions,
       ROUND(SUM(refunds), 2) refunds, ROUND(SUM(net_sales), 2) net_sales,
       ROUND(SUM(referral_fees), 2) referral_fees, ROUND(SUM(fba_fees), 2) fba_fees,
       ROUND(SUM(storage_fees), 2) storage_fees, ROUND(SUM(refund_fees + other_fees), 2) other_amazon_fees,
       ROUND(SUM(cogs), 2) cogs, ROUND(SUM(ad_spend), 2) ad_spend, ROUND(SUM(net_profit), 2) net_profit,
       ROUND(SUM(net_profit) / NULLIF(SUM(net_sales), 0), 4) net_margin,
       ROUND(SUM(ad_spend) / NULLIF(SUM(gross_sales), 0), 4) tacos
FROM mart_daily_sku_pnl GROUP BY client_id, substr(date, 1, 7);

-- ---------------------------------------------------------------------
-- Product profitability for rolling windows (L30, L90, L365)
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS v_product_profitability;
CREATE VIEW v_product_profitability AS
WITH w(period, days) AS (VALUES ('L30', 30), ('L90', 90), ('L365', 365))
SELECT m.client_id, w.period, m.sku, p.product_name, p.category,
       SUM(m.units) units, ROUND(SUM(m.gross_sales), 2) gross_sales, ROUND(SUM(m.net_sales), 2) net_sales,
       ROUND(SUM(m.amazon_fees), 2) amazon_fees, ROUND(SUM(m.cogs), 2) cogs, ROUND(SUM(m.ad_spend), 2) ad_spend,
       ROUND(SUM(m.contribution), 2) contribution, ROUND(SUM(m.net_profit), 2) net_profit,
       ROUND(SUM(m.net_profit) / NULLIF(SUM(m.net_sales), 0), 4) net_margin,
       ROUND(SUM(m.net_profit) / NULLIF(SUM(m.units), 0), 2) profit_per_unit,
       ROUND(SUM(m.ad_spend) / NULLIF(SUM(m.gross_sales), 0), 4) tacos,
       ROUND(1.0 * SUM(m.returned_units) / NULLIF(SUM(m.units), 0), 4) return_rate,
       ROUND(SUM(m.amazon_fees) / NULLIF(SUM(m.gross_sales), 0), 4) fee_pct_of_sales
FROM mart_daily_sku_pnl m
JOIN v_as_of a ON a.client_id = m.client_id
CROSS JOIN w
JOIN dim_product p ON p.client_id = m.client_id AND p.sku = m.sku
WHERE m.date > date(a.as_of_date, '-' || w.days || ' days')
GROUP BY m.client_id, w.period, m.sku;

-- ---------------------------------------------------------------------
-- Advertising KPIs
--   CTR = clicks / impressions        CPC  = spend / clicks
--   CVR = ad orders / clicks          ACOS = spend / ad sales
--   ROAS = ad sales / spend           TACOS = ad spend / total sales
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS v_campaign_performance;
CREATE VIEW v_campaign_performance AS
WITH w(period, days) AS (VALUES ('L30', 30), ('L90', 90), ('L365', 365))
SELECT f.client_id, w.period, f.campaign_id, c.campaign_name, c.targeting_type, c.sku, c.daily_budget,
       SUM(impressions) impressions, SUM(clicks) clicks, ROUND(SUM(spend), 2) spend,
       SUM(ad_orders) ad_orders, ROUND(SUM(ad_sales), 2) ad_sales,
       ROUND(1.0 * SUM(clicks) / NULLIF(SUM(impressions), 0), 4) ctr,
       ROUND(SUM(spend) / NULLIF(SUM(clicks), 0), 2) cpc,
       ROUND(1.0 * SUM(ad_orders) / NULLIF(SUM(clicks), 0), 4) cvr,
       ROUND(SUM(spend) / NULLIF(SUM(ad_sales), 0), 4) acos,
       ROUND(SUM(ad_sales) / NULLIF(SUM(spend), 0), 2) roas
FROM fact_ads_target_daily f
JOIN v_as_of a ON a.client_id = f.client_id
CROSS JOIN w
JOIN (SELECT DISTINCT client_id, campaign_id, campaign_name, targeting_type, sku, daily_budget FROM dim_campaign) c
  ON c.client_id = f.client_id AND c.campaign_id = f.campaign_id
WHERE f.date > date(a.as_of_date, '-' || w.days || ' days')
GROUP BY f.client_id, w.period, f.campaign_id;

DROP VIEW IF EXISTS v_target_performance_l30;
CREATE VIEW v_target_performance_l30 AS
SELECT f.client_id, f.campaign_id, c.campaign_name, f.target_id, f.keyword_text, f.match_type, f.sku,
       SUM(impressions) impressions, SUM(clicks) clicks, ROUND(SUM(spend), 2) spend,
       SUM(ad_orders) ad_orders, ROUND(SUM(ad_sales), 2) ad_sales,
       ROUND(1.0 * SUM(clicks) / NULLIF(SUM(impressions), 0), 4) ctr,
       ROUND(SUM(spend) / NULLIF(SUM(clicks), 0), 2) cpc,
       ROUND(1.0 * SUM(ad_orders) / NULLIF(SUM(clicks), 0), 4) cvr,
       ROUND(SUM(spend) / NULLIF(SUM(ad_sales), 0), 4) acos,
       ROUND(SUM(ad_sales) / NULLIF(SUM(spend), 0), 2) roas
FROM fact_ads_target_daily f
JOIN v_as_of a ON a.client_id = f.client_id
JOIN (SELECT DISTINCT client_id, campaign_id, campaign_name FROM dim_campaign) c
  ON c.client_id = f.client_id AND c.campaign_id = f.campaign_id
WHERE f.date > date(a.as_of_date, '-30 days')
GROUP BY f.client_id, f.target_id;

DROP VIEW IF EXISTS v_tacos_monthly;
CREATE VIEW v_tacos_monthly AS
SELECT client_id, sku, substr(date, 1, 7) year_month, ROUND(SUM(ad_spend), 2) ad_spend,
       ROUND(SUM(gross_sales), 2) total_sales, ROUND(SUM(ad_sales), 2) ad_sales,
       ROUND(SUM(ad_spend) / NULLIF(SUM(gross_sales), 0), 4) tacos,
       ROUND(SUM(ad_spend) / NULLIF(SUM(ad_sales), 0), 4) acos,
       ROUND(1 - SUM(ad_sales) / NULLIF(SUM(gross_sales), 0), 4) organic_share
FROM mart_daily_sku_pnl GROUP BY client_id, sku, substr(date, 1, 7);

-- Search terms (last 90 days): wasted spend, negatives and harvest candidates.
-- Break-even ACOS = contribution margin before ads / price.
DROP VIEW IF EXISTS v_search_term_analysis;
CREATE VIEW v_search_term_analysis AS
WITH be AS (
    SELECT client_id, sku, SUM(contribution) / NULLIF(SUM(net_sales), 0) AS breakeven_acos
    FROM mart_daily_sku_pnl GROUP BY client_id, sku
),
st AS (
    SELECT s.client_id, s.sku, s.campaign_id, s.keyword_text, s.match_type, s.customer_search_term,
           SUM(impressions) impressions, SUM(clicks) clicks, ROUND(SUM(spend), 2) spend,
           SUM(ad_orders) ad_orders, ROUND(SUM(ad_sales), 2) ad_sales
    FROM fact_search_term_weekly s
    JOIN v_as_of a ON a.client_id = s.client_id
    WHERE s.week_start > date(a.as_of_date, '-90 days')
    GROUP BY s.client_id, s.sku, s.campaign_id, s.target_id, s.customer_search_term
)
SELECT st.*, c.campaign_name,
       ROUND(spend / NULLIF(ad_sales, 0), 4) acos,
       ROUND(1.0 * ad_orders / NULLIF(clicks, 0), 4) cvr,
       ROUND(be.breakeven_acos, 4) breakeven_acos,
       CASE WHEN ad_orders = 0 AND clicks >= 10 THEN 1 ELSE 0 END AS is_wasted_spend,
       CASE WHEN ad_orders = 0 AND clicks >= 12 THEN 'Add as negative exact'
            WHEN ad_orders > 0 AND spend / ad_sales > 1.5 * be.breakeven_acos AND clicks >= 15 THEN 'Lower bid / negative phrase'
            WHEN ad_orders >= 3 AND spend / ad_sales < be.breakeven_acos * 0.8 AND match_type <> 'EXACT'
                 THEN 'Harvest to exact campaign'
            ELSE 'Monitor' END AS recommendation
FROM st
JOIN be ON be.client_id = st.client_id AND be.sku = st.sku
JOIN (SELECT DISTINCT client_id, campaign_id, campaign_name FROM dim_campaign) c
  ON c.client_id = st.client_id AND c.campaign_id = st.campaign_id;

-- ---------------------------------------------------------------------
-- Inventory health (latest snapshot)
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS v_inventory_health;
CREATE VIEW v_inventory_health AS
WITH vel AS (
    SELECT m.client_id, m.sku, SUM(m.units) / 30.0 AS avg_daily_units_l30
    FROM mart_daily_sku_pnl m JOIN v_as_of a ON a.client_id = m.client_id
    WHERE m.date > date(a.as_of_date, '-30 days') GROUP BY m.client_id, m.sku
),
inv AS (
    SELECT i.* FROM fact_inventory_daily i JOIN v_as_of a ON a.client_id = i.client_id AND i.date = a.as_of_date
)
SELECT inv.client_id, inv.sku, p.product_name, inv.fulfillable_units, inv.inbound_units, inv.reserved_units,
       inv.age_181_plus, ROUND(vel.avg_daily_units_l30, 2) avg_daily_units_l30,
       ROUND(inv.fulfillable_units / NULLIF(vel.avg_daily_units_l30, 0), 1) AS days_of_cover,
       ROUND((inv.fulfillable_units + inv.inbound_units) / NULLIF(vel.avg_daily_units_l30, 0), 1) AS days_of_cover_incl_inbound,
       p.lead_time_days,
       CAST(ROUND(vel.avg_daily_units_l30 * (p.lead_time_days + 14)) AS INT) AS reorder_point_units,
       ROUND(inv.fulfillable_units * p.unit_landed_cost, 2) AS inventory_value_at_cost,
       CASE WHEN inv.fulfillable_units = 0 THEN 'OUT OF STOCK'
            WHEN (inv.fulfillable_units + inv.inbound_units) / NULLIF(vel.avg_daily_units_l30, 0) < p.lead_time_days THEN 'REORDER NOW'
            WHEN inv.fulfillable_units / NULLIF(vel.avg_daily_units_l30, 0) > 150 OR inv.age_181_plus > 0 THEN 'OVERSTOCK'
            ELSE 'HEALTHY' END AS stock_status
FROM inv
JOIN vel ON vel.client_id = inv.client_id AND vel.sku = inv.sku
JOIN dim_product p ON p.client_id = inv.client_id AND p.sku = inv.sku;

-- ---------------------------------------------------------------------
-- Listings & SEO
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS v_keyword_coverage;
CREATE VIEW v_keyword_coverage AS
SELECT k.client_id, k.sku, k.keyword, k.search_volume_monthly, k.relevance_score,
       CASE WHEN instr(lower(l.title), k.keyword) > 0 THEN 1 ELSE 0 END AS in_title,
       CASE WHEN instr(lower(COALESCE(l.bullet_1, '') || ' ' || COALESCE(l.bullet_2, '') || ' ' || COALESCE(l.bullet_3, '') || ' ' || COALESCE(l.bullet_4, '') || ' ' || COALESCE(l.bullet_5, '')), k.keyword) > 0 THEN 1 ELSE 0 END AS in_bullets,
       CASE WHEN instr(lower(COALESCE(l.backend_search_terms, '')), k.keyword) > 0 THEN 1 ELSE 0 END AS in_backend
FROM stg_keyword_universe k
JOIN stg_listings l ON l.client_id = k.client_id AND l.sku = k.sku;

DROP VIEW IF EXISTS v_missing_keywords;
CREATE VIEW v_missing_keywords AS
SELECT c.*, r.organic_rank AS latest_rank, r.is_indexed
FROM v_keyword_coverage c
LEFT JOIN fact_keyword_rank_weekly r
       ON r.client_id = c.client_id AND r.sku = c.sku AND r.keyword = c.keyword
      AND r.week_start = (SELECT MAX(week_start) FROM fact_keyword_rank_weekly x WHERE x.client_id = c.client_id)
WHERE c.in_title = 0 AND c.in_bullets = 0 AND c.in_backend = 0 AND c.relevance_score >= 0.8;

-- Listing quality score (0-100). Weights reflect what moves conversion on Amazon.
DROP VIEW IF EXISTS v_listing_quality;
CREATE VIEW v_listing_quality AS
WITH cov AS (
    SELECT client_id, sku,
           SUM(CASE WHEN in_title + in_bullets + in_backend > 0 THEN search_volume_monthly * relevance_score ELSE 0 END)
             / SUM(search_volume_monthly * relevance_score) AS keyword_coverage
    FROM v_keyword_coverage WHERE relevance_score >= 0.8 GROUP BY client_id, sku
),
base AS (
    SELECT l.client_id, l.sku, length(l.title) title_length,
           (COALESCE(l.bullet_1, '') <> '') + (COALESCE(l.bullet_2, '') <> '') + (COALESCE(l.bullet_3, '') <> '') + (COALESCE(l.bullet_4, '') <> '') + (COALESCE(l.bullet_5, '') <> '') AS bullet_count,
           l.description_length, l.image_count,
           CASE WHEN l.has_video IN (1, 'True', 'true') THEN 1 ELSE 0 END has_video,
           CASE WHEN l.has_aplus_content IN (1, 'True', 'true') THEN 1 ELSE 0 END has_aplus,
           l.star_rating, l.review_count, cov.keyword_coverage
    FROM stg_listings l JOIN cov ON cov.client_id = l.client_id AND cov.sku = l.sku
)
SELECT b.*,
       ROUND(
         15 * MIN(b.title_length / 80.0, 1)               -- title uses the space (80+ chars)
       + 10 * (b.bullet_count / 5.0)                       -- all 5 bullets
       + 15 * MIN(b.image_count / 7.0, 1)                  -- 7+ images
       + 5  * b.has_video
       + 10 * b.has_aplus
       + 5  * MIN(b.description_length / 1000.0, 1)
       + 15 * MAX(MIN((b.star_rating - 3.5) / 1.2, 1), 0)  -- 4.7+ scores full
       + 5  * MIN(b.review_count / 1000.0, 1)
       + 20 * b.keyword_coverage, 1) AS listing_score
FROM base b;

DROP VIEW IF EXISTS v_keyword_rank_trend;
CREATE VIEW v_keyword_rank_trend AS
WITH r AS (
    SELECT client_id, sku, keyword, week_start, organic_rank, search_volume_monthly,
           ROW_NUMBER() OVER (PARTITION BY client_id, sku, keyword ORDER BY week_start DESC) rn
    FROM fact_keyword_rank_weekly
)
SELECT cur.client_id, cur.sku, cur.keyword, cur.search_volume_monthly, cur.organic_rank AS rank_now,
       old.organic_rank AS rank_12w_ago, cur.organic_rank - old.organic_rank AS rank_change
FROM r cur LEFT JOIN r old ON old.client_id = cur.client_id AND old.sku = cur.sku AND old.keyword = cur.keyword AND old.rn = 13
WHERE cur.rn = 1;

-- ---------------------------------------------------------------------
-- Competitors (latest week)
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS v_competitor_price_gap;
CREATE VIEW v_competitor_price_gap AS
WITH latest AS (
    SELECT c.* FROM fact_competitor_price_weekly c
    WHERE c.week_start = (SELECT MAX(week_start) FROM fact_competitor_price_weekly x WHERE x.client_id = c.client_id)
)
SELECT client_id, sku, MAX(our_price) our_price, MIN(competitor_price) min_competitor_price,
       ROUND(AVG(competitor_price), 2) avg_competitor_price,
       ROUND((MAX(our_price) - MIN(competitor_price)) / MIN(competitor_price), 4) AS premium_vs_cheapest,
       (SELECT competitor_brand FROM latest l2 WHERE l2.client_id = latest.client_id AND l2.sku = latest.sku
         ORDER BY competitor_price LIMIT 1) AS cheapest_competitor
FROM latest GROUP BY client_id, sku;

-- ---------------------------------------------------------------------
-- "Why did sales change?"  Last 8 weeks vs the 8 weeks before, split into
-- traffic (sessions), conversion (units / session) and price effects
-- (revenue = sessions x conversion x avg price). Each SKU is also compared
-- with the whole account so seasonality (e.g. Q4) is not mistaken for growth.
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS v_sales_change_drivers;
CREATE VIEW v_sales_change_drivers AS
WITH p AS (
    SELECT m.client_id, m.sku,
           SUM(CASE WHEN m.date >  date(a.as_of_date, '-56 days') THEN gross_sales END) rev_cur,
           SUM(CASE WHEN m.date <= date(a.as_of_date, '-56 days') THEN gross_sales END) rev_prev,
           SUM(CASE WHEN m.date >  date(a.as_of_date, '-56 days') THEN sessions END) ses_cur,
           SUM(CASE WHEN m.date <= date(a.as_of_date, '-56 days') THEN sessions END) ses_prev,
           SUM(CASE WHEN m.date >  date(a.as_of_date, '-56 days') THEN units END) u_cur,
           SUM(CASE WHEN m.date <= date(a.as_of_date, '-56 days') THEN units END) u_prev,
           SUM(CASE WHEN m.date >  date(a.as_of_date, '-56 days') THEN net_profit END) np_cur,
           SUM(CASE WHEN m.date <= date(a.as_of_date, '-56 days') THEN net_profit END) np_prev
    FROM mart_daily_sku_pnl m JOIN v_as_of a ON a.client_id = m.client_id
    WHERE m.date > date(a.as_of_date, '-112 days')
    GROUP BY m.client_id, m.sku
),
acct AS (
    SELECT client_id, SUM(rev_cur) / SUM(rev_prev) - 1 AS acct_rev_chg,
           (1.0 * SUM(u_cur) / SUM(ses_cur)) / (1.0 * SUM(u_prev) / SUM(ses_prev)) - 1 AS acct_conv_chg,
           1.0 * SUM(ses_cur) / SUM(ses_prev) - 1 AS acct_ses_chg
    FROM p GROUP BY client_id
),
oos AS (
    SELECT i.client_id, i.sku, SUM(CASE WHEN i.fulfillable_units = 0 THEN 1 ELSE 0 END) AS oos_days_l56
    FROM fact_inventory_daily i JOIN v_as_of a ON a.client_id = i.client_id
    WHERE i.date > date(a.as_of_date, '-56 days') GROUP BY i.client_id, i.sku
)
SELECT p.client_id, p.sku, ROUND(rev_cur, 2) revenue_l56, ROUND(rev_prev, 2) revenue_prior_56,
       ROUND(rev_cur / NULLIF(rev_prev, 0) - 1, 4) revenue_change_pct,
       ROUND(1.0 * ses_cur / NULLIF(ses_prev, 0) - 1, 4) sessions_change_pct,
       ROUND((1.0 * u_cur / NULLIF(ses_cur, 0)) / NULLIF(1.0 * u_prev / NULLIF(ses_prev, 0), 0) - 1, 4) conversion_change_pct,
       ROUND((rev_cur / NULLIF(u_cur, 0)) / NULLIF(rev_prev / NULLIF(u_prev, 0), 0) - 1, 4) avg_price_change_pct,
       ROUND(acct.acct_rev_chg, 4) account_revenue_change_pct,
       ROUND((1 + rev_cur / NULLIF(rev_prev, 0) - 1) / (1 + acct.acct_rev_chg) - 1, 4) revenue_vs_account_pct,
       ROUND((1.0 + 1.0 * ses_cur / NULLIF(ses_prev, 0) - 1) / (1 + acct.acct_ses_chg) - 1, 4) sessions_vs_account_pct,
       ROUND((1.0 * u_cur / NULLIF(ses_cur, 0)) / NULLIF(1.0 * u_prev / NULLIF(ses_prev, 0), 0) / (1 + acct.acct_conv_chg) - 1, 4) conversion_vs_account_pct,
       oos.oos_days_l56,
       ROUND(np_cur, 2) profit_l56, ROUND(np_prev, 2) profit_prior_56
FROM p JOIN acct ON acct.client_id = p.client_id
LEFT JOIN oos ON oos.client_id = p.client_id AND oos.sku = p.sku;

DROP VIEW IF EXISTS v_returns_by_reason;
CREATE VIEW v_returns_by_reason AS
SELECT r.client_id, r.sku, r.reason, COUNT(*) returned_units,
       ROUND(1.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY r.client_id, r.sku), 4) share_of_sku_returns
FROM fact_return r JOIN v_as_of a ON a.client_id = r.client_id
WHERE r.return_date > date(a.as_of_date, '-90 days')
GROUP BY r.client_id, r.sku, r.reason;
