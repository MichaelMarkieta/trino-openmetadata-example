> Historical evaluation plan for the superseded Memory fixture. The policy fixture now describes federation.

# Assessing the nine concepts

The Trino connector supplies a technical inventory and can execute SQL for
profiling and quality. OpenMetadata holds the resulting metadata and adds business
context and team workflows. Trace each capability to its input and verify the
result, rather than treating a portal category as a connector guarantee.
[Trino connector](https://docs.open-metadata.org/v2.0.x/connectors/database/trino)

This assessment uses OpenMetadata 2.0 documentation and the 2.0.1 connector source,
checked 2026-09-14. The lab uses Trino 483. The exercises below are an evaluation
plan; [validation.md](memory-validation.md) records observed results separately.

| Portal concept | Integration mechanism | What to examine | Boundary or extra dependency |
| --- | --- | --- | --- |
| Data Contracts | Contract on the ingested table; schema, semantic rules, quality results | Agreement violations and execution history | Ingestion and test cadence determine freshness; pipeline gating needs integration |
| Data Discovery | Trino metadata ingestion plus OpenMetadata search | Catalog/schema/table/column inventory and search by business meaning | Limited to assets visible to the ingestion identity |
| Data Collaboration | OpenMetadata conversations, tasks, announcements | Resolve questions and improve descriptions on Trino assets | Collaboration lives in OpenMetadata |
| Context Center | Documents and extracted shared knowledge pills, accessed through MCP | Retrieve a revenue policy alongside the Trino schema | Document processing and MCP configuration are separate from Trino ingestion |
| Data Quality & Observability | Profiler and test SQL executed through Trino | Detect, investigate, and recover from deliberate defects | Query load, connector SQL support, permissions, and execution schedule matter |
| Data Lineage | SQL parsing from history; view/dbt/other sources where supported | Table edges and column mappings for a known transformation | History retention, SQL parsing, and entity resolution limit coverage |
| Data Insights | OpenMetadata application aggregates metadata and platform activity | Ownership/documentation coverage and goals | Application runs and accumulated activity are required |
| Data Marketplace | Domains and data products referencing ingested assets | Product discovery, ownership, definitions, constituent assets | Product membership does not itself grant SQL access |
| Data Governance | Glossary, classifications, ownership, OpenMetadata policies | Metadata visibility and shared vocabulary; separately test SQL permissions | Trino authorization needs its own access-control configuration |

## 1. Data Contracts

OpenMetadata documents table contracts with schema expectations, semantic
requirements such as ownership, and quality tests.
[Contracts](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-contracts)

The demo creates `retail_orders_v1` on orders with the expected columns, a required
description and owner, and the three quality tests. Inspect it under **Contract**.
To create another agreement yourself, use **Contract → Add Contract** on another
table. Run validation and retain its timestamp. Insert the
bad row, run `quality`, and validate again; then reseed and repeat.
[Creating contracts](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-contracts/create)

Record which schema, semantic, and quality requirements pass or fail. For schema
drift, change a column on a disposable copy, ingest the change, and validate that
copy's contract. Record both metadata ingestion time and test execution time.

The 2.0.1 server attempts to deploy a quality-validation workflow through its
pipeline service. In this lab, disabling that service caused validation to abort
after schema and semantic checks passed; the packaged Airflow service is therefore
included. Wait for the final contract result, not just the trigger response.

Evaluation boundary: a contract result is evidence an orchestrator can use to
gate publication. It does not itself intercept a Trino `INSERT` or prevent a
schema change. Prove any intended publication gate with an explicit failing run.

## 2. Data Discovery

Run `ingest`, then search for `orders`, `RecognizedRevenue`, and the Retail domain.
Inspect column types, descriptions, owners, and classification tags. Compare the
three catalog assets with `SHOW TABLES FROM lab.retail` in Trino. OpenMetadata
supports keyword and faceted discovery across catalog entities.
[Discovery](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-discovery)

The mapping is `trino_lab` (service) → `lab` (database representing the Trino
catalog) → `retail` (schema) → table. The connector can enumerate catalogs when
`catalog` is omitted; this lab deliberately scopes ingestion to one catalog and
schema. [Versioned connector source](https://github.com/open-metadata/OpenMetadata/blob/2.0.1-release/ingestion/src/metadata/ingestion/source/database/trino/metadata.py)

For an existing deployment, test a restricted ingestion account. The documented
permissions include `SELECT` on target tables and `system.metadata.table_comments`.
Search results cannot be expected to include assets the connector cannot read.
[Permissions](https://docs.open-metadata.org/v2.0.x/connectors/database/trino#requirements)

## 3. Data Collaboration

On `daily_revenue`, create a local conversation: “Does revenue include cancelled
orders?” Answer using the glossary definition, then create and resolve a task to
improve a column description. Inspect the activity history. These are the
platform's asset conversations, documentation/tag tasks, and announcements.
[Collaboration](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-collaboration)

Use local test accounts for producer and consumer roles if comparing permissions.
The lab script prepares the owning team but does not send messages or create
collaboration threads. Repeat metadata ingestion and check that the agreed
description survives. Separately inspect Trino comments; do not infer source
writeback from a catalog edit.

Success evidence: a question, an accountable owner, a resolved task, and a retained
description on the same ingested asset.

## 4. Context Center

Upload [retail-policy.txt](../../context/retail-policy.txt) under **Context Center →
Documents**. Verify successful processing into shared knowledge pills. With an
authenticated OpenMetadata MCP client, search company context for the revenue
definition and inspect the orders metadata; ask whether cancelled orders count.
Require the answer to cite the uploaded policy and identify the table.

MCP company-context search currently retrieves shared knowledge pills extracted
from uploaded files. It does not search Articles or manually created/remembered
Memories. An uploaded file alone is not proof that extraction and retrieval worked.
[Context Center](https://docs.open-metadata.org/v2.0.x/how-to-guides/context-center)

Use `search_company_context` / `get_company_context` for extracted company context
and `search_metadata` / `get_entity_details` for catalog metadata. Verify actual
tool availability and permissions in the deployed server.
[MCP reference](https://docs.open-metadata.org/v2.0.x/how-to-guides/mcp/reference)

This lab provides the input document and exercise. Document extraction, any
required processing/model service, and an MCP client connection need separate
configuration and validation. Trino ingestion does not supply company policies.

## 5. Data Quality & Observability

Run `profile` and inspect order counts, nulls, and amount statistics. Run `quality`
and inspect the three test results. Execute `break-quality`, rerun tests, and
inspect failures; reseed and rerun to observe recovery. OpenMetadata provides test
history, investigation workflows, and configurable alerts.
[Quality and observability](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-quality-observability)

The expected transition is three successes → three failures → three successes.
Distinguish a failed assertion from an aborted test caused by SQL or permissions.
Inspect Trino's query history to confirm that tests actually read data through
Trino. The external runner uses `metadata profile` and `metadata test`.
[Trino workflows](https://docs.open-metadata.org/v2.0.x/connectors/database/trino/yaml)

For production-shaped tests, measure scanned data, elapsed time, and pushdown on
each actual Trino catalog. Set sampling/partition scopes where appropriate and
decide whether samples may be stored in the catalog. Scheduled SQL checks provide
observations at execution time; infrastructure metrics such as worker memory,
queue depth, and coordinator availability need dedicated monitoring.

## 6. Data Lineage

Seed data and run `ingest` then `lineage`. On `daily_revenue`, expect upstream
tables `customers` and `orders`. Inspect column lineage: `orders.amount` contributes
to `daily_revenue.revenue`, `customers.country` to `country`, and `ordered_at` to
`revenue_date`. Capture both edges and mappings; a table edge alone does not prove
column coverage.

The versioned connector uses `queryHistoryTable`, defaulting to
`"system"."runtime"."queries"`, and reads `query`, `user`, `started`, `end`, and
`state`. Lineage SQL selects finished transformations including CTAS and
INSERT…SELECT. [Connection schema](https://github.com/open-metadata/OpenMetadata/blob/2.0.1-release/openmetadata-spec/src/main/resources/json/schema/entity/services/connections/database/trinoConnection.json),
[history SQL](https://github.com/open-metadata/OpenMetadata/blob/2.0.1-release/ingestion/src/metadata/ingestion/source/database/trino/queries.py),
[lineage source](https://github.com/open-metadata/OpenMetadata/blob/2.0.1-release/ingestion/src/metadata/ingestion/source/database/trino/lineage.py)

Trino's runtime table contains current/recent queries. For durable coverage, retain
events and expose a compatible history table, or supply another supported lineage
source. Increasing `queryLogDuration` cannot recover evicted queries.
[System connector](https://trino.io/docs/483/connector/system.html),
[event listeners](https://trino.io/docs/483/admin/event-listeners.html)

Test view definitions separately for the real backend: the 2.0.1 source includes
view-definition retrieval but also a custom table-enumeration path. The portal's
view toggle is insufficient evidence of end-to-end view support. Pipeline and
dashboard lineage need those systems' metadata or explicitly supplied edges.
[Lineage overview](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-lineage)

If the same physical table is ingested directly and through Trino, it has distinct
service FQNs. The Trino connector has cross-database matching logic; test it with
ambiguous names and schema differences before accepting inferred links. Asset
linking should not be mistaken for identity deduplication.
[Cross-database lineage](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-lineage/cross-database-lineage)

## 7. Data Insights

Install/configure **Settings → Applications → Data Insights**, run it, and inspect
documentation and ownership coverage. Set a goal of 100% documented and owned
retail tables. Temporarily remove a description from one lab table, rerun the app,
then restore it and compare the report. Record the report scope and denominator:
a platform-wide KPI may include assets beyond the three retail tables.
[Insights](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-insights),
[application setup](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-insights/ingestion)

App analytics can require previous-day UTC activity, so a new installation can
have empty engagement charts. Ownership and documentation goals measure catalog
adoption; the example's business revenue remains a SQL metric. Query popularity
on assets is a separate usage-ingestion concern.
[KPI guide](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-insights/kpi)

## 8. Data Marketplace

Find the `Retail` domain and `RetailRevenue` data product created by `enrich`.
Review its owner, business definition, and three constituent assets. Starting as
a consumer, navigate from product → revenue table → glossary → quality/lineage.
OpenMetadata domains organize related assets, while products package them with
ownership and documentation.
[Marketplace](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-marketplace)

Success evidence: the consumer can identify the intended output, its owner,
definition, inputs, and quality status from one product. Add acceptance criteria
for access fulfillment if needed. Merely listing an asset in a product does not
establish a Trino grant, copy its data, or implement a delivery pipeline.

## 9. Data Governance

Inspect the `LabSensitivity.Personal` tag on `customers.email`, the revenue
glossary term, and the owning team. Configure a local OpenMetadata policy for a
test consumer and verify catalog visibility/edit permissions. OpenMetadata
supports access control for its own resources, including sensitive metadata.
[Governance](https://docs.open-metadata.org/v2.0.x/how-to-guides/data-governance)

Then query the email column directly in Trino. The default lab allows it: applying
an OpenMetadata tag does not configure the Trino access-control file. To examine
data enforcement, add explicit Trino authorization rules and verify allowed,
denied, filtered, and masked queries under appropriate identities.
[Trino file access control](https://trino.io/docs/483/security/file-system-access-control.html)

Keep results for catalog visibility, sample visibility, and SQL access separate.
A production policy-sync integration needs an explicit mapping and failure
behavior. Also test whether new catalog tags affect a direct connection to the
underlying storage; Trino policy alone cannot establish that.

## Evidence to retain

For each exercise, record the server/ingestion/Trino versions, source catalog,
identity, input change, workflow timestamp, expected result, observed result, and
limitation. Use `passed`, `failed`, or `not tested`. A workflow exit code is not a
substitute for examining imported assets, test assertions, or lineage edges.

Start with discovery, quality, lineage, and ownership. Then examine contracts,
collaboration, marketplace, and insights on those same assets. Evaluate Context
Center/MCP and SQL authorization as explicit additional integrations.
