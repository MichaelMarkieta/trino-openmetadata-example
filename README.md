# Trino federation → Iceberg gold → OpenMetadata

This lab models operational applications writing raw data into **MySQL** and
**PostgreSQL**. **Trino** reads both systems, joins their data, and writes persistent
**Iceberg** consumption tables. OpenMetadata discovers all three Trino catalogs
and derives source-to-destination lineage from the transformation SQL Trino ran.

The [CSV batch use case](docs/csv-batch.md) adds **Apache Hop** as an open source
ETL substitute for Talend. Hop reads one CSV, cleans text, converts cents to SGD,
and inserts into Iceberg through **Trino JDBC**. A new net-revenue product joins
those adjustments to the same MySQL orders and PostgreSQL customers. OpenMetadata
tracks the file, Hop pipeline, JDBC output and downstream SQL at column level.

```mermaid
flowchart LR
    OA[Order application] -->|native MySQL writes| M[(MySQL: commerce.orders)]
    CA[Customer application] -->|native PostgreSQL writes| P[(PostgreSQL: crm.customers)]
    M --> J[Trino: federated left join]
    P --> J
    J --> O[(Iceberg: gold.orders_enriched)]
    O --> A[Trino: completed-order aggregation]
    A --> R[(Iceberg: gold.daily_revenue)]
    OM[OpenMetadata] -.->|catalogs, profiles, tests, SQL lineage via Trino| J
```

Gold data and Iceberg metadata files live in **MinIO**, an S3-compatible object
store. A separate `iceberg_catalog` database in the PostgreSQL container holds
Iceberg JDBC catalog pointers. The operational `operations` database holds CRM
rows. OpenMetadata's own `mysql` service is separate from `mysql-source` and is
used only by OpenMetadata/Airflow.

Read the [nine-concept walkthrough](docs/evaluation.md),
[actual validation results](docs/validation.md), and
[recorded evidence](docs/evidence.json).

A [captioned video demo and YouTube upload package](demo/README.md) walks through
the live catalog, lineage, source changes, quality failures, and recovery.

## Start and explore

Requires Docker Compose v2 and Python 3 on Linux or WSL. Allow several GiB for image downloads;
10–12 GiB of Docker memory is useful for running all services and ingestion jobs.
The supplied local credentials and loopback ports are for synthetic evaluation.

```bash
git clone https://github.com/MichaelMarkieta/trino-openmetadata-example.git
cd trino-openmetadata-example
python3 lab.py up
python3 lab.py demo
python3 lab.py verify --state baseline
python3 lab.py csv-verify --state baseline
```

