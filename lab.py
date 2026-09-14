#!/usr/bin/env python3
"""Operate the isolated local lab using Docker Compose and Python's stdlib."""
import argparse
import base64
from decimal import Decimal
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parent
API = "http://127.0.0.1:8585/api/v1"
FQN = "trino_federation."
ASSETS = {
    "orders": "mysql.commerce.orders",
    "customers": "postgres.crm.customers",
    "orders_enriched": "iceberg.gold.orders_enriched",
    "daily_revenue": "iceberg.gold.daily_revenue",
}
GOLD_ORDERS = FQN + ASSETS["orders_enriched"]
TESTS = {
    "unique_order_id": "order_id",
    "customer_required": "customer_id",
    "customer_country_required": "country",
    "nonnegative_amount": "amount",
}


def compose(*args, **kwargs):
    return subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True, **kwargs)


class Metadata:
    def __init__(self):
        self.token = None
        result = self.request("POST", "/users/login", {
            "email": "admin@open-metadata.org",
            "password": base64.b64encode(b"admin").decode(),
        })
        self.token = result["accessToken"]

    def request(self, method, path, data=None):
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        if method == "PATCH":
            headers["Content-Type"] = "application/json-patch+json"
        request = urllib.request.Request(
            API + path, data=None if data is None else json.dumps(data).encode(),
            headers=headers, method=method,
        )
        with urllib.request.urlopen(request, timeout=90) as response:
            body = response.read()
            return json.loads(body) if body else None

    def table(self, name):
        return self.request("GET", "/tables/name/" + FQN + ASSETS[name] + "?fields=columns,owners,tags,domains,dataProducts")


def reference(entity, kind):
    return {"id": entity["id"], "type": kind}


def test_cases(client):
    return [client.request("GET", "/dataQuality/testCases/name/" + GOLD_ORDERS +
                           "." + column + "." + name + "?fields=testCaseResult")
            for name, column in TESTS.items()]


def contract():
    """Create a baseline once; subsequent calls validate the existing agreement."""
    client = Metadata()
    table = client.table("orders_enriched")
    try:
        agreement = client.request("GET", "/dataContracts/entity?entityType=table&entityId=" + table["id"])
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        agreement = client.request("POST", "/dataContracts", {
            "name": "retail_gold_orders_v1", "entity": reference(table, "table"),
            "description": "Iceberg gold orders built by Trino from MySQL orders and PostgreSQL customers: schema, ownership, and four quality checks.",
            "owners": table["owners"], "schema": table["columns"],
            "semantics": [{
                "name": "documented_and_owned", "description": "A description and owner are required.",
                "rule": json.dumps({"and": [{"!!": {"var": "owners"}}, {"!!": {"var": "description"}}]}),
                "enabled": True,
            }],
            "qualityExpectations": [reference(t, "testCase") for t in test_cases(client)],
        })
    path = "/dataContracts/" + agreement["id"]
    for attempt in range(3):
        result = client.request("POST", path + "/validate")
        # On first deployment, Airflow can receive the trigger before DAG parsing
        # registers it. The server reuses the contract's deployed pipeline.
        if (result.get("contractExecutionStatus") == "Aborted"
                and "Failed to deploy pipeline" in result.get("result", "")
                and attempt < 2):
            print("Contract DAG was not ready; retrying validation in 10 seconds.", file=sys.stderr, flush=True)
            time.sleep(10)
            continue
        break
    deadline = time.monotonic() + 240
    while result.get("contractExecutionStatus") == "Running":
        if time.monotonic() >= deadline:
            raise TimeoutError("Contract is still running after 240 seconds; inspect its execution history.")
        print("Waiting for contract quality validation...", file=sys.stderr, flush=True)
        time.sleep(10)
        # 2.0.1's result-by-ID handler returns the latest result as well. Use the
        # explicit latest endpoint and reject a concurrently started validation.
        latest = client.request("GET", path + "/results/latest")
        if latest["id"] != result["id"]:
            raise RuntimeError("Another contract validation started; inspect both executions in the UI.")
        result = latest
    print(json.dumps({"contract": agreement["name"], "validation": result}))
    if result.get("contractExecutionStatus") == "Aborted":
        raise RuntimeError("Contract validation aborted; see the reported result.")


def workflow(command, filename):
    client = Metadata()
    env = dict(os.environ, OM_JWT=client.token)
    compose("run", "--rm", "-T", "runner", command,
            "-c", "/lab/ingestion/" + filename + ".yaml", env=env)


