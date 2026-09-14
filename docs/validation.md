# Federation validation

Validated locally on **2026-09-14**, using Trino **483**, OpenMetadata server
**2.0.1**, and ingestion client **2.0.1.0** from the **2.0.1** image. These checks
used the existing Docker volumes. They cover the MySQL/PostgreSQL federation and
persisted Iceberg gold tables; the superseded Memory fixture is preserved in
[history](history/memory-validation.md).

The machine-readable [evidence](evidence.json) records scenario timestamps,
commands, quality and contract results, SQL-derived lineage, file paths, snapshot
IDs, service health, and hashes of the validated implementation files. Full logs
and intermediate evidence are under `.runtime/`.

## Data and quality transitions

| Observed state | MySQL orders | Iceberg orders | Revenue (SGD) | Gold quality | Contract |
| --- | ---: | ---: | ---: | --- | --- |
| Baseline | 6 | 6 | 430.00 | 4 passed | Success, 100% quality |
| New-order event, before refresh | 7 | 6 | 430.00 | Previous baseline | Previous baseline |
| New order, after refresh | 7 | 7 | 455.00 | 4 passed | Success, 100% quality |
| Repeated refresh | 7 | 7 | 455.00 | 4 passed | Success, 100% quality |
| Reset baseline | 6 | 6 | 430.00 | 4 passed | Success, 100% quality |
| Source defect, before refresh | 7 | 6 | 430.00 | Previous baseline | Previous baseline |
| Source defect, after refresh | 7 | 7 | 420.00 | 2 passed, 2 failed | Failed, 50% quality |
| Recovered baseline | 6 | 6 | 430.00 | 4 passed | Success, 100% quality |
| After restarting Trino | 6 | 6 | 430.00 | Recovered results retained | Recovered result retained |

The new-order event was executed twice before refresh: MySQL retained one order
108. A second complete refresh preserved all revenue groups and order counts,
while adding snapshots to both Iceberg tables. OpenMetadata table IDs and the
original contract ID remained stable throughout the scenarios.

The defect was order 107, with customer 999 and amount -10. The gold left join
retained it with a null country. `customer_country_required` and
`nonnegative_amount` failed; `unique_order_id` and `customer_required` passed.
All seven contract schema fields and the ownership/description rule still passed.
The defective aggregate included a null-country group with revenue -10.00.
Recovery reset the operational fixture, refreshed gold, and recorded new passing
quality and contract executions.

The restart check ran `verify --state baseline` without reseeding or transforming.
Both tables retained exactly the same data files and snapshot IDs, the same
revenue groups, and the same catalog identities and contract result.

## Integration checks

| Check | Observed result |
| --- | --- |
| Stack health | Eight long-running services healthy; migration and bucket initialization exited 0 |
| Catalog scope | `mysql`, `postgres`, and `iceberg` visible through Trino; four fixture tables verified in OpenMetadata |
| Baseline revenue | GB 80.00 and SG 120.00 on September 1; SG 230.00 on September 2; four completed orders |
| Iceberg storage | Both gold tables have readable data files under `s3://warehouse/`; file record counts match SQL row counts |
| Discovery | OpenMetadata search returned the revenue table for its FQN |
| Profiling | Enriched orders had seven columns; profiler row counts matched six or seven orders in each verified state |
| Ownership/domain | Commerce, CRM, and Analytics owners applied at their respective stages; all four tables in Retail |
| Marketplace | Both gold tables reference `RetailGoldRevenue`; neither raw table is a product member |
| Governance metadata | Raw/Gold layer tags, personal email classification, and revenue glossary tag verified; email absent from both gold schemas |
| Source privileges | No-op UPDATE statements were denied for the configured Trino reader in both native databases |
| Table lineage | Exactly three upstream edges from the two sources through enriched orders to revenue, all marked `QueryLineage` |
| Column lineage | Eleven mappings observed, including all four aggregate output columns |
| Local checks | Compose configuration, Python syntax, and the `check` SQL script passed |

## Fixes made during validation

The first verification found that revenue lacked its data-product reference.
Running the complete `demo` workflow reapplied the fixture metadata. Subsequent
refreshes and the restart retained the expected membership.

The remaining failure was in column lineage. The pinned ingestion client's
`metadata.ingestion.lineage.sql_lineage.get_column_lineage` treated the wildcard
from `COUNT(*)` as a full projection and replaced parsed mappings with same-name
column pairs. This left the aggregate's `country` mapping but lost `amount →
revenue` and `ordered_at → revenue_date`.

The transformation now uses `COUNT(e.order_id)`. The source primary key is
non-null, so this preserves the count while avoiding that wildcard path. The
normal Trino lineage workflow then captured all four aggregate column mappings;
no lineage edges were inserted manually. `verify` now requires those mappings
and also checks grouped revenue, source defects, both tables' Iceberg files,
domain/product membership, discovery, profiling, and contract component results.
`check` now prints files and snapshots for both gold tables.

Profiling emitted `No implementation found for trino` for system metrics, while
table/column profiling completed and persisted the expected counts. This run
does not establish Trino infrastructure monitoring support.

## Scope and remaining exercises

The automated federation scenarios are complete. The [nine-concept guide](evaluation.md)
also describes optional exercises that were not executed here:

- Contract schema drift and a gate that validates staging data before publication.
- Collaboration discussions/tasks and differences between restricted user roles.
- Context Center document extraction and company-context retrieval through MCP.
- Data Insights application reports, KPIs, and accumulated user activity.
- Durable query history, separate native-source service identities, and other lineage connectors.
- Production scale, incremental/CDC refresh, row filtering, and column masking.

The transformations publish before quality and contract validation, and the two
gold tables commit separately. The failing scenario demonstrates detection of
published bad data; no publication gate is implemented. A fresh installation on
empty volumes and persistence across a full host restart were not repeated in
this continuation.