Open [OpenMetadata](http://localhost:8585), sign in with
`admin@open-metadata.org` / `admin`, and search for
**`trino_federation.iceberg.gold.daily_revenue`**. Open **Lineage** and expand
upstream by two levels. Also explore the **RetailGoldRevenue** data product.
The [Trino UI](http://localhost:8080) accepts a local username.

For the CSV use case, open
[daily_net_revenue lineage](http://localhost:8585/table/trino_federation.iceberg.gold.daily_net_revenue/lineage).
Use the upstream **+** on `order_adjustments`, then on `order_adjustments_load`,
to reveal **Order adjustments (CSV)** and its Apache Hop pipeline connection.

| Trino asset | OpenMetadata FQN | Role / owner |
| --- | --- | --- |
| `mysql.commerce.orders` | `trino_federation.mysql.commerce.orders` | Raw orders / Commerce Producers |
| `postgres.crm.customers` | `trino_federation.postgres.crm.customers` | Raw CRM / CRM Producers |
| `iceberg.gold.orders_enriched` | `trino_federation.iceberg.gold.orders_enriched` | Gold order grain / Analytics Producers |
| `iceberg.gold.daily_revenue` | `trino_federation.iceberg.gold.daily_revenue` | Gold consumption aggregate / Analytics Producers |

All four assets belong to `Retail`. `DataLayer.Raw` and `DataLayer.Gold` distinguish
their roles. The data product contains the **two gold assets**; lineage leads back
to the raw inputs. Customer email is tagged personal and omitted from gold.

On a workspace previously running the Memory example, recreate Trino once to load
the new mounted catalog files:

```bash
python3 lab.py up
docker compose up -d --force-recreate --no-deps --wait trino
python3 lab.py demo
```

The old `trino_lab` catalog records may still appear in an existing OpenMetadata
volume. Filter by the new `trino_federation` service. The original validation is
preserved under [docs/history](docs/history/memory-validation.md).

## What the pipeline does

`seed` uses native database clients to write [MySQL orders](sql/mysql/seed.sql)
and [PostgreSQL customers](sql/postgres/seed.sql). Trino uses separate **SELECT-only
source users**. `transform` runs [sql/transform.sql](sql/transform.sql):

```sql
CREATE OR REPLACE TABLE iceberg.gold.orders_enriched AS
SELECT o.order_id, o.customer_id, c.customer_name, c.country,
       o.amount, o.status, CAST(o.ordered_at AS TIMESTAMP(6)) AS ordered_at
FROM mysql.commerce.orders o
LEFT JOIN postgres.crm.customers c ON o.customer_id = c.customer_id;
```

The second transformation aggregates completed orders into `daily_revenue`.
The actual SQL also selects Parquet and Iceberg format version 2. Replacement
commits snapshots while keeping table identities; reruns do not append duplicate
orders. Trino supports these Iceberg writes and snapshot inspection.
[Iceberg connector](https://trino.io/docs/current/connector/iceberg.html)

Expected baseline:

| Date | Country | Revenue (SGD) | Completed orders |
| --- | --- | ---: | ---: |
| 2026-09-01 | GB | 80.00 | 1 |
| 2026-09-01 | SG | 120.00 | 1 |
| 2026-09-02 | SG | 230.00 | 2 |
| **Total** | | **430.00** | **4** |

This is a **full batch refresh**. The two table replacements are separate commits;
they do not form a transaction spanning both gold tables and the source systems.
Production incremental loads would need watermarks/CDC, upsert rules, and a
publication strategy. This fixture deliberately retains unmatched customers with
a left join so quality tests can detect broken cross-system references.

## Demonstrate source changes reaching gold

```bash
python3 lab.py new-order      # Native MySQL application write: order 108, SGD 25
python3 lab.py check          # Raw has 7 orders; gold still has 6 and totals 430
python3 lab.py refresh        # Trino transforms; OM ingests, profiles, tests, validates, traces
python3 lab.py verify --state updated
```

Gold then has seven orders and total revenue **455**. Repeating `new-order` or
`refresh` does not duplicate order 108. Inspect the Iceberg `$snapshots` and `$files`
results in `check` and the executed SQL in OpenMetadata's lineage edges.

## Demonstrate a source defect reaching gold

Start with `demo` to reset the baseline, then:

```bash
python3 lab.py break-quality  # MySQL order 107: unknown customer 999, amount -10
python3 lab.py check          # Gold remains at its previous snapshot
python3 lab.py refresh
python3 lab.py verify --state broken
python3 lab.py demo           # Restore raw and gold; all checks pass again
python3 lab.py verify --state baseline
```

After refresh, `customer_country_required` and `nonnegative_amount` fail on gold;
the ID uniqueness and customer-ID-not-null checks still pass. The contract fails
its quality expectations. This shows a defect crossing the source/gold boundary.
The transform itself still publishes the defective snapshot: tests and contracts
observe it, and no publication gate is implemented in this example.

## Commands

| Command | Action |
| --- | --- |
| `up` | Start services and wait for health |
| `seed` | Reset only native operational fixture rows; gold is unchanged |
| `transform` | Run both Trino transformations into Iceberg |
| `ingest` | Discover the three catalogs through Trino |
| `enrich` | Apply fixture owners, descriptions, layer tags, glossary, and product |
| `profile` | Profile Iceberg enriched orders through Trino |
| `quality` | Execute four gold tests through Trino |
| `contract` | Create the gold agreement once, then validate without resetting it |
| `lineage` | Parse recent Trino transformation SQL |
| `inspect` | Read four catalog entities, quality results, and two levels of lineage |
| `check` | Read source/gold counts, revenue, and Iceberg snapshots |
| `new-order` / `break-quality` | Write one operational event to MySQL |
| `refresh` | Refresh the original gross-revenue pipeline and the CSV/Hop net-revenue pipeline |
| `demo` | Reset operational and CSV fixtures, then run both use cases |
| `csv-batch` | Run Hop, validate the CSV load, publish three gold tables, and verify lineage |
| `csv-reset` / `csv-change` | Reset the synthetic CSV / add the SGD −10 adjustment |
| `csv-verify --state baseline\|updated` | Verify CSV/JDBC results, Iceberg files and file-to-gold column lineage |
| `verify --state baseline\|updated\|broken` | Assert grouped revenue, both Iceberg tables' files, metadata, discovery, profile, lineage, tests, contract |
| `down` | Stop services, retain persisted data |

`enrich` reapplies the fixture's metadata defaults. Contract quality runs through
the packaged Airflow service; the helper waits for the final result and retries
a first-deployment DAG registration race. Data assertion failures are shown in
results; `verify` exits nonzero if observations differ from the selected state.

All data now persists across a Trino restart. To erase this lab's databases,
Iceberg files, and OpenMetadata metadata, explicitly use `docker compose down
--volumes`; this destroys every named volume in this project.

## Lineage and operational limits

All assets are ingested under **one Trino service**, with `catalog` omitted from
the connection and explicit database/schema filters. MySQL and PostgreSQL appear
as source catalogs under that service. Direct OpenMetadata MySQL/PostgreSQL
services are an additional, separate integration if native-source metadata is
also needed. [Trino connector](https://docs.open-metadata.org/v2.0.x/connectors/database/trino)

Lineage comes from Trino's executed SQL, without manually inserting edges. Its
default history source, `system.runtime.queries`, contains recent queries and is
not durable. After restarting Trino, rerun `transform` before `lineage` if a fresh
capture is needed. [Trino system connector](https://trino.io/docs/current/connector/system.html)

For the CSV use case, the file-to-JDBC-output segment is published automatically
by the Hop metadata/run adapter; the remaining edges come from executed Trino
SQL. Each CSV run archives its JDBC query IDs and SQL locally. See the
[integration boundary, evidence, and licensing scope](docs/csv-batch.md).

The aggregate counts `order_id`, the non-null source primary key. In the pinned
OpenMetadata 2.0.1 client, `COUNT(*)` caused wildcard expansion that discarded
renamed column mappings, including `amount → revenue`. Counting the explicit key
preserves the count and all four aggregate column mappings. `verify` checks them.

The JDBC catalog uses the bundled PostgreSQL driver and explicit catalog tables.
MinIO supplies S3 storage with path-style access.
[JDBC catalog](https://trino.io/docs/current/object-storage/metastores.html#jdbc-catalog),
[S3 configuration](https://trino.io/docs/current/object-storage/file-system-s3.html)

For troubleshooting:

```bash
docker compose ps -a
docker compose logs --tail 80 trino mysql-source postgres-source minio
docker compose logs --tail 80 openmetadata ingestion
docker compose config --quiet
```

Trino reads static catalog configuration at startup; restart it after changing
catalog properties. Operational bootstrap scripts run only when their database
volumes are first initialized. `seed` is the repeatable way to reset fixture rows.
