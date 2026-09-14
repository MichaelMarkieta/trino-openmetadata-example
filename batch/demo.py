"""CSV -> Apache Hop -> Trino JDBC -> Iceberg, with execution-backed lineage."""
import csv
from decimal import Decimal
import fcntl
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import time
import urllib.parse
import uuid

from batch.lineage import analyze

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "data/order_adjustments.csv"
PROJECT = ROOT / "batch/hop"
RUNS = ROOT / ".runtime/csv-runs"
PIPELINE_SERVICE = "apache_hop"
FILE_SERVICE = "csv_files"
TABLES = {
    "load": "iceberg.batch.order_adjustments_load",
    "adjustments": "iceberg.gold.order_adjustments",
    "orders": "iceberg.gold.orders_net",
    "revenue": "iceberg.gold.daily_net_revenue",
}
BASELINE = (
    "adjustment_id,order_id,adjustment_cents,reason\n"
    " adj-001 ,101,-1500, goodwill refund \n"
    "adj-002,102,-500, promotion \n"
    "adj-003,104,250, delivery fee \n"
)


def reset():
    CSV.parent.mkdir(exist_ok=True)
    CSV.write_text(BASELINE)
    print("CSV reset to three adjustments; run csv-batch to refresh gold.", flush=True)


def change():
    with CSV.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not any(row["adjustment_id"].strip().upper() == "ADJ-004" for row in rows):
        with CSV.open("a") as handle:
            handle.write("adj-004,106,-1000, loyalty credit \n")
    print("CSV includes ADJ-004 (-SGD 10); gold changes only after csv-batch.", flush=True)


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def catalog_table(client, name):
    return client.request("GET", "/tables/name/trino_federation." + name + "?fields=columns,owners,tags,domains,dataProducts")


def upstream_graph(client, table_id):
    # This server caps each request at three levels. Walk one level at a time
    # to verify the whole file-to-aggregate path, including storage containers.
    graph = client.request("GET", "/lineage/table/" + table_id + "?upstreamDepth=1&downstreamDepth=0")
    nodes, edges, visited = {}, {}, set()
    pending = [graph["entity"]]
    while pending:
        entity = pending.pop()
        if entity["id"] in visited:
            continue
        visited.add(entity["id"])
        part = client.request("GET", "/lineage/" + entity["type"] + "/" + entity["id"] + "?upstreamDepth=1&downstreamDepth=0")
        refs = {n["id"]: n for n in [part["entity"]] + part["nodes"]}
        nodes.update(refs)
        for edge in part["upstreamEdges"]:
            edges[(edge["fromEntity"], edge["toEntity"])] = edge
            pending.append(refs[edge["fromEntity"]])
        if len(visited) > 50:
            raise RuntimeError("Unexpectedly large lineage graph")
    return {"entity": graph["entity"], "nodes": [n for key, n in nodes.items() if key != table_id],
            "upstreamEdges": list(edges.values()), "downstreamEdges": []}


def register_pipeline(client, spec, manifest):
    from lab import reference
    team = client.request("PUT", "/teams", {"name": "analytics_producers", "teamType": "Group"})
    owners = [reference(team, "team")]
    client.request("PUT", "/services/storageServices", {
        "name": FILE_SERVICE, "serviceType": "CustomStorage",
        "description": "Local CSV batch files, registered from the executed Apache Hop definition.",
        "connection": {"config": {"type": "CustomStorage"}},
    })
    file = client.request("PUT", "/containers", {
        "name": Path(spec["sourceFile"]).name, "displayName": "Order adjustments (CSV)",
        "service": FILE_SERVICE, "fullPath": "file:///data/order_adjustments.csv",
        "fileFormats": ["csv"], "numberOfObjects": 1, "size": manifest["fileBytes"],
        "dataModel": {"isPartitioned": False, "columns": spec["columns"]}, "owners": owners,
        "description": "Raw local CSV mounted into Apache Hop. Columns and lineage come from the executed HPL file. "
                       "Amounts are signed integer cents. Input SHA-256: " + manifest["inputSha256"],
    })
    client.request("PUT", "/services/pipelineServices", {
        "name": PIPELINE_SERVICE, "serviceType": "CustomPipeline",
        "description": "Apache Hop 2.19 batch jobs; execution and HPL metadata adapter in batch/.",
        "connection": {"config": {"type": "CustomPipeline"}},
    })
    pipeline = client.request("PUT", "/pipelines", {
        "name": spec["name"], "displayName": "CSV adjustments → Iceberg (Apache Hop)",
        "service": PIPELINE_SERVICE, "owners": owners,
        "pipelineLocation": "batch/hop/order-adjustments.hpl", "concurrency": 1,
        "description": "CSVInput → StringOperations → Constant → Calculator → TableOutput. "
                       "Trino JDBC 483, autocommit; a validated scratch load is published to gold. "
                       "Field lineage is extracted from supported HPL transforms, not inferred from INSERT VALUES SQL.",
        "tasks": [{**task, "owners": owners} for task in spec["tasks"]],
    })
    return file, pipeline


