-- Repeating this application event is idempotent.
INSERT INTO orders VALUES
    (108, 2, 25.00, 'completed', '2026-09-02 13:00:00')
ON DUPLICATE KEY UPDATE customer_id=2, amount=25.00, status='completed';
