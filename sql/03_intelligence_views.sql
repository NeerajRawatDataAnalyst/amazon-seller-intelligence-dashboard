-- =====================================================================
-- 03_intelligence_views.sql
-- Inputs for the AI Business OS pages: fee breakdown, break-even price,
-- placements, competitor benchmark, keyword share, review trends.
-- =====================================================================

-- Fee, refund and return impact per SKU, last 90 days
DROP VIEW IF EXISTS v_fee_breakdown_l90;
CREATE VIEW v_fee_breakdown_l90 AS
SELECT m.client_id, m.sku, SUM(m.units) units, SUM(m.returned_units) returned_units,
       ROUND(SUM(m.gross_sales), 2) gross_sales, ROUND(SUM(m.promotions), 2) promotions, ROUND(SUM(m.refunds), 2) refunds,
       ROUND(SUM(m.net_sales), 2) net_sales, ROUND(SUM(m.referral_fees), 2) referral_fees, ROUND(SUM(m.fba_fees), 2) fba_fees,
       ROUND(SUM(m.refund_fees), 2) refund_fees, ROUND(SUM(m.storage_fees), 2) storage_fees, ROUND(SUM(m.other_fees), 2) inbound_other_fees,
       ROUND(SUM(m.cogs), 2) cogs, ROUND(SUM(m.ad_spend), 2) ad_spend, ROUND(SUM(m.net_profit), 2) net_profit,
       -- money lost to returns: refunded revenue + refund admin fees + landed cost of units that could not be resold
       ROUND(SUM(m.refunds) + SUM(m.refund_fees), 2) AS return_refund_cost
FROM mart_daily_sku_pnl m JOIN v_as_of a ON a.client_id = m.client_id
WHERE m.date > date(a.as_of_date, '-90 days')
GROUP BY m.client_id, m.sku;

-- Break-even price: the list price at which net profit per unit is zero,
-- holding unit costs, fee %, promo %, refund % and ad spend per unit constant.
DROP VIEW IF EXISTS v_break_even;
CREATE VIEW v_break_even AS
SELECT f.client_id, f.sku, p.list_price, p.unit_landed_cost, p.fba_fee_per_unit, p.referral_fee_pct,
       ROUND(f.promotions / NULLIF(f.gross_sales, 0), 4) promo_pct,
       ROUND(f.refunds / NULLIF(f.gross_sales, 0), 4) refund_pct,
       ROUND((f.storage_fees + f.inbound_other_fees + f.refund_fees) / NULLIF(f.units, 0), 2) other_fees_per_unit,
       ROUND(f.ad_spend / NULLIF(f.units, 0), 2) ad_spend_per_unit,
       ROUND(f.cogs / NULLIF(f.units, 0), 2) cogs_per_unit,
       ROUND((f.cogs / NULLIF(f.units, 0) + p.fba_fee_per_unit + (f.storage_fees + f.inbound_other_fees + f.refund_fees) / NULLIF(f.units, 0)
              + f.ad_spend / NULLIF(f.units, 0))
             / (1 - p.referral_fee_pct - f.promotions / NULLIF(f.gross_sales, 0) - f.refunds / NULLIF(f.gross_sales, 0)), 2) AS break_even_price,
       ROUND((f.cogs / NULLIF(f.units, 0) + p.fba_fee_per_unit + (f.storage_fees + f.inbound_other_fees + f.refund_fees) / NULLIF(f.units, 0))
             / (1 - p.referral_fee_pct - f.promotions / NULLIF(f.gross_sales, 0) - f.refunds / NULLIF(f.gross_sales, 0)), 2) AS break_even_price_no_ads
FROM v_fee_breakdown_l90 f JOIN dim_product p ON p.client_id = f.client_id AND p.sku = f.sku;

