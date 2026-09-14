# Trino SQL evidence for OpenMetadata lineage

This lab's lineage source is Trino's `system.runtime.queries`, read by the
OpenMetadata `trino-lineage` connector. Separate durable Trino audit/event logging
was not configured. This folder contains existing ingestion-log excerpts and
read-only exports of the SQL and lineage retained by OpenMetadata.

The original transformation execution records are no longer present in Trino's
recent-query history at the time of this inspection. See
[the actual history inspection](trino-history-check.json). No transformation or
lineage workflow was rerun to produce these exports. These files therefore do
not provide the original Trino execution IDs or execution timestamps.

## The SQL retained by OpenMetadata

- [Orders enrichment SQL](orders_enriched.sql): MySQL orders left-joined to PostgreSQL customers, persisted to Iceberg.
- [Daily revenue SQL](daily_revenue.sql): completed enriched orders aggregated by date and country.
- [Original OpenMetadata query records](openmetadata-queries.json): both records have `processedLineage: true`.
- [Current lineage edge records](openmetadata-lineage.json): three table edges, all with `source: QueryLineage`, and eleven column mappings.

| Destination | OpenMetadata query entity ID | OpenMetadata record updated at (UTC) |
| --- | --- | --- |
| `orders_enriched` | `893d8b79-f5a8-43be-b842-0c032783dc1d` | 2026-09-14T02:43:36.199000+00:00 |
| `daily_revenue` | `d94436c4-ff7a-4d33-8018-2239424227e8` | 2026-09-14T03:06:58.235000+00:00 |

These are OpenMetadata entity IDs and metadata update timestamps, not Trino
execution IDs or execution timestamps. The query records preserve SQL literals;
the SQL attached to lineage edges replaces literals with `?` during masking.

## Existing logs

[history-reader.log](history-reader.log) is copied from lines 88–110 of
the local debug log (`.runtime/lineage-debug.log`, excluded from Git). It shows the connector
selecting SQL, user, start, and end from `system.runtime.queries`, filtering for
`FINISHED` statements and transformation SQL. The date range in this recorded
run was September 13–15, 2026, with a limit of 1,000 rows. This is a scan window,
not a guarantee of how long Trino retains query history.

[lineage-run.log](lineage-run.log) is the existing run captured when the final
`COUNT(e.order_id)` aggregate fix was ingested, September 14 at 03:06:57–58 UTC.
It reports two records processed by both Trino and OpenMetadata, with zero errors.
The complete debug log predates that fix and contains an older `COUNT(*)`
aggregate; use the two exported SQL files above for the final transformations.

The configured workflow is [ingestion/lineage.yaml](../../ingestion/lineage.yaml).

## Column mappings stored on the edges

| Source column | Destination column |
| --- | --- |
| `iceberg.gold.orders_enriched.amount` | `iceberg.gold.daily_revenue.revenue` |
| `iceberg.gold.orders_enriched.country` | `iceberg.gold.daily_revenue.country` |
| `iceberg.gold.orders_enriched.order_id` | `iceberg.gold.daily_revenue.completed_orders` |
| `iceberg.gold.orders_enriched.ordered_at` | `iceberg.gold.daily_revenue.revenue_date` |
| `postgres.crm.customers.country` | `iceberg.gold.orders_enriched.country` |
| `postgres.crm.customers.customer_name` | `iceberg.gold.orders_enriched.customer_name` |
| `mysql.commerce.orders.amount` | `iceberg.gold.orders_enriched.amount` |
| `mysql.commerce.orders.customer_id` | `iceberg.gold.orders_enriched.customer_id` |
| `mysql.commerce.orders.order_id` | `iceberg.gold.orders_enriched.order_id` |
| `mysql.commerce.orders.ordered_at` | `iceberg.gold.orders_enriched.ordered_at` |
| `mysql.commerce.orders.status` | `iceberg.gold.orders_enriched.status` |

Trino documents `runtime.queries` as containing currently and recently running
queries, including their SQL, user and performance information:
[System connector documentation](https://trino.io/docs/current/connector/system.html#runtime-queries).
