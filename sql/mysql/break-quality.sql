-- MySQL cannot enforce a foreign key to customers in another PostgreSQL system.
INSERT INTO orders VALUES
    (107, 999, -10.00, 'completed', '2026-09-02 12:00:00')
ON DUPLICATE KEY UPDATE customer_id=999, amount=-10.00, status='completed';
