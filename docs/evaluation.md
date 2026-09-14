# OpenMetadata exercises for the federated raw-to-gold flow

Use `python3 lab.py demo` followed by `python3 lab.py verify --state baseline`.
Start in OpenMetadata at `trino_federation.iceberg.gold.daily_revenue`, expand
lineage upstream two levels, and follow this path:

```mermaid
flowchart LR
    M[mysql.commerce.orders] --> E[iceberg.gold.orders_enriched]
    P[postgres.crm.customers] --> E
    E --> R[iceberg.gold.daily_revenue]
```

Every edge represents transformation SQL actually executed by Trino. The CLI
asserts the three table edges and key column mappings. The [validation
record](validation.md) distinguishes executed checks from the manual exercises.

| Concept | How this example highlights the flow | Evidence to inspect |
| --- | --- | --- |
| Data Contracts | Agreement on Iceberg enriched orders supplied by two operational systems | Schema, owner/description rule, four quality checks; source defect changes the gold contract result |
| Data Discovery | One Trino service exposes MySQL, PostgreSQL, and Iceberg catalogs | Search by catalog, `DataLayer.Raw`/`Gold`, owner, and business glossary |
| Data Collaboration | Commerce, CRM, and Analytics teams own different stages | Ask the source owner about an unknown customer, coordinate a repair, track resolution |
| Context Center | A policy describes how operational data becomes gold | Retrieve the revenue definition and refresh policy alongside catalog metadata |
| Data Quality & Observability | Checks run against materialized Iceberg data through Trino | Unmatched customer and negative amount arrive in gold only after transformation |
| Data Lineage | MySQL + PostgreSQL → Iceberg enriched orders → Iceberg revenue | Three SQL-derived table edges, column mappings, SQL text, impact across two stages |
| Data Insights | Measure documentation/ownership across producers and consumers | Coverage by source service/catalog or owner; progress toward documentation goals |
| Data Marketplace | Consumers find gold outputs in `RetailGoldRevenue` | Two consumption assets, Analytics owner, agreement, quality, raw inputs via lineage |
| Data Governance | Source-specific ownership and data-layer classifications | Personal email stays in PostgreSQL; gold projection excludes it; SQL privileges are separately enforced |

## 1. Data Contracts

Open the **Contract** tab of `iceberg.gold.orders_enriched`. The prepared
`retail_gold_orders_v1` agreement captures seven columns, requires an owner and
description, and references four quality tests. Run the source-defect scenario in
the README, then compare successful, failed, and recovered executions.

For an additional schema-change exercise, alter a disposable gold copy and rerun
metadata ingestion before validating its baseline contract. Record ingestion and
validation timestamps. The helper preserves the original agreement on repeat runs.
Contract quality needs the packaged pipeline service in this deployment.
[Data contracts](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-contracts)

The current example observes published data. An external publication gate is a
separate design: transform into staging, validate it, and publish only on success.

## 2. Data Discovery

Search for `orders_enriched`, then inspect its catalog, layer, owner, description,
and upstream sources. Compare it with `mysql.commerce.orders`: the gold table has
customer name/country sourced from PostgreSQL. Search for
`RetailMetrics.RecognizedRevenue` to find the consumption definition.
[Discovery](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-discovery)

