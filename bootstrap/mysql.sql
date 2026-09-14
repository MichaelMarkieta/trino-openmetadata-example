USE commerce;
CREATE TABLE orders (
    order_id BIGINT PRIMARY KEY,
    customer_id BIGINT,
    amount DECIMAL(12,2),
    status VARCHAR(20),
    ordered_at DATETIME(3)
);
CREATE USER 'commerce_app'@'%' IDENTIFIED BY 'commerce_app';
GRANT SELECT, INSERT, UPDATE, DELETE ON commerce.* TO 'commerce_app'@'%';
CREATE USER 'trino_reader'@'%' IDENTIFIED BY 'trino_reader';
GRANT SELECT ON commerce.* TO 'trino_reader'@'%';
