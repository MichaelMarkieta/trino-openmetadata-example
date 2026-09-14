SELECT
    (SELECT count(*) FROM mysql.commerce.orders) AS mysql_orders,
    (SELECT count(*) FROM iceberg.gold.orders_enriched) AS gold_orders,
    (SELECT sum(revenue) FROM iceberg.gold.daily_revenue) AS revenue_sgd;
