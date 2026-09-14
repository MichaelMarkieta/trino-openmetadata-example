CREATE USER crm_app WITH PASSWORD 'crm_app';
CREATE USER trino_reader WITH PASSWORD 'trino_reader';
CREATE DATABASE operations OWNER crm_app;
\connect operations
CREATE SCHEMA crm AUTHORIZATION crm_app;
SET ROLE crm_app;
CREATE TABLE crm.customers (
    customer_id BIGINT PRIMARY KEY,
    customer_name VARCHAR(100),
    email VARCHAR(200),
    country VARCHAR(2)
);
GRANT USAGE ON SCHEMA crm TO trino_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA crm TO trino_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA crm GRANT SELECT ON TABLES TO trino_reader;
RESET ROLE;

-- Catalog pointers live in a separate database; gold rows live in MinIO.
CREATE USER iceberg_catalog WITH PASSWORD 'iceberg_catalog';
CREATE DATABASE iceberg_catalog OWNER iceberg_catalog;
\connect iceberg_catalog
SET ROLE iceberg_catalog;
-- Iceberg JdbcUtil V1 catalog schema (Apache Iceberg 1.10.1).
CREATE TABLE iceberg_tables (
    catalog_name VARCHAR(255) NOT NULL,
    table_namespace VARCHAR(255) NOT NULL,
    table_name VARCHAR(255) NOT NULL,
    metadata_location VARCHAR(1000),
    previous_metadata_location VARCHAR(1000),
    iceberg_type VARCHAR(5),
    PRIMARY KEY (catalog_name, table_namespace, table_name)
);
CREATE TABLE iceberg_namespace_properties (
    catalog_name VARCHAR(255) NOT NULL,
    namespace VARCHAR(255) NOT NULL,
    property_key VARCHAR(255),
    property_value VARCHAR(1000),
    PRIMARY KEY (catalog_name, namespace, property_key)
);
