CREATE SCHEMA IF NOT EXISTS iceberg.gold
WITH (location = 's3://warehouse/gold/');

CREATE OR REPLACE TABLE iceberg.gold.order_adjustments
WITH (format = 'PARQUET', format_version = 2) AS
SELECT adjustment_id, order_id, adjustment_sgd, reason
FROM iceberg.batch.order_adjustments_load;

-- All three operational inputs meet here; aggregate adjustments before joining
-- so multiple adjustments do not multiply the original order amount.
CREATE OR REPLACE TABLE iceberg.gold.orders_net
WITH (format = 'PARQUET', format_version = 2) AS
WITH adjustments AS (
    SELECT order_id, SUM(adjustment_sgd) AS adjustment_sgd
    FROM iceberg.gold.order_adjustments
    GROUP BY order_id
)
SELECT o.order_id, o.customer_id, c.customer_name, c.country,
       o.amount AS gross_amount,
       COALESCE(a.adjustment_sgd, DECIMAL '0.00') AS adjustment_sgd,
       o.amount + COALESCE(a.adjustment_sgd, DECIMAL '0.00') AS net_amount,
       o.status, CAST(o.ordered_at AS TIMESTAMP(6)) AS ordered_at
FROM mysql.commerce.orders o
LEFT JOIN postgres.crm.customers c ON o.customer_id = c.customer_id
LEFT JOIN adjustments a ON o.order_id = a.order_id;

CREATE OR REPLACE TABLE iceberg.gold.daily_net_revenue
WITH (format = 'PARQUET', format_version = 2) AS
SELECT CAST(n.ordered_at AS DATE) AS revenue_date, n.country,
       SUM(n.gross_amount) AS gross_revenue,
       SUM(n.adjustment_sgd) AS adjustments,
       SUM(n.net_amount) AS net_revenue,
       COUNT(n.order_id) AS completed_orders
FROM iceberg.gold.orders_net n
WHERE n.status = 'completed'
GROUP BY 1, 2;
