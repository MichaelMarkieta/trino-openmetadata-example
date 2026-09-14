> Historical results for the superseded Memory fixture. See [current lab](../../README.md).

# Validation record

Executed locally on **2026-09-14**, using Trino **483**, OpenMetadata server
**2.0.1**, and ingestion client **2.0.1.0** from the **2.0.1** image. Docker
Compose configuration and Python syntax checks passed. The complete `demo`
command completed successfully after the integration fixes below.

| Check | Observed result |
| --- | --- |
| Stack startup | MySQL, Elasticsearch, OpenMetadata, Trino, and packaged Airflow became healthy; migration exited 0 |
| SQL fixture | 3 orders; SG revenue 120.00, GB revenue 80.00; cancelled order excluded |
| Metadata | Three real Trino tables ingested with 3, 5, and 3 columns respectively |
| Discovery | Search API returned `trino_lab.lab.retail.orders` for its FQN |
| Profiling | Orders profile persisted with row count 3 and column count 5 |
| Data quality | Unique ID, required customer, and amount range: all Success → all Failed → all Success |
| Contract | 5 schema fields and 1 semantic rule passed; quality score 100 → 0 → 100 as the data changed and recovered |
| Query lineage | Two upstream edges to revenue, both marked `QueryLineage` |
| Column lineage | `orders.amount → revenue.revenue`, `orders.ordered_at → revenue.revenue_date`, `customers.country → revenue.country` |
| Ownership/domain | All three tables reference `retail_producers` and `Retail` |
| Marketplace | All three table entities reference `RetailRevenue` as their data product |
| Classification | The customer email column has `LabSensitivity.Personal` |
| Business vocabulary | Revenue table carries `RetailMetrics.RecognizedRevenue` |

The failing fixture had 4 orders, one duplicate ID, one missing customer ID, and
one negative amount. The source SQL accepted that row. Quality/contract failures
were then recorded by OpenMetadata; no Trino write gate was configured.

The final source data and latest quality/contract results were restored to the
passing state. Runtime logs and intermediate results are under `.runtime/` and
are ignored by Git. A compact, sanitized snapshot is in [evidence.json](memory-evidence.json).

## Integration findings

- A CLI-only deployment successfully ran metadata, profiling, and quality. Full
  contract validation with quality expectations aborted when the server's pipeline
  service was disabled. The final Compose configuration includes packaged Airflow.
- Initial contract deployment hit an Airflow DAG registration race: the trigger
  arrived before the new DAG was registered. The helper retries this specific
  deployment failure and waits for the final contract status.
- The packaged image runs Airflow 3. Its health endpoint is
  `/api/v2/monitor/health`; the Compose check verifies the database, scheduler,
  and DAG processor rather than using the old `/health` endpoint.
- Table product membership was verified through each table's `dataProducts`
  field and is applied explicitly by the helper.
- To retrieve column tags through the 2.0.1 table API, both `columns` and `tags`
  must be requested in `fields`. A response containing columns without this
  explicit combination can show empty column tags.
- Profiling reported that a Trino system-metrics implementation was unavailable.
  Table/column profiling still completed and persisted results. This does not
  establish support for every system-level observability metric.

## Still to evaluate

The [nine-concept guide](memory-evaluation.md) provides exercises for these items, which
were **not tested** in this run:

- Contract schema drift and an external pipeline publication gate.
- Producer/consumer conversations, task resolution, and permission differences.
- Context Center upload/extraction and company-context retrieval through MCP.
- Data Insights application reports, KPIs, and accumulated user activity.
- Restricted OpenMetadata roles, sample-data visibility, and Trino authorization,
  row filtering, or column masking.
- Durable query-history ingestion, query usage/popularity, view ingestion,
  cross-catalog/cross-service lineage, and pipeline/dashboard connectors.
- Production catalogs such as Iceberg, Hive, or PostgreSQL; larger data volumes,
  pushdown behavior, costs, or source-specific SQL limitations.

The Memory catalog proves the basic integration paths on this fixture. It does
not establish uniform behavior across Trino's other connectors.
