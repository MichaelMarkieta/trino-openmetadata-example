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