def sql(filename):
    compose("exec", "-T", "trino", "trino", "--user", "producer",
            "--file", "/lab/sql/" + filename + ".sql")


def native_sql(source, filename):
    """Model application writes using each operational database's native client."""
    if source == "mysql":
        compose("exec", "-T", "-e", "MYSQL_PWD=commerce_app", "mysql-source",
                "mysql", "-u", "commerce_app", "commerce",
                input=(ROOT / "sql/mysql" / (filename + ".sql")).read_text(), text=True)
    else:
        compose("exec", "-T", "-e", "PGPASSWORD=crm_app", "postgres-source",
                "psql", "-h", "127.0.0.1", "-U", "crm_app", "-d", "operations",
                "-v", "ON_ERROR_STOP=1", "-f", "/lab/sql/" + filename + ".sql")


def seed():
    native_sql("postgres", "seed")
    native_sql("mysql", "seed")
    print("Raw data reset in MySQL and PostgreSQL. Run transform to refresh Iceberg.", flush=True)


def enrich():
    client = Metadata()
    teams = {}
    for name in ["commerce_producers", "crm_producers", "analytics_producers"]:
        teams[name] = client.request("PUT", "/teams", {
            "name": name, "teamType": "Group", "description": "Owning team in the retail federation example.",
        })
    owners = [reference(teams["analytics_producers"], "team")]
    domain = client.request("PUT", "/domains", {
        "name": "Retail", "domainType": "Source-aligned", "owners": owners,
        "description": "Operational MySQL/PostgreSQL data transformed by Trino into Iceberg gold products.",
    })
    client.request("PUT", "/glossaries", {
        "name": "RetailMetrics", "description": "Business definitions for the retail lab.",
        "owners": owners,
    })
    term = client.request("PUT", "/glossaryTerms", {
        "glossary": "RetailMetrics", "name": "RecognizedRevenue", "owners": owners,
        "description": "Sum of completed order amounts in Iceberg gold. Pending and cancelled orders are excluded. All amounts are SGD.",
    })
    client.request("PUT", "/classifications", {
        "name": "LabSensitivity", "description": "Synthetic classifications for the lab.",
    })
    sensitive = client.request("PUT", "/tags", {
        "classification": "LabSensitivity", "name": "Personal",
        "description": "Personal contact data; all lab values are synthetic.",
    })
    client.request("PUT", "/classifications", {
        "name": "DataLayer", "description": "Operational raw data and consumption-ready gold data.",
        "mutuallyExclusive": True,
    })
    for layer in ["Raw", "Gold"]:
        client.request("PUT", "/tags", {
            "classification": "DataLayer", "name": layer, "description": layer + " layer in the federation example.",
        })
    tables = {}
    descriptions = {
        "customers": "RAW: Customer application writes to PostgreSQL operations.crm.customers. Email values use example.test.",
        "orders": "RAW: Order application writes to MySQL commerce.orders. Amounts are SGD; only completed orders contribute to revenue.",
        "orders_enriched": "GOLD: Trino joins MySQL orders with PostgreSQL customers and writes this Iceberg table. A left join preserves unmatched orders for quality checks.",
        "daily_revenue": "GOLD: Trino aggregates Iceberg orders_enriched by date and country. Completed orders only, in SGD.",
    }
    for name, description in descriptions.items():
        table = client.table(name)
        owner_name = {"orders": "commerce_producers", "customers": "crm_producers"}.get(name, "analytics_producers")
        layer = "Gold" if name in ["orders_enriched", "daily_revenue"] else "Raw"
        tags = [{"tagFQN": "DataLayer." + layer, "source": "Classification",
                 "labelType": "Manual", "state": "Confirmed"}]
        if name == "daily_revenue":
            tags.append({"tagFQN": term["fullyQualifiedName"], "source": "Glossary",
                         "labelType": "Manual", "state": "Confirmed"})
        patch = [{"op": "add", "path": "/" + field, "value": value}
                 for field, value in {"description": description, "owners": [reference(teams[owner_name], "team")],
                                      "tags": tags,
                                      "domains": [reference(domain, "domain")]}.items()]
        if name == "customers":
            index = next(i for i, col in enumerate(table["columns"]) if col["name"] == "email")
            patch.append({"op": "add", "path": f"/columns/{index}/tags", "value": [{
                "tagFQN": sensitive["fullyQualifiedName"], "source": "Classification",
                "labelType": "Manual", "state": "Confirmed",
            }]})
        client.request("PATCH", "/tables/" + table["id"], patch)
        tables[name] = table
    product = client.request("PUT", "/dataProducts", {
        "name": "RetailGoldRevenue", "displayName": "Retail Gold Revenue", "owners": owners,
        "description": "Consumption tables in Iceberg, built by Trino from operational MySQL orders and PostgreSQL customers. All amounts are SGD. Follow lineage to the raw inputs.",
        "domains": [domain["fullyQualifiedName"]],
        "assets": [reference(tables[n], "table") for n in ["orders_enriched", "daily_revenue"]],
    })
    for name in ["orders_enriched", "daily_revenue"]:
        table = tables[name]
        client.request("PATCH", "/tables/" + table["id"], [{
            "op": "add", "path": "/dataProducts", "value": [reference(product, "dataProduct")],
        }])
    print("Enriched four assets with producer owners, Raw/Gold tags, and the RetailGoldRevenue consumption product.", flush=True)


