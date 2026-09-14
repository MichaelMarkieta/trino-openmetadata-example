"""Extract this Hop pipeline's field provenance from its executable HPL metadata.

This deliberately supports the five transform types used in the demo, rather
than guessing lineage for arbitrary Hop plugins or scripts. Unknown transforms,
branching, disabled hops and unresolved fields fail before publishing lineage.
"""
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def analyze(project):
    project = Path(project)
    root = ET.parse(project / "order-adjustments.hpl").getroot()
    transforms = {t.findtext("name"): t for t in root.findall("transform")}
    if len(transforms) != len(root.findall("transform")):
        raise ValueError("Duplicate Hop transform name")
    links = []
    for hop in root.findall("order/hop"):
        if hop.findtext("enabled") != "Y":
            raise ValueError("Disabled Hop links are not supported by this adapter")
        links.append((hop.findtext("from"), hop.findtext("to")))
    starts = set(transforms) - {b for _, b in links}
    if len(starts) != 1 or len(links) != len(transforms) - 1:
        raise ValueError("Expected one linear Hop pipeline")
    sequence = [starts.pop()]
    while len(sequence) < len(transforms):
        next_names = [b for a, b in links if a == sequence[-1]]
        if len(next_names) != 1 or next_names[0] in sequence:
            raise ValueError("Branched or cyclic Hop pipeline is unsupported")
        sequence.append(next_names[0])
    fields, columns, tasks, mappings = {}, [], [], []
    source_file = target = None
    for name in sequence:
        node = transforms[name]
        kind = node.findtext("type")
        notes = []
        if node.findtext("copies", "1") != "1":
            raise ValueError("The demo adapter expects one copy per transform")
        if kind == "CSVInput":
            source_file = node.findtext("filename")
            for field in node.findall("fields/field"):
                key, data_type = field.findtext("name"), field.findtext("type")
                fields[key] = {"origins": [key], "expression": key}
                column = {"name": key, "dataType": {"String": "VARCHAR", "Integer": "BIGINT", "BigNumber": "DECIMAL"}[data_type]}
                if data_type == "String":
                    column["dataLength"] = 256
                elif data_type == "BigNumber":
                    column.update(precision=18, scale=0)
                columns.append(column)
            notes.append(f"Read {len(columns)} typed columns from {source_file}.")
        elif kind == "StringOperations":
            for field in node.findall("fields/field"):
                source = field.findtext("in_stream_name")
                destination = field.findtext("out_stream_name") or source
                value = dict(fields[source])
                trim = field.findtext("trim_type", "none")
                case = field.findtext("lower_upper", "none")
                if trim not in ("none", "both") or case not in ("none", "upper"):
                    raise ValueError("Unsupported string transformation")
                if trim == "both":
                    value["expression"] = "TRIM(" + value["expression"] + ")"
                if case == "upper":
                    value["expression"] = "UPPER(" + value["expression"] + ")"
                fields[destination] = value
                notes.append(f"{destination} = {value['expression']}")
        elif kind == "Constant":
            for field in node.findall("fields/field"):
                fields[field.findtext("name")] = {"origins": [], "expression": field.findtext("nullif")}
                notes.append(f"{field.findtext('name')} = {field.findtext('nullif')} ({field.findtext('type')})")
        elif kind == "Calculator":
            for calc in node.findall("calculation"):
                if calc.findtext("calc_type") != "DIVIDE" or calc.findtext("remove") != "N":
                    raise ValueError("Unsupported calculator operation")
                a, b = fields[calc.findtext("field_a")], fields[calc.findtext("field_b")]
                fields[calc.findtext("field_name")] = {
                    "origins": sorted(set(a["origins"] + b["origins"])),
                    "expression": f"({a['expression']} / {b['expression']})",
                }
                notes.append(f"{calc.findtext('field_name')} = {fields[calc.findtext('field_name')]['expression']} ({calc.findtext('value_type')})")
        elif kind == "TableOutput":
            if node.findtext("specify_fields") != "Y":
                raise ValueError("Explicit JDBC output fields are required")
            connection = json.loads((project / "metadata/rdbms" / (node.findtext("connection") + ".json")).read_text())
            config = connection["rdbms"]["GENERIC"]
            if config["attributes"]["CUSTOM_DRIVER_CLASS"] != "io.trino.jdbc.TrinoDriver":
                raise ValueError("Expected the real Trino JDBC driver")
            catalog = config["manualUrl"].split("/", 3)[3].split("/")[0]
            target = ".".join([catalog, node.findtext("schema"), node.findtext("table")])
            for field in node.findall("fields/field"):
                stream = field.findtext("stream_name")
                mappings.append({"toColumn": field.findtext("column_name"), **fields[stream]})
            notes.append("Insert " + ", ".join(m["toColumn"] for m in mappings) +
                         f" into {target} through Trino JDBC connection {node.findtext('connection')}.")
        else:
            raise ValueError("Unsupported Hop transform: " + str(kind))
        tasks.append({"name": name, "taskType": kind,
                      "downstreamTasks": [b for a, b in links if a == name],
                      "description": "; ".join(notes)})
    if not source_file or not target or not mappings:
        raise ValueError("Missing CSV input or JDBC output metadata")
    return {"name": root.findtext("info/name"), "sourceFile": source_file,
            "target": target, "columns": columns, "columnMappings": mappings, "tasks": tasks}
