SHOW CATALOGS;
SELECT 'mysql.commerce.orders' AS asset, COUNT(*) AS rows FROM mysql.commerce.orders
UNION ALL SELECT 'postgres.crm.customers', COUNT(*) FROM postgres.crm.customers
UNION ALL SELECT 'iceberg.gold.orders_enriched', COUNT(*) FROM iceberg.gold.orders_enriched
UNION ALL SELECT 'iceberg.gold.daily_revenue', COUNT(*) FROM iceberg.gold.daily_revenue;
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_ids,
       COUNT_IF(customer_id IS NULL) AS missing_customers,
       COUNT_IF(country IS NULL) AS unmatched_customers,
       COUNT_IF(amount < 0) AS negative_amounts
FROM iceberg.gold.orders_enriched;
SELECT * FROM iceberg.gold.daily_revenue ORDER BY revenue_date, country;
SELECT SUM(revenue) AS total_revenue FROM iceberg.gold.daily_revenue;
SELECT snapshot_id, operation FROM iceberg.gold."orders_enriched$snapshots";
SELECT file_path, record_count FROM iceberg.gold."orders_enriched$files";
SELECT snapshot_id, operation FROM iceberg.gold."daily_revenue$snapshots";
SELECT file_path, record_count FROM iceberg.gold."daily_revenue$files";
