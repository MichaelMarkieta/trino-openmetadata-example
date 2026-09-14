-- Count the non-null source primary key. OpenMetadata 2.0.1 treats COUNT(*)
-- as a wildcard projection and loses the other renamed column mappings.
CREATE OR REPLACE TABLE iceberg.gold.daily_revenue
WITH (format = 'PARQUET', format_version = 2) AS
SELECT CAST(e.ordered_at AS DATE) AS revenue_date,
       e.country,
       SUM(e.amount) AS revenue,
       COUNT(e.order_id) AS completed_orders
FROM iceberg.gold.orders_enriched e
WHERE e.status = 'completed'
GROUP BY 1, 2;
