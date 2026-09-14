CREATE SCHEMA IF NOT EXISTS iceberg.batch
WITH (location = 's3://warehouse/batch/');

-- Scratch output: only a validated, completed Hop run is published to gold.
CREATE OR REPLACE TABLE iceberg.batch.order_adjustments_load (
    adjustment_id VARCHAR,
    order_id BIGINT,
    adjustment_sgd DECIMAL(18, 2),
    reason VARCHAR
) WITH (format = 'PARQUET', format_version = 2);