def pipeline_status(client, pipeline, manifest, successful):
    status = "Successful" if successful else "Failed"
    tasks = []
    for task in manifest.get("taskMetrics", []):
        tasks.append({"name": task["name"], "executionStatus": "Failed" if task["E"] else "Successful",
                      "metrics": {"rowsRead": task["R"] or task["I"],
                                  "rowsWritten": task["O"] or task["W"]}})
    payload = {"timestamp": manifest["startedAt"], "endTime": manifest["endedAt"],
               "executionId": manifest["runId"], "executionStatus": status,
               "taskStatus": tasks,
               "parameters": {"inputSha256": manifest["inputSha256"], "hplSha256": manifest["hplSha256"]},
               "metrics": {"totalRowsProcessed": manifest.get("loadedRows", 0), "totalBytesProcessed": manifest["fileBytes"]}}
    if not successful:
        payload["error"] = {"errorType": "BatchFailure", "errorMessage": manifest.get("error", "See Hop run log")}
    client.request("PUT", "/pipelines/" + urllib.parse.quote(pipeline["fullyQualifiedName"], safe="") + "/status", payload)


def publish_metadata(client, spec, manifest, file, pipeline):
    from lab import reference
    owner = client.request("GET", "/teams/name/analytics_producers")
    owners = [reference(owner, "team")]
    domain = client.request("GET", "/domains/name/Retail")
    for kind, entity in [("containers", file), ("pipelines", pipeline)]:
        client.request("PATCH", "/" + kind + "/" + entity["id"], [
            {"op": "add", "path": "/domains", "value": [reference(domain, "domain")]},
        ])
    client.request("PUT", "/tags", {"classification": "DataLayer", "name": "Staging",
                                     "description": "Validated batch landing area before gold publication."})
    tables = {key: catalog_table(client, name) for key, name in TABLES.items()}
    descriptions = {
        "load": "STAGING: Apache Hop reads the CSV, trims/uppercases text and converts cents to SGD. Actual inserts use Trino JDBC. Replaced for each run; not a consumption table.",
        "adjustments": "GOLD: Validated CSV order adjustments from the Apache Hop batch. Negative amounts are refunds/discounts; positive amounts are fees. SGD.",
        "orders": "GOLD: MySQL orders joined to PostgreSQL customers and CSV adjustments. Adjustments are grouped per order before the left join to preserve order grain.",
        "revenue": "GOLD: Completed-order gross revenue, CSV adjustments and net revenue by date and country. All amounts are SGD.",
    }
    for key, table in tables.items():
        values = {"description": descriptions[key], "owners": owners,
                  "domains": [reference(domain, "domain")],
                  "tags": [{"tagFQN": "DataLayer." + ("Staging" if key == "load" else "Gold"),
                            "source": "Classification", "labelType": "Manual", "state": "Confirmed"}]}
        client.request("PATCH", "/tables/" + table["id"], [{"op": "add", "path": "/" + k, "value": v} for k, v in values.items()])
    product = client.request("PUT", "/dataProducts", {
        "name": "RetailNetRevenue", "displayName": "Retail Net Revenue · CSV + databases",
        "description": "Three-source consumption product: CSV batch adjustments, MySQL orders and PostgreSQL customers. Follow lineage to the file and the Apache Hop job.",
        "owners": owners, "domains": [domain["fullyQualifiedName"]],
        "assets": [reference(tables[key], "table") for key in ["adjustments", "orders", "revenue"]],
    })
    for key in ["adjustments", "orders", "revenue"]:
        client.request("PATCH", "/tables/" + tables[key]["id"], [{"op": "add", "path": "/dataProducts", "value": [reference(product, "dataProduct")]}])
    source_columns = {c["name"]: c["fullyQualifiedName"] for c in file["dataModel"]["columns"]}
    target_columns = {c["name"]: c["fullyQualifiedName"] for c in tables["load"]["columns"]}
    mappings = [{"fromColumns": [source_columns[c] for c in m["origins"]],
                 "toColumn": target_columns[m["toColumn"]], "function": m["expression"]}
                for m in spec["columnMappings"] if m["origins"]]
    edge = {"fromEntity": reference(file, "container"), "toEntity": reference(tables["load"], "table"),
            "lineageDetails": {"source": "PipelineLineage", "pipeline": reference(pipeline, "pipeline"),
                               "columnsLineage": mappings,
                               "description": "Extracted from the executed Apache Hop HPL. Last successful run: " + manifest["runId"]}}
    client.request("PUT", "/lineage", {"edge": edge})
    manifest["fileEntity"] = file["fullyQualifiedName"]
    manifest["pipelineEntity"] = pipeline["fullyQualifiedName"]
    manifest["fileColumnLineage"] = mappings