def inspect():
    client = Metadata()
    for name in ASSETS:
        table = client.table(name)
        print(json.dumps({
            "table": table["fullyQualifiedName"], "columns": [c["name"] for c in table["columns"]],
            "owners": [o.get("name") for o in table.get("owners", [])],
            "domains": [d.get("name") for d in table.get("domains", [])],
            "dataProducts": [p.get("name") for p in table.get("dataProducts", [])],
        }))
    for test in test_cases(client):
        result = test.get("testCaseResult") or {}
        print(json.dumps({"test": test["name"], "status": result.get("testCaseStatus"), "timestamp": result.get("timestamp")}))
    table = client.table("daily_revenue")
    lineage = client.request("GET", "/lineage/table/" + table["id"] + "?upstreamDepth=2&downstreamDepth=1")
    print(json.dumps({"revenue_upstream_edges": lineage.get("upstreamEdges", [])}))


def query(statement):
    result = compose("exec", "-T", "trino", "trino", "--user", "verifier",
                     "--output-format", "JSON", "--execute", statement,
                     capture_output=True, text=True)
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def verify(state):
    """Assert real source/gold data, catalog enrichment, quality, and SQL lineage."""
    expected_rows = 6 if state == "baseline" else 7
    expected_revenue = {"baseline": 430, "updated": 455, "broken": 420}[state]
    catalog_names = {next(iter(row.values())) for row in query("SHOW CATALOGS")}
    assert {"mysql", "postgres", "iceberg"} <= catalog_names, catalog_names
    source_rows = query("SELECT count(*) AS n FROM mysql.commerce.orders")[0]["n"]
    gold_rows = query("SELECT count(*) AS n FROM iceberg.gold.orders_enriched")[0]["n"]
    assert source_rows == gold_rows == expected_rows, (source_rows, gold_rows)
    assert query("SELECT count(*) AS n FROM postgres.crm.customers")[0]["n"] == 3
    revenue = query("SELECT sum(revenue) AS amount FROM iceberg.gold.daily_revenue")[0]["amount"]
    assert Decimal(str(revenue)) == expected_revenue, revenue
    revenue_rows = query("SELECT * FROM iceberg.gold.daily_revenue ORDER BY revenue_date, country")
    expected_groups = {
        ("2026-09-01", "GB"): (80, 1),
        ("2026-09-01", "SG"): (120, 1),
        ("2026-09-02", "SG"): (230, 2),
    }
    if state == "updated":
        expected_groups[("2026-09-02", "GB")] = (25, 1)
    elif state == "broken":
        expected_groups[("2026-09-02", None)] = (-10, 1)
    actual_groups = {(r["revenue_date"], r["country"]):
                     (Decimal(str(r["revenue"])), r["completed_orders"]) for r in revenue_rows}
    assert len(revenue_rows) == len(expected_groups) and actual_groups == expected_groups, revenue_rows
    defects = query("SELECT count(*) - count(DISTINCT order_id) AS duplicate_ids, "
                    "count_if(customer_id IS NULL) AS missing_customer_ids, "
                    "count_if(country IS NULL) AS unmatched_customers, "
                    "count_if(amount < 0) AS negative_amounts FROM iceberg.gold.orders_enriched")[0]
    assert defects == {"duplicate_ids": 0, "missing_customer_ids": 0,
                       "unmatched_customers": int(state == "broken"),
                       "negative_amounts": int(state == "broken")}, defects
    files = query('SELECT file_path, record_count FROM iceberg.gold."orders_enriched$files"')
    assert files and all(f["file_path"].startswith("s3://warehouse/") for f in files), files
    assert sum(f["record_count"] for f in files) == expected_rows
    snapshots = query('SELECT snapshot_id, operation FROM iceberg.gold."orders_enriched$snapshots"')
    assert snapshots
    revenue_files = query('SELECT file_path, record_count FROM iceberg.gold."daily_revenue$files"')
    assert revenue_files and all(f["file_path"].startswith("s3://warehouse/") for f in revenue_files)
    assert sum(f["record_count"] for f in revenue_files) == len(expected_groups)
    revenue_snapshots = query('SELECT snapshot_id, operation FROM iceberg.gold."daily_revenue$snapshots"')
    assert revenue_snapshots
    client = Metadata()
    tables = {name: client.table(name) for name in ASSETS}
    for name, table in tables.items():
        gold = name in ["orders_enriched", "daily_revenue"]
        layer = "Gold" if gold else "Raw"
        assert any(t["tagFQN"] == "DataLayer." + layer for t in table.get("tags", [])), name
        expected_owner = {"orders": "commerce_producers", "customers": "crm_producers"}.get(name, "analytics_producers")
        assert any(o["name"] == expected_owner for o in table.get("owners", [])), name
        assert table.get("description"), name
        assert any(d["name"] == "Retail" for d in table.get("domains", [])), name
        if gold:
            assert table["tableType"] == "Iceberg", (name, table["tableType"])
            assert any(p["name"] == "RetailGoldRevenue" for p in table.get("dataProducts", [])), name
        else:
            assert not table.get("dataProducts"), name
    tags = next(col["tags"] for col in tables["customers"]["columns"] if col["name"] == "email")
    assert any(t["tagFQN"] == "LabSensitivity.Personal" for t in tags)
    assert all(c["name"] != "email" for name in ["orders_enriched", "daily_revenue"]
               for c in tables[name]["columns"])
    assert any(t["tagFQN"] == "RetailMetrics.RecognizedRevenue"
               for t in tables["daily_revenue"].get("tags", []))
    profile = client.request("GET", "/tables/" + GOLD_ORDERS + "/tableProfile/latest")["profile"]
    assert profile["rowCount"] == expected_rows and profile["columnCount"] == 7, profile
    search = client.request("GET", "/search/query?" + urllib.parse.urlencode({
        "q": FQN + ASSETS["daily_revenue"], "index": "table_search_index",
    }))
    assert any(hit["_source"]["fullyQualifiedName"] == FQN + ASSETS["daily_revenue"]
               for hit in search["hits"]["hits"]), search
    lineage = client.request("GET", "/lineage/table/" + tables["daily_revenue"]["id"] +
                             "?upstreamDepth=2&downstreamDepth=1")
    names = {t["id"]: t["fullyQualifiedName"] for t in tables.values()}
    edges = {(names[e["fromEntity"]], names[e["toEntity"]]) for e in lineage["upstreamEdges"]}
    expected_edges = {(FQN + ASSETS[a], FQN + ASSETS[b]) for a, b in [
        ("orders", "orders_enriched"), ("customers", "orders_enriched"), ("orders_enriched", "daily_revenue"),
    ]}
    assert edges == expected_edges, edges
    column_edges = set()
    for edge in lineage["upstreamEdges"]:
        details = edge["lineageDetails"]
        assert details["source"] == "QueryLineage", details
        assert "CREATE OR REPLACE TABLE" in details["sqlQuery"].upper(), details
        for mapping in details["columnsLineage"]:
            column_edges.update((f, mapping["toColumn"]) for f in mapping["fromColumns"])
    for source, destination in [
        (FQN + ASSETS["orders"] + ".amount", GOLD_ORDERS + ".amount"),
        (FQN + ASSETS["customers"] + ".country", GOLD_ORDERS + ".country"),
        (GOLD_ORDERS + ".amount", FQN + ASSETS["daily_revenue"] + ".revenue"),
        (GOLD_ORDERS + ".country", FQN + ASSETS["daily_revenue"] + ".country"),
        (GOLD_ORDERS + ".ordered_at", FQN + ASSETS["daily_revenue"] + ".revenue_date"),
        (GOLD_ORDERS + ".order_id", FQN + ASSETS["daily_revenue"] + ".completed_orders"),
    ]:
        assert (source, destination) in column_edges, (source, destination)
    results = {t["name"]: t["testCaseResult"] for t in test_cases(client)}
    statuses = {name: result["testCaseStatus"] for name, result in results.items()}
    expected_statuses = {name: "Failed" if state == "broken" and name in [
        "customer_country_required", "nonnegative_amount"] else "Success" for name in TESTS}
    assert statuses == expected_statuses, statuses
    agreement = client.request("GET", "/dataContracts/entity?entityType=table&entityId=" + tables["orders_enriched"]["id"])
    contract_result = client.request("GET", "/dataContracts/" + agreement["id"] + "/results/latest")
    assert contract_result["contractExecutionStatus"] == ("Failed" if state == "broken" else "Success"), contract_result
    assert contract_result["schemaValidation"]["passed"] == 7, contract_result
    assert contract_result["semanticsValidation"]["passed"] == 1, contract_result
    assert contract_result["qualityValidation"]["passed"] == (2 if state == "broken" else 4), contract_result
    assert contract_result["qualityValidation"]["failed"] == (2 if state == "broken" else 0), contract_result
    evidence = {
        "checkedAtEpochSeconds": time.time(), "state": state,
        "catalogs": sorted(catalog_names), "sourceOrderCount": source_rows, "goldOrderCount": gold_rows,
        "revenueSGD": revenue, "revenueRows": revenue_rows, "goldDefects": defects,
        "goldDataFiles": files, "goldSnapshots": snapshots,
        "revenueDataFiles": revenue_files, "revenueSnapshots": revenue_snapshots,
        "tableLineage": sorted(edges), "columnLineage": sorted(column_edges),
        "lineageSource": "QueryLineage", "quality": statuses,
        "qualityTimestamps": {name: result["timestamp"] for name, result in results.items()},
        "contractId": agreement["id"], "contract": contract_result,
        "ordersProfile": profile, "searchVerified": True,
        "tables": [{"id": t["id"], "fqn": t["fullyQualifiedName"], "type": t["tableType"],
                    "owners": [o["name"] for o in t.get("owners", [])],
                    "domains": [d["name"] for d in t.get("domains", [])],
                    "dataProducts": [p["name"] for p in t.get("dataProducts", [])],
                    "tags": [tag["tagFQN"] for tag in t.get("tags", [])]}
                   for t in tables.values()],
    }
    (ROOT / ".runtime").mkdir(exist_ok=True)
    destination = ROOT / ".runtime" / ("federation-" + state + ".json")
    destination.write_text(json.dumps(evidence, indent=2) + "\n")
    print("PASS: " + state + " federation data, Iceberg files, raw-to-gold lineage, quality, and contract.")
    print("Evidence: " + str(destination))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=[
        "up", "seed", "ingest", "enrich", "profile", "quality", "lineage",
        "break-quality", "new-order", "transform", "refresh", "check", "inspect", "contract", "verify", "demo", "down",
        "csv-reset", "csv-change", "csv-batch", "csv-verify",
    ])
    parser.add_argument("--state", choices=["baseline", "updated", "broken"], default="baseline",
                        help="Expected state for verify")
    args = parser.parse_args()
    command = args.command
    if command == "up":
        compose("up", "-d", "--wait", "--wait-timeout", "600")
    elif command == "down":
        compose("down")
    elif command == "seed":
        seed()
    elif command in ["break-quality", "new-order"]:
        native_sql("mysql", command)
    elif command in ["transform", "check"]:
        sql(command)
    elif command == "ingest":
        workflow("ingest", "metadata")
    elif command == "enrich":
        enrich()
    elif command == "profile":
        workflow("profile", "profiler")
    elif command == "quality":
        workflow("test", "quality")
    elif command == "lineage":
        workflow("ingest", "lineage")
    elif command == "inspect":
        inspect()
    elif command == "contract":
        contract()
    elif command == "verify":
        verify(args.state)
    elif command.startswith("csv-"):
        from batch import demo as csv_demo
        if command == "csv-reset":
            csv_demo.reset()
        elif command == "csv-change":
            csv_demo.change()
        elif command == "csv-batch":
            csv_demo.run()
        else:
            csv_demo.verify(args.state)
    elif command in ["demo", "refresh"]:
        if command == "demo":
            seed()
        sql("transform")
        workflow("ingest", "metadata")
        enrich()
        workflow("profile", "profiler")
        workflow("test", "quality")
        contract()
        workflow("ingest", "lineage")
        inspect()
        from batch import demo as csv_demo
        if command == "demo":
            csv_demo.reset()
        csv_demo.run()


if __name__ == "__main__":
    main()