OpenMetadata names are `trino_federation.<catalog>.<schema>.<table>`. The ingestion
scope includes only `mysql`, `postgres`, and `iceberg`, with schemas `commerce`,
`crm`, and `gold`. It excludes OpenMetadata's internal database and Iceberg's
JDBC catalog tables. Source visibility follows Trino's configured credentials.
[Trino ingestion](https://docs.open-metadata.org/v2.0.x/connectors/database/trino)

## 3. Data Collaboration

In the gold orders activity feed, discuss why customer 999 has no country. Follow
lineage to the CRM source, identify `crm_producers`, and create a local task to
coordinate repair with `commerce_producers`. Analytics can then refresh gold and
confirm the tests recover. These conversations and tasks are manual exercises;
the scripts do not send messages.
[Collaboration](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-collaboration)

## 4. Context Center

Upload [retail-policy.txt](../context/retail-policy.txt) under Documents. Verify
that processing produces shared knowledge pills. In an authenticated MCP client,
ask: “Which data product contains revenue, which systems feed it, and when will a
new order appear?” Require references to both the policy and the gold table.

MCP company-context search covers shared pills extracted from uploaded files;
Articles and manually created Memories are not covered by those search tools.
Extraction and MCP configuration remain additional setup.
[Context Center](https://docs.open-metadata.org/v2.0.x/how-to-guides/context-center)

## 5. Data Quality & Observability

Compare the source-defect event with gold before and after `transform`. The raw
MySQL row has an unknown PostgreSQL customer and a negative amount. The left join
preserves that order; `customer_country_required` and `nonnegative_amount` fail
after materialization. Uniqueness and customer-ID-not-null still pass.

Inspect the gold profiler, test history, and contract score. Use lineage to locate
the upstream systems involved in the defect. `demo` restores the source data and
materializes a passing gold snapshot. [Quality and observability](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-quality-observability)

Tests scan data through Trino. Larger evaluations should measure backend query
load, pushdown, sampling, and execution cadence. Worker health and query queues
require dedicated Trino infrastructure monitoring.

## 6. Data Lineage

Expand the revenue graph upstream twice. Inspect these mappings:

| Source column | Destination column |
| --- | --- |
| `mysql.commerce.orders.amount` | `iceberg.gold.orders_enriched.amount` |
| `postgres.crm.customers.country` | `iceberg.gold.orders_enriched.country` |
| `iceberg.gold.orders_enriched.amount` | `iceberg.gold.daily_revenue.revenue` |
| `iceberg.gold.orders_enriched.country` | `iceberg.gold.daily_revenue.country` |
| `iceberg.gold.orders_enriched.ordered_at` | `iceberg.gold.daily_revenue.revenue_date` |
| `iceberg.gold.orders_enriched.order_id` | `iceberg.gold.daily_revenue.completed_orders` |

The graph is captured by the Trino lineage workflow from recent
`CREATE OR REPLACE TABLE … AS SELECT` queries. Inspect the SQL on each edge;
no lineage is posted manually by the helper. Query lineage requires metadata for
the referenced assets to have been ingested first.
[Lineage](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-lineage)

Trino history is transient; increasing the lookback cannot recover expired query
records. For durable lineage, retain query events and configure a compatible
history table. Direct native-source ingestion would create additional service
identities that need explicit cross-service resolution.
[Runtime history](https://trino.io/docs/current/connector/system.html),
[cross-database lineage](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-lineage/cross-database-lineage)

## 7. Data Insights

Run the Data Insights application and compare documentation/ownership across
Commerce, CRM, and Analytics assets. Set a goal for all four assets to have owners
and useful descriptions. Record the report's denominator, particularly if the old
Memory example still exists in the same OpenMetadata instance. Engagement charts
can require previous-day UTC activity. This measures catalog adoption; revenue is
the separate business metric computed in Iceberg.
[Insights](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-insights),
[application setup](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-insights/ingestion)

## 8. Data Marketplace

Open `RetailGoldRevenue`. Consumers should find the two Iceberg gold tables and
Analytics ownership, then trace dependencies back to the operational inputs. The
raw assets are discoverable in the Retail domain with `DataLayer.Raw`; they are
not included in the gold product. Product membership organizes metadata and does
not grant SQL access or move data.
[Marketplace](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-marketplace)

## 9. Data Governance

Inspect the source email classification and confirm `email` is absent from
`orders_enriched`. The gold projection is the SQL mechanism that excludes email;
the tag documents its sensitivity. Compare owners and Raw/Gold labels at each
stage. [Governance](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-governance)

The source databases grant Trino users SELECT-only access. Native application
users can write their operational data. Trino still permits local users to read
those sources and write Iceberg in this lab. OpenMetadata RBAC, per-consumer SQL
authorization, row filters, and column masks remain separate exercises.
[Trino access control](https://trino.io/docs/current/security/file-system-access-control.html)
