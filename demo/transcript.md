# Demo transcript

## 00:00 MySQL + PostgreSQL → Iceberg

Build persistent Iceberg tables from two operational databases, using Trino. Then use OpenMetadata to explore lineage, data quality, and contracts.

## 00:10 Architecture

MySQL stores orders. PostgreSQL stores customer records. Trino joins both sources and writes two Iceberg gold tables to MinIO. OpenMetadata discovers these assets through a single Trino service.

## 00:28 Baseline data

The baseline has six orders. Four completed orders contribute SGD 430. Pending and cancelled orders do not contribute to recognized revenue.

## 00:43 Explore the gold table

The enriched orders table is an Iceberg asset, owned by Analytics Producers. Its customer name and country come from PostgreSQL. Email stays out of gold.

## 00:59 The revenue data product

Retail Gold Revenue groups the two consumption tables for discovery. Its asset list also includes the four quality tests associated with enriched orders.

## 01:13 Trace revenue back to its sources

Revenue comes from enriched orders, which joins MySQL orders to PostgreSQL customers. These three dependency edges come from transformation SQL actually executed by Trino.

## 01:31 Follow the columns

Turn on the column layer to inspect how source fields feed the gold outputs. The amount column feeds SUM(amount) → revenue. The order ID feeds the completed count.

## 01:51 Profile the materialized data

The profiler reads the Iceberg table through Trino: six rows and seven columns. This is table profiling; infrastructure monitoring is a separate concern.

## 02:03 Four quality checks pass

Order IDs must be unique, customer IDs and countries present, and amounts within range. All four checks pass against the baseline gold snapshot.

## 02:17 A contract on enriched orders

The contract combines seven schema fields, an ownership rule, and four quality tests. Its schema, semantics, and quality components all pass.

## 02:33 A source write is not a gold refresh

A native MySQL application write adds order 108 for SGD 25. MySQL now has seven orders. Gold still has six and still totals SGD 430.

## 02:47 Refresh publishes the new order

Refresh reruns the transformations and OpenMetadata workflows. Waiting time is edited out. Gold now has seven orders and SGD 455 revenue. All four tests and the contract pass.

## 03:03 Introduce a source defect

After resetting the baseline, add order 107: customer 999 and amount minus SGD 10. The customer does not exist in PostgreSQL. The left join will preserve the defective order.

## 03:17 The defect reaches gold

After refresh, country-required and amount-range tests fail. Two other tests still pass. The defect has been published: gold revenue is now SGD 420.

## 03:35 The contract detects the failure

Schema and ownership still pass, but the quality expectations fail: two of four tests. This lab detects published bad data. A publication gate is not implemented.

## 03:51 Restore a passing baseline

Demo resets the synthetic source data and runs the complete pipeline again. The baseline is restored: six orders, SGD 430 revenue, and all checks passing.

## 04:05 Passing checks are recorded again

OpenMetadata now shows four successful checks on the recovered gold table. The existing contract also records a new successful validation.

## 04:17 Run the lab yourself

Start with lab.py up, run lab.py demo, then verify the baseline. Explore the data product, follow its lineage, and repeat the source-change scenarios.
