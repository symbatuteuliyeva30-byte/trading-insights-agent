-- =====================================================================
-- Weekly Digital Trading Pack - BigQuery SQL
-- Dataset: Google Merchandise Store GA4 sample (public, free)
--   bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*
--   Covers 1 Nov 2020 - 31 Jan 2021 (includes Black Friday + Christmas peak)
-- Run each query in BigQuery, then "Save results" -> CSV (or connect
-- Power BI directly with the Google BigQuery connector).
-- Note: the data is obfuscated, so some values show '(not set)' or
-- '<Other>'. Mention this in your commentary - it shows data-quality awareness.
-- =====================================================================


-- ---------------------------------------------------------------------
-- QUERY 1: Weekly KPIs by country and device
-- Output -> kpi_weekly.csv  (main table for KPI tiles + market view)
-- ---------------------------------------------------------------------
WITH events AS (
  SELECT
    DATE_TRUNC(PARSE_DATE('%Y%m%d', event_date), WEEK(MONDAY)) AS week_start,
    geo.country AS country,
    device.category AS device,
    event_name,
    CONCAT(user_pseudo_id, '-',
      CAST((SELECT value.int_value FROM UNNEST(event_params)
            WHERE key = 'ga_session_id') AS STRING)) AS session_id,
    ecommerce.transaction_id AS transaction_id,
    ecommerce.purchase_revenue_in_usd AS revenue
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
)
SELECT
  week_start,
  country,
  device,
  COUNT(DISTINCT session_id) AS sessions,
  COUNT(DISTINCT IF(event_name = 'purchase', transaction_id, NULL)) AS orders,
  ROUND(SUM(IF(event_name = 'purchase', revenue, 0)), 2) AS revenue_usd
FROM events
GROUP BY week_start, country, device
ORDER BY week_start, revenue_usd DESC;


-- ---------------------------------------------------------------------
-- QUERY 2: Weekly shopping funnel by device
-- Counts sessions that reached each step.
-- Output -> funnel_weekly.csv
-- ---------------------------------------------------------------------
WITH session_steps AS (
  SELECT
    DATE_TRUNC(PARSE_DATE('%Y%m%d', event_date), WEEK(MONDAY)) AS week_start,
    device.category AS device,
    CONCAT(user_pseudo_id, '-',
      CAST((SELECT value.int_value FROM UNNEST(event_params)
            WHERE key = 'ga_session_id') AS STRING)) AS session_id,
    MAX(IF(event_name = 'view_item', 1, 0))      AS viewed_product,
    MAX(IF(event_name = 'add_to_cart', 1, 0))    AS added_to_basket,
    MAX(IF(event_name = 'begin_checkout', 1, 0)) AS started_checkout,
    MAX(IF(event_name = 'purchase', 1, 0))       AS purchased
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  GROUP BY week_start, device, session_id
)
SELECT
  week_start,
  device,
  COUNT(*)              AS sessions,
  SUM(viewed_product)   AS viewed_product,
  SUM(added_to_basket)  AS added_to_basket,
  SUM(started_checkout) AS started_checkout,
  SUM(purchased)        AS purchased
FROM session_steps
GROUP BY week_start, device
ORDER BY week_start, device;


-- ---------------------------------------------------------------------
-- QUERY 3: Weekly category and product performance
-- Output -> category_weekly.csv
-- ---------------------------------------------------------------------
SELECT
  DATE_TRUNC(PARSE_DATE('%Y%m%d', event_date), WEEK(MONDAY)) AS week_start,
  item.item_category AS category,
  item.item_name AS product,
  SUM(item.quantity) AS units,
  ROUND(SUM(item.item_revenue_in_usd), 2) AS item_revenue_usd
FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`,
  UNNEST(items) AS item
WHERE event_name = 'purchase'
GROUP BY week_start, category, product
ORDER BY week_start, item_revenue_usd DESC;


-- ---------------------------------------------------------------------
-- QUERY 4: Week-on-week revenue driver bridge (the "driver tree")
-- Revenue = Sessions x Conversion rate x Average order value (AOV)
-- Splits each week's revenue change into the part caused by
-- traffic, conversion and basket size. The three effects add up
-- exactly to the total change (same logic as an FP&A variance bridge).
-- Output -> revenue_bridge.csv
-- ---------------------------------------------------------------------
WITH events AS (
  SELECT
    DATE_TRUNC(PARSE_DATE('%Y%m%d', event_date), WEEK(MONDAY)) AS week_start,
    event_name,
    CONCAT(user_pseudo_id, '-',
      CAST((SELECT value.int_value FROM UNNEST(event_params)
            WHERE key = 'ga_session_id') AS STRING)) AS session_id,
    ecommerce.transaction_id AS transaction_id,
    ecommerce.purchase_revenue_in_usd AS revenue
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
),
weekly AS (
  SELECT
    week_start,
    COUNT(DISTINCT session_id) AS sessions,
    COUNT(DISTINCT IF(event_name = 'purchase', transaction_id, NULL)) AS orders,
    SUM(IF(event_name = 'purchase', revenue, 0)) AS revenue
  FROM events
  GROUP BY week_start
),
ratios AS (
  SELECT
    week_start, sessions, orders, revenue,
    SAFE_DIVIDE(orders, sessions) AS conv_rate,
    SAFE_DIVIDE(revenue, orders)  AS aov
  FROM weekly
),
with_prev AS (
  SELECT *,
    LAG(sessions)  OVER (ORDER BY week_start) AS prev_sessions,
    LAG(conv_rate) OVER (ORDER BY week_start) AS prev_conv_rate,
    LAG(aov)       OVER (ORDER BY week_start) AS prev_aov,
    LAG(revenue)   OVER (ORDER BY week_start) AS prev_revenue
  FROM ratios
)
SELECT
  week_start,
  sessions,
  orders,
  ROUND(revenue, 2)               AS revenue_usd,
  ROUND(conv_rate * 100, 2)       AS conversion_pct,
  ROUND(aov, 2)                   AS aov_usd,
  ROUND(revenue - prev_revenue, 2) AS revenue_change,
  ROUND((sessions - prev_sessions) * prev_conv_rate * prev_aov, 2) AS traffic_effect,
  ROUND(sessions * (conv_rate - prev_conv_rate) * prev_aov, 2)    AS conversion_effect,
  ROUND(sessions * conv_rate * (aov - prev_aov), 2)               AS basket_size_effect
FROM with_prev
ORDER BY week_start;


-- ---------------------------------------------------------------------
-- QUERY 5: Product funnel - views vs add-to-bag vs purchases per product
-- (the "product visibility vs conversion" view a digital trading /
--  merchandising manager cares about)
-- Finds products with lots of views but weak add-to-bag or purchase.
-- Output -> product_funnel.csv
-- ---------------------------------------------------------------------
WITH item_events AS (
  SELECT
    event_name,
    item.item_name AS product,
    item.item_category AS category,
    item.quantity AS quantity,
    item.item_revenue_in_usd AS item_revenue
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`,
    UNNEST(items) AS item
  WHERE event_name IN ('view_item', 'add_to_cart', 'purchase')
)
SELECT
  product,
  category,
  COUNTIF(event_name = 'view_item')   AS product_views,
  COUNTIF(event_name = 'add_to_cart') AS add_to_bags,
  SUM(IF(event_name = 'purchase', quantity, 0)) AS units_sold,
  ROUND(SUM(IF(event_name = 'purchase', item_revenue, 0)), 2) AS revenue_usd,
  ROUND(SAFE_DIVIDE(COUNTIF(event_name = 'add_to_cart'),
                    COUNTIF(event_name = 'view_item')) * 100, 1) AS add_to_bag_pct,
  ROUND(SAFE_DIVIDE(SUM(IF(event_name = 'purchase', quantity, 0)),
                    COUNTIF(event_name = 'view_item')) * 100, 2) AS view_to_buy_pct
FROM item_events
GROUP BY product, category
HAVING product_views >= 500
ORDER BY product_views DESC
LIMIT 50;
