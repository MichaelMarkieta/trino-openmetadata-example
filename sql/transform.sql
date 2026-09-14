CREATE SCHEMA IF NOT EXISTS iceberg.gold
WITH (location = 's3://warehouse/gold/');

-- Trino federates the sources and writes real Iceberg/Parquet files.
-- Replacement commits a new snapshot and keeps the table's catalog identity.
CREATE OR REPLACE TABLE iceberg.gold.orders_enriched
WITH (format = 'PARQUET', format_version = 2) AS
SELECT o.order_id,
       o.customer_id,
       c.customer_name,
       c.country,
       o.amount,
       o.status,
       CAST(o.ordered_at AS TIMESTAMP(6)) AS ordered_at
FROM mysql.commerce.orders o
LEFT JOIN postgres.crm.customers c ON o.customer_id = c.customer_id;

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
