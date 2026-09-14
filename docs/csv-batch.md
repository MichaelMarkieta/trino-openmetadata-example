# CSV batch lineage with Apache Hop

This use case adds one CSV file to the existing MySQL/PostgreSQL/Iceberg lab.
**Apache Hop 2.19.0** is the batch ETL tool used in place of Talend. A real Hop
pipeline reads and transforms the file, then inserts rows through the **Trino
JDBC 483 driver**. Trino persists the result as Iceberg/Parquet in MinIO.

```mermaid
flowchart LR
    F[order_adjustments.csv] --> H[Apache Hop: clean text and convert cents]
    H -->|Trino JDBC inserts| B[(Iceberg batch.order_adjustments_load)]
    B -->|validate then publish| A[(Iceberg gold.order_adjustments)]
    M[(MySQL commerce.orders)] --> N[(Iceberg gold.orders_net)]
    P[(PostgreSQL crm.customers)] --> N
    A --> N
    N --> R[(Iceberg gold.daily_net_revenue)]
```

The scratch table lets a malformed or invalid CSV load fail before replacing
the published gold tables. The two original gold tables and their quality
contract remain available as the gross-revenue use case.

See [recorded validation results](csv-validation.json) for the baseline, CSV
change, repeat-run and failure/recovery checks.

## Run the complete demo

```bash
python3 lab.py up
python3 lab.py demo
python3 lab.py verify --state baseline
python3 lab.py csv-verify --state baseline
```

`demo` resets both operational databases and the synthetic CSV, then runs both
use cases. The first CSV run builds the pinned Hop image with the checksummed
Trino JDBC JAR. Hop runs in a short-lived container with a 512 MiB Java heap;
it does not add a permanently running ETL server.

To rerun only the CSV use case on the already-initialized lab:

```bash
python3 lab.py csv-batch
```

## The file and its transformations

The only active source file is [data/order_adjustments.csv](../data/order_adjustments.csv).
It contains signed adjustment amounts in integer cents. Negative amounts are
refunds/discounts, and positive amounts are fees.

| CSV input | Hop output in Iceberg |
| --- | --- |
| ` adj-001 ` | `ADJ-001` |
| ` goodwill refund ` | `GOODWILL REFUND` |
| `adjustment_cents = -1500` | `adjustment_sgd = -15.00` |
| `order_id = 101` | `order_id = 101` |

Open [order-adjustments.hpl](../batch/hop/order-adjustments.hpl) in Hop GUI to
inspect or edit the executable pipeline:

1. **CSVInput** reads the file with explicit field types.
2. **StringOperations** trims and uppercases IDs and reasons.
3. **Constant** adds the numeric cents-per-dollar divisor, 100.
4. **Calculator** divides signed cents by 100 using decimal values.
5. **TableOutput** inserts four selected fields through Trino JDBC.

The [JDBC connection](../batch/hop/metadata/rdbms/trino-jdbc.json) uses
`io.trino.jdbc.TrinoDriver`, `jdbc:trino://trino:8080/iceberg/batch`, user
`hop_batch`, and client source `apache-hop-csv`. `explicitPrepare=false` keeps the
SQL and bound values together in the recorded Trino statements.

Hop's TableOutput commit size is **−1**, with JDBC batching disabled. In the
pinned Hop implementation, zero is converted to an effectively unlimited
transaction; −1 enables autocommit. Iceberg writes through Trino require
autocommit. This small demo writes one row per JDBC statement; it is not a
high-throughput bulk-load benchmark.

## Gold results

[csv-publish.sql](../sql/csv-publish.sql) first publishes the validated adjustment
table. It then groups adjustments per order and joins them to MySQL orders and
PostgreSQL customers. Grouping before the join prevents multiple adjustments
from duplicating an order's gross amount. Only completed orders contribute to
the final aggregate.

| Date | Country | Gross SGD | Adjustments SGD | Net SGD | Completed orders |
| --- | --- | ---: | ---: | ---: | ---: |
| 2026-09-01 | GB | 80.00 | −5.00 | 75.00 | 1 |
| 2026-09-01 | SG | 120.00 | −15.00 | 105.00 | 1 |
| 2026-09-02 | SG | 230.00 | 2.50 | 232.50 | 2 |
| **Total** | | **430.00** | **−17.50** | **412.50** | **4** |

```sql
SELECT * FROM iceberg.gold.order_adjustments ORDER BY adjustment_id;
SELECT * FROM iceberg.gold.orders_net ORDER BY order_id;
SELECT * FROM iceberg.gold.daily_net_revenue ORDER BY revenue_date, country;
```

## Explore the lineage in OpenMetadata

