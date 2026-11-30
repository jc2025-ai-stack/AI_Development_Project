-- Starter SQL for the SQL-first part of the EDA (schema laurier_raw on Neon).
-- Students must write at least five of their own; these show the style expected.

-- 1. Status mix
SELECT order_status, COUNT(*) AS orders, ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct
FROM laurier_raw.orders GROUP BY 1 ORDER BY 2 DESC;

-- 2. Duplicate order rows (first defect to find)
SELECT order_id, COUNT(*) FROM laurier_raw.orders GROUP BY 1 HAVING COUNT(*) > 1 LIMIT 10;

-- 3. Monthly GMV on non-cancelled, de-duplicated orders
WITH o AS (SELECT DISTINCT * FROM laurier_raw.orders WHERE order_status NOT IN ('canceled', 'unavailable')),
     i AS (SELECT DISTINCT * FROM laurier_raw.order_items WHERE quantity > 0 AND unit_price < 99999)
SELECT date_trunc('month', o.order_purchase_ts)::date AS month,
       COUNT(DISTINCT o.order_id) AS orders,
       ROUND(SUM(i.unit_price * i.quantity + ABS(i.freight_value)), 2) AS gmv
FROM o JOIN i USING (order_id)
GROUP BY 1 ORDER BY 1;

-- 4. Late-delivery rate by region
SELECT c.region,
       COUNT(*) AS delivered,
       ROUND(AVG((o.delivered_ts::date > o.estimated_delivery_date)::int), 3) AS late_rate
FROM (SELECT DISTINCT * FROM laurier_raw.orders) o
JOIN laurier_raw.customers c USING (customer_id)
WHERE o.delivered_ts IS NOT NULL
GROUP BY 1 ORDER BY 3 DESC;

-- 5. Review score: on time vs late
SELECT (o.delivered_ts::date > o.estimated_delivery_date) AS late,
       COUNT(*) AS reviews, ROUND(AVG(r.review_score), 2) AS mean_score,
       ROUND(AVG((r.review_score <= 2)::int), 3) AS share_1_2_stars
FROM laurier_raw.reviews r
JOIN (SELECT DISTINCT * FROM laurier_raw.orders) o USING (order_id)
WHERE o.delivered_ts IS NOT NULL
GROUP BY 1;

-- 6. Category label variants
SELECT category, COUNT(*) FROM laurier_raw.products GROUP BY 1 ORDER BY 1;