def expected_rows(csv_path):
    with csv_path.open(newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != ["adjustment_id", "order_id", "adjustment_cents", "reason"]:
            raise ValueError("Unexpected CSV header")
        result = []
        for row in reader:
            cents = Decimal(row["adjustment_cents"])
            if not cents.is_finite() or cents != cents.to_integral_value():
                raise ValueError("CSV adjustments must be finite integer cents")
            result.append({"adjustment_id": row["adjustment_id"].strip().upper(),
                           "order_id": int(row["order_id"]), "adjustment_sgd": f"{cents / 100:.2f}",
                           "reason": row["reason"].strip().upper()})
    if not result or any(not r["adjustment_id"] or not r["reason"] for r in result):
        raise ValueError("Empty CSV batches and blank identifiers/reasons are rejected")
    if len({r["adjustment_id"] for r in result}) != len(result):
        raise ValueError("Duplicate adjustment IDs after normalization")
    return sorted(result, key=lambda r: r["adjustment_id"])


def run():
    from lab import Metadata, compose, query, sql, workflow
    RUNS.mkdir(parents=True, exist_ok=True)
    with (RUNS / ".lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run_id = str(uuid.uuid4())
        folder = RUNS / run_id
        (folder / "input").mkdir(parents=True)
        shutil.copy2(CSV, folder / "input/order_adjustments.csv")
        shutil.copytree(PROJECT, folder / "project")
        spec = analyze(folder / "project")
        if spec["sourceFile"] != "/data/order_adjustments.csv" or spec["target"] != TABLES["load"]:
            raise ValueError("This demo runner requires its configured CSV and scratch target")
        write_json(folder / "extracted-lineage.json", spec)
        manifest = {"runId": run_id, "startedAt": int(time.time() * 1000),
                    "inputSha256": sha(folder / "input/order_adjustments.csv"),
                    "hplSha256": sha(folder / "project/order-adjustments.hpl"),
                    "fileBytes": (folder / "input/order_adjustments.csv").stat().st_size,
                    "engine": "Apache Hop 2.19.0", "jdbcDriver": "io.trino.jdbc.TrinoDriver 483",
                    "status": "Running", "goldPublished": False}
        write_json(folder / "run.json", manifest)
        client = Metadata()
        file, pipeline = register_pipeline(client, spec, manifest)
        try:
            # Scratch-table writes cannot replace the previously published gold.
            sql("csv-prepare")
            compose("build", "hop")
            with (folder / "hop.log").open("w") as log:
                result = subprocess.run(["docker", "compose", "run", "--rm", "--no-deps", "-T",
                                         "-v", str(folder / "input") + ":/data:ro",
                                         "-v", str(folder / "project") + ":/project:ro", "hop"],
                                        cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
            text = (folder / "hop.log").read_text()
            pattern = r" - (.+)\.0 - Finished processing \(I=(\d+), O=(\d+), R=(\d+), W=(\d+), U=(\d+), E=(\d+)\)"
            manifest["taskMetrics"] = [{"name": m[0], **dict(zip("IORWUE", map(int, m[1:])))} for m in re.findall(pattern, text)]
            manifest["hopExitCode"] = result.returncode
            # Preserve execution IDs and SQL now, before Trino's recent history expires.
            audit = query("SELECT query_id, state, \"user\", source, created, started, \"end\", query "
                          "FROM system.runtime.queries WHERE \"user\" = 'hop_batch' "
                          f"AND created >= from_unixtime({manifest['startedAt'] / 1000}) ORDER BY created")
            write_json(folder / "trino-jdbc-queries.json", audit)
            if result.returncode:
                raise RuntimeError("Apache Hop failed; inspect " + str(folder / "hop.log"))
            if len(manifest["taskMetrics"]) != len(spec["tasks"]) or any(t["E"] for t in manifest["taskMetrics"]):
                raise RuntimeError("Hop did not report a clean result for every transform")
            expected = expected_rows(folder / "input/order_adjustments.csv")
            actual = query("SELECT * FROM " + TABLES["load"] + " ORDER BY adjustment_id")
            if actual != expected:
                raise ValueError("Hop output differs from expected normalized CSV values: " + repr(actual))
            unmatched = query("SELECT a.order_id FROM " + TABLES["load"] + " a LEFT JOIN mysql.commerce.orders o "
                              "ON a.order_id = o.order_id WHERE o.order_id IS NULL")
            if unmatched:
                raise ValueError("CSV refers to unknown MySQL orders: " + repr(unmatched))
            manifest["loadedRows"] = len(actual)
            manifest["loadedValues"] = actual
            manifest["jdbcQueryIds"] = [q["query_id"] for q in audit if q["state"] == "FINISHED" and "INSERT INTO" in q["query"].upper()]
            if len(manifest["jdbcQueryIds"]) != len(actual):
                raise RuntimeError("Expected one successful Trino JDBC insert per CSV row")
            sql("csv-publish")
            manifest["goldPublished"] = True
            write_json(folder / "trino-publish-queries.json", query(
                "SELECT query_id, state, \"user\", source, created, started, \"end\", query "
                "FROM system.runtime.queries WHERE \"user\" = 'producer' "
                f"AND created >= from_unixtime({manifest['startedAt'] / 1000}) ORDER BY created"))
            shutil.copy2(ROOT / "sql/csv-publish.sql", folder / "csv-publish.sql")
            workflow("ingest", "metadata")
            publish_metadata(client, spec, manifest, file, pipeline)
            workflow("ingest", "lineage")
            graph, _, _ = check_lineage(client, manifest, catalog_table(client, TABLES["revenue"])["id"])
            write_json(folder / "openmetadata-lineage.json", graph)
            manifest["lineageVerified"] = True
            manifest["status"] = "Successful"
            manifest["endedAt"] = int(time.time() * 1000)
            pipeline_status(client, pipeline, manifest, True)
            write_json(RUNS / "latest-success.json", manifest)
            print("PASS: CSV → Apache Hop → Trino JDBC → Iceberg → OpenMetadata. Run " + run_id, flush=True)
        except Exception as error:
            manifest.update(status="Failed", endedAt=int(time.time() * 1000), error=str(error))
            try:
                pipeline_status(client, pipeline, manifest, False)
            except Exception as status_error:
                manifest["statusPublishError"] = str(status_error)
            raise
        finally:
            write_json(folder / "run.json", manifest)
            write_json(RUNS / "latest.json", manifest)
            print("Batch evidence: " + str(folder), flush=True)


def check_lineage(client, manifest, table_id):
    graph = upstream_graph(client, table_id)
    names = {n["id"]: n["fullyQualifiedName"] for n in [graph["entity"]] + graph["nodes"]}
    edges = {(names[e["fromEntity"]], names[e["toEntity"]]) for e in graph["upstreamEdges"]}
    prefix = "trino_federation."
    expected_edges = {
        (manifest["fileEntity"], prefix + TABLES["load"]),
        (prefix + TABLES["load"], prefix + TABLES["adjustments"]),
        (prefix + TABLES["adjustments"], prefix + TABLES["orders"]),
        (prefix + "mysql.commerce.orders", prefix + TABLES["orders"]),
        (prefix + "postgres.crm.customers", prefix + TABLES["orders"]),
        (prefix + TABLES["orders"], prefix + TABLES["revenue"]),
    }
    assert edges == expected_edges, edges
    columns = set()
    for edge in graph["upstreamEdges"]:
        details = edge["lineageDetails"]
        file_edge = names[edge["fromEntity"]] == manifest["fileEntity"]
        assert details["source"] == ("PipelineLineage" if file_edge else "QueryLineage"), details
        if file_edge:
            assert details["pipeline"]["fullyQualifiedName"] == manifest["pipelineEntity"], details
        else:
            assert "CREATE OR REPLACE TABLE" in details["sqlQuery"], details
        for mapping in details.get("columnsLineage", []):
            columns.update((source, mapping["toColumn"]) for source in mapping["fromColumns"])
    path = [manifest["fileEntity"] + ".adjustment_cents", prefix + TABLES["load"] + ".adjustment_sgd",
            prefix + TABLES["adjustments"] + ".adjustment_sgd", prefix + TABLES["orders"] + ".net_amount",
            prefix + TABLES["revenue"] + ".net_revenue"]
    assert all(pair in columns for pair in zip(path, path[1:])), (path, sorted(columns))
    assert (prefix + "mysql.commerce.orders.amount", prefix + TABLES["orders"] + ".net_amount") in columns
    assert (prefix + "postgres.crm.customers.country", prefix + TABLES["orders"] + ".country") in columns
    return graph, edges, columns


def verify(state):
    """Check physical results and a connected CSV-to-gold column lineage path."""
    from lab import Metadata, query
    if state not in ("baseline", "updated"):
        raise ValueError("csv-verify supports baseline or updated CSV fixtures")
    count = 3 if state == "baseline" else 4
    adjustment = Decimal("-17.50") if state == "baseline" else Decimal("-27.50")
    client = Metadata()
    manifest = json.loads((RUNS / "latest-success.json").read_text())
    assert manifest["status"] == "Successful" and manifest["inputSha256"] == sha(CSV), "CSV has changed since the successful batch"
    assert manifest["loadedRows"] == count and len(manifest["jdbcQueryIds"]) == count
    pipeline = client.request("GET", "/pipelines/name/" + manifest["pipelineEntity"] + "?fields=pipelineStatus")
    status = pipeline["pipelineStatus"]
    assert status["executionStatus"] == "Successful" and status["executionId"] == manifest["runId"], status
    rows = query("SELECT * FROM iceberg.gold.order_adjustments ORDER BY adjustment_id")
    assert rows == expected_rows(CSV), rows
    assert sum(Decimal(r["adjustment_sgd"]) for r in rows) == adjustment, rows
    net = query("SELECT * FROM iceberg.gold.orders_net ORDER BY order_id")
    assert len(net) == 6 and len({r["order_id"] for r in net}) == 6, net
    by_id = {r["order_id"]: r for r in net}
    assert (by_id[101]["customer_name"], by_id[101]["country"]) == ("Alice", "SG"), by_id[101]
    for order, amount in [(101, "105.00"), (102, "75.00"), (104, "202.50"), (106, "30.00" if state == "baseline" else "20.00")]:
        assert Decimal(by_id[order]["net_amount"]) == Decimal(amount), by_id[order]
    revenue = query("SELECT * FROM iceberg.gold.daily_net_revenue ORDER BY revenue_date, country")
    assert len(revenue) == 3 and sum(r["completed_orders"] for r in revenue) == 4, revenue
    totals = {k: sum(Decimal(r[k]) for r in revenue) for k in ["gross_revenue", "adjustments", "net_revenue"]}
    assert totals == {"gross_revenue": Decimal(430), "adjustments": adjustment, "net_revenue": Decimal(430) + adjustment}, totals
    files = {}
    tables = {key: catalog_table(client, name) for key, name in TABLES.items()}
    for key, name in TABLES.items():
        catalog, schema, table = name.split(".")
        data_files = query(f'SELECT file_path, record_count FROM {catalog}.{schema}."{table}$files"')
        assert data_files and all(f["file_path"].startswith("s3://warehouse/") for f in data_files), name
        expected = count if key in ("load", "adjustments") else 6 if key == "orders" else 3
        assert sum(f["record_count"] for f in data_files) == expected, data_files
        assert tables[key]["tableType"] == "Iceberg", name
        if key != "load":
            assert any(p["name"] == "RetailNetRevenue" for p in tables[key].get("dataProducts", [])), name
        files[key] = data_files
    graph, edges, columns = check_lineage(client, manifest, tables["revenue"]["id"])
    evidence = {"state": state, "run": manifest, "totals": {k: str(v) for k, v in totals.items()},
                "goldRows": net, "revenueRows": revenue, "icebergDataFiles": files,
                "tableLineage": sorted(edges), "columnLineage": sorted(columns), "lineageGraph": graph}
    destination = ROOT / ".runtime" / ("csv-verification-" + state + ".json")
    write_json(destination, evidence)
    print(f"PASS: {count} CSV adjustments, six orders, net revenue SGD {totals['net_revenue']}, six lineage edges and CSV-to-net-revenue column lineage.")
    print("Evidence: " + str(destination))
