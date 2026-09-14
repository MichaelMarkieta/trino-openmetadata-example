-- Native operational writes; only synthetic commerce rows are reset.
START TRANSACTION;
DELETE FROM orders;
INSERT INTO orders VALUES
    (101, 1, 120.00, 'completed', '2026-09-01 09:00:00'),
    (102, 2, 80.00, 'completed', '2026-09-01 10:00:00'),
    (103, 3, 50.00, 'cancelled', '2026-09-01 11:00:00'),
    (104, 3, 200.00, 'completed', '2026-09-02 09:00:00'),
    (105, 2, 40.00, 'pending', '2026-09-02 10:00:00'),
    (106, 1, 30.00, 'completed', '2026-09-02 11:00:00');
COMMIT;