Open [daily_net_revenue lineage](http://localhost:8585/table/trino_federation.iceberg.gold.daily_net_revenue/lineage).
Sign in with the existing local demo account.

1. In **Lineage Config**, set **Upstream Depth** to **3** and select **OK**.
2. Use fullscreen and **Fit to screen** to see the graph.
3. Hover over `order_adjustments_load` and click its upstream **+** to expose
   **Order adjustments (CSV)**. The CSV is four edges upstream of the aggregate;
   each OpenMetadata request is limited to three levels.
4. Enable **Layers → Column**. Follow `adjustment_cents` to `adjustment_sgd`,
   through `orders_net.net_amount`, and into `daily_net_revenue.net_revenue`.
5. The CSV-to-load edge references the **CSV adjustments → Iceberg (Apache Hop)**
   pipeline. Open the pipeline to inspect its five tasks, run status and row metrics.

Also explore [the Apache Hop pipeline](http://localhost:8585/pipeline/apache_hop.csv_order_adjustments)
and the **RetailNetRevenue** data product, which contains the three new gold tables.
The CSV is a storage **container asset with a column schema**, not a fabricated
Trino table. Its logical location is `file:///data/order_adjustments.csv`.

The pipeline's **Tasks → Dag** view shows the five Hop transforms. Its
**Executions** tab shows successful and failed runs, including the validation
failures exercised in this demo.

![CSV, MySQL and PostgreSQL lineage in OpenMetadata](csv-lineage.png)

## Where the lineage comes from

| Segment | Evidence and integration | OpenMetadata source |
| --- | --- | --- |
| CSV → Hop → Iceberg scratch table | Executed HPL transform graph, field mappings, input hash, exit code and real Hop row counters | `PipelineLineage`, with pipeline reference |
| Scratch → gold adjustments | Executed Trino `CREATE OR REPLACE TABLE … AS SELECT` | `QueryLineage` |
| MySQL + PostgreSQL + adjustments → net orders → aggregate | Executed Trino joins and aggregation | `QueryLineage` |

The [Hop adapter](../batch/lineage.py) extracts field provenance from the actual
HPL definition; [the runner](../batch/demo.py) publishes it through OpenMetadata's
REST API after a successful, validated execution. It supports the five transform
types above and rejects unsupported transforms, disabled links and branching.
It is a demo-specific adapter, not a built-in OpenMetadata Hop connector and not
an OpenLineage event integration. No lineage edges need to be drawn in the UI.

SQL history alone cannot reveal a CSV read or an in-memory ETL transformation:
Hop sends `INSERT … VALUES` to Trino. A future Talend version of this demo would
need the equivalent job metadata/run adapter for that segment, while retaining
the downstream Trino SQL lineage and the same dataset identities.

Each batch saves the exact input file and HPL project it executed under
`.runtime/csv-runs/<run-id>/`, together with:

- `hop.log`: actual transform logs and row counters.
- `run.json`: outcome, input/HPL hashes, engine/driver versions, run ID and JDBC query IDs.
- `trino-jdbc-queries.json`: original Trino query IDs, SQL, user, source and timestamps, captured before history expires.
- `trino-publish-queries.json`: the run's preparation/publication queries.
- `extracted-lineage.json`: field provenance extracted from Hop.
- `openmetadata-lineage.json`: the verified complete upstream graph after a successful run.

The latest attempt and latest successful attempt are recorded separately in
`latest.json` and `latest-success.json`. API credentials are not written to these
artifacts. File snapshots are local evidence copies, not additional operational
CSV sources. The batch evidence is a local archive, not a cluster-wide durable
Trino audit service.

## Demonstrate changes and recovery

```bash
python3 lab.py csv-change                  # Add ADJ-004: order 106, minus SGD 10
python3 lab.py csv-batch
python3 lab.py csv-verify --state updated   # 4 adjustments; net revenue 402.50
python3 lab.py csv-batch                   # Repeat: same rows and totals
python3 lab.py csv-verify --state updated
python3 lab.py csv-reset
python3 lab.py csv-batch
python3 lab.py csv-verify --state baseline  # 3 adjustments; net revenue 412.50
```

`csv-change` is idempotent and does not itself update gold. `csv-batch` refreshes
all three new gold tables from the current CSV and operational databases.
`refresh` now runs both the original gross-revenue use case and the CSV use case.
For `csv-verify`, `updated` means the CSV event; the original `verify --state
updated` continues to mean the MySQL order-108 event.

Malformed numeric data fails in Hop. Empty files, wrong headers, fractional cents,
blank IDs/reasons, duplicate normalized adjustment IDs and unknown MySQL order
references fail validation before gold publication. Failed attempts are recorded
on the OpenMetadata pipeline, while the last published gold remains available.
The Hop input counter includes the header; its output counter and the batch's
`loadedRows` count data records only.

The three gold replacements are separate Iceberg commits. A failure during
publication can leave different gold tables at different refresh points; this
does not provide a transaction spanning the entire pipeline. Operations on the
source databases can also occur between reads. The local runner serializes CSV
batches using a file lock and runs on Linux/WSL.

## Open source scope and references

The ETL substitute is Apache Hop, and both Hop and the Trino JDBC driver use
Apache-2.0 licensing. There is no Talend installation or commercial ETL runtime.
The existing OpenMetadata 2.0.1 ingestion component uses the **Collate Community
License** with an excluded-purpose restriction, so this existing stack should
not be described as entirely permissively licensed or unrestricted open source.
The OpenMetadata integration is retained as requested.

- [Apache Hop download and license](https://hop.apache.org/download/)
- [Hop CSV input](https://hop.apache.org/manual/latest/pipeline/transforms/csvinput.html)
- [Hop TableOutput](https://hop.apache.org/manual/latest/pipeline/transforms/tableoutput.html)
- [Trino JDBC](https://trino.io/docs/current/client/jdbc.html)
- [OpenMetadata lineage API](https://docs.open-metadata.org/v2.0.x/api-reference/lineage/add)
- [OpenMetadata 2.0.1 ingestion license](https://github.com/open-metadata/OpenMetadata/blob/2.0.1-release/ingestion/LICENSE)
