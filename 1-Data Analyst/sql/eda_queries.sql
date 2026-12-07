-- Five EDA queries on the raw export (schema laurier_raw on Neon PostgreSQL).
-- Each one checks a count found with pandas in the notebook (section 2 and section 4).
-- Not executed: Neon access (DATABASE_URL) was not available, so the notebook uses the CSV files.
-- Run in the notebook with:  sql("""<query>""")

-- 1. Placeholder and impossible values in order_items (defects 3, 4, 5)
SELECT SUM((unit_price >= 99999)::int) AS price_99999,
       SUM((quantity <= 0)::int)       AS quantity_zero,
       SUM((freight_value < 0)::int)   AS negative_freight
FROM laurier_raw.order_items;

-- 2. Orders with no payment row (defect 8, referential integrity)
SELECT COUNT(DISTINCT o.order_id) AS orders_without_payment
FROM laurier_raw.orders o
LEFT JOIN laurier_raw.payments p USING (order_id)
WHERE p.order_id IS NULL;

-- 3. Reviews left on canceled orders (defect 9, referential integrity)
SELECT COUNT(*) AS reviews_on_canceled
FROM laurier_raw.reviews r
JOIN (SELECT DISTINCT * FROM laurier_raw.orders) o USING (order_id)
WHERE o.order_status = 'canceled';

-- 4. Montréal spelling variants; brackets make extra spaces visible (defect 11)
SELECT '[' || city || ']' AS city_as_stored, COUNT(*) AS customers
FROM laurier_raw.customers
WHERE LOWER(TRIM(city)) LIKE 'montr%'
GROUP BY 1
ORDER BY 2 DESC;

-- 5. Order status mix by channel, on de-duplicated orders (section 4d)
SELECT channel, order_status, COUNT(*) AS orders,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY channel), 1) AS pct
FROM (SELECT DISTINCT * FROM laurier_raw.orders) o
GROUP BY 1, 2
ORDER BY 1, 3 DESC;
