BEGIN;
DELETE FROM crm.customers;
INSERT INTO crm.customers VALUES
    (1, 'Alice', 'alice@example.test', 'SG'),
    (2, 'Bob', 'bob@example.test', 'GB'),
    (3, 'Carol', 'carol@example.test', 'SG');
COMMIT;