-- Placement performance, last 4 complete weeks
DROP VIEW IF EXISTS v_placement_performance;
CREATE VIEW v_placement_performance AS
SELECT client_id, campaign_id, campaign_name, sku, placement,
       SUM(impressions) impressions, SUM(clicks) clicks, ROUND(SUM(spend), 2) spend, SUM(ad_orders) ad_orders, ROUND(SUM(ad_sales), 2) ad_sales,
       ROUND(SUM(spend) / NULLIF(SUM(ad_sales), 0), 4) acos, ROUND(1.0 * SUM(ad_orders) / NULLIF(SUM(clicks), 0), 4) cvr,
       ROUND(SUM(spend) / NULLIF(SUM(clicks), 0), 2) cpc
FROM fact_ads_placement_weekly f
WHERE week_start > (SELECT date(MAX(week_start), '-28 days') FROM fact_ads_placement_weekly x WHERE x.client_id = f.client_id)
GROUP BY client_id, campaign_id, campaign_name, sku, placement;

-- Estimated organic click share on the tracked keyword set (rank -> CTR curve)
DROP VIEW IF EXISTS v_keyword_share_weekly;
CREATE VIEW v_keyword_share_weekly AS
SELECT client_id, sku, week_start,
       ROUND(SUM(search_volume_monthly * CASE WHEN organic_rank IS NULL THEN 0 WHEN organic_rank = 1 THEN .30 WHEN organic_rank = 2 THEN .16
                 WHEN organic_rank = 3 THEN .11 WHEN organic_rank <= 5 THEN .07 WHEN organic_rank <= 10 THEN .04
                 WHEN organic_rank <= 20 THEN .015 ELSE .005 END) / SUM(search_volume_monthly), 4) AS est_organic_click_share,
       SUM(CASE WHEN organic_rank <= 10 THEN 1 ELSE 0 END) keywords_top10, COUNT(*) keywords_tracked,
       SUM(is_indexed) keywords_indexed
FROM fact_keyword_rank_weekly GROUP BY client_id, sku, week_start;

-- Competitor benchmark (latest week vs 12 weeks earlier)
DROP VIEW IF EXISTS v_competitor_benchmark;
CREATE VIEW v_competitor_benchmark AS
WITH c AS (
    SELECT f.*, ROW_NUMBER() OVER (PARTITION BY client_id, sku, competitor_brand ORDER BY week_start DESC) rn
    FROM fact_competitor_price_weekly f
)
SELECT cur.client_id, cur.sku, cur.competitor_brand, cur.competitor_asin, cur.competitor_price, old.competitor_price AS price_12w_ago,
       cur.our_price, ROUND(cur.our_price / cur.competitor_price - 1, 4) AS our_premium,
       cur.competitor_rating, cur.competitor_reviews, cur.competitor_reviews - old.competitor_reviews AS review_growth_12w,
       cur.competitor_bsr
FROM c cur LEFT JOIN c old ON old.client_id = cur.client_id AND old.sku = cur.sku AND old.competitor_brand = cur.competitor_brand AND old.rn = 13
WHERE cur.rn = 1;

-- Our own rating / review trend by month
DROP VIEW IF EXISTS v_review_trend_monthly;
CREATE VIEW v_review_trend_monthly AS
SELECT client_id, sku, substr(week_start, 1, 7) year_month, SUM(new_reviews) new_reviews, SUM(new_negative_reviews) new_negative_reviews,
       ROUND(1.0 * SUM(new_negative_reviews) / NULLIF(SUM(new_reviews), 0), 4) negative_share,
       MAX(cumulative_reviews) cumulative_reviews, ROUND(AVG(star_rating), 2) star_rating
FROM fact_review_weekly GROUP BY client_id, sku, substr(week_start, 1, 7);

-- Refund trend by month (settlement basis)
DROP VIEW IF EXISTS v_refund_trend_monthly;
CREATE VIEW v_refund_trend_monthly AS
SELECT client_id, sku, substr(date, 1, 7) year_month, SUM(units) units, SUM(returned_units) returned_units,
       ROUND(SUM(refunds), 2) refunds, ROUND(SUM(gross_sales), 2) gross_sales,
       ROUND(SUM(refunds) / NULLIF(SUM(gross_sales), 0), 4) refund_rate
FROM mart_daily_sku_pnl GROUP BY client_id, sku, substr(date, 1, 7);
