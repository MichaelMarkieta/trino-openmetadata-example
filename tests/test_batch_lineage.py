"""Check field provenance and reject definitions the Hop adapter cannot explain."""
import shutil
import tempfile
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET

from batch.demo import expected_rows
from batch.lineage import analyze

PROJECT = Path(__file__).resolve().parents[1] / "batch/hop"


class HopLineageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name) / "project"
        shutil.copytree(PROJECT, self.project)

    def change_xml(self, edit):
        path = self.project / "order-adjustments.hpl"
        tree = ET.parse(path)
        edit(tree.getroot())
        tree.write(path)

    def test_cents_and_text_keep_their_actual_source_columns(self):
        spec = analyze(self.project)
        mapping = {m["toColumn"]: m for m in spec["columnMappings"]}
        self.assertEqual(mapping["adjustment_sgd"]["origins"], ["adjustment_cents"])
        self.assertEqual(mapping["adjustment_sgd"]["expression"], "(adjustment_cents / 100)")
        self.assertEqual(mapping["reason"]["expression"], "UPPER(TRIM(reason))")
        self.assertEqual(spec["target"], "iceberg.batch.order_adjustments_load")

    def test_lineage_follows_changed_output_mapping(self):
        def edit(root):
            output = next(t for t in root.findall("transform") if t.findtext("type") == "TableOutput")
            output.find("fields/field/column_name").text = "renamed_adjustment_id"
        self.change_xml(edit)
        mapping = analyze(self.project)["columnMappings"][0]
        self.assertEqual(mapping["toColumn"], "renamed_adjustment_id")
        self.assertEqual(mapping["origins"], ["adjustment_id"])

    def test_unknown_transform_is_not_reported_as_identity(self):
        self.change_xml(lambda root: root.find("transform/type").__setattr__("text", "ScriptValueMod"))
        with self.assertRaisesRegex(ValueError, "Unsupported Hop transform"):
            analyze(self.project)

    def test_disabled_path_is_not_reported_as_executed(self):
        self.change_xml(lambda root: root.find("order/hop/enabled").__setattr__("text", "N"))
        with self.assertRaisesRegex(ValueError, "Disabled"):
            analyze(self.project)

    def test_case_normalized_duplicate_ids_are_rejected(self):
        path = Path(self.temp.name) / "duplicate.csv"
        path.write_text("adjustment_id,order_id,adjustment_cents,reason\na,101,-100,test\n A ,102,-200,test\n")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            expected_rows(path)

    def test_fractional_cents_are_rejected(self):
        path = Path(self.temp.name) / "fraction.csv"
        path.write_text("adjustment_id,order_id,adjustment_cents,reason\na,101,1.2,test\n")
        with self.assertRaisesRegex(ValueError, "integer cents"):
            expected_rows(path)


if __name__ == "__main__":
    unittest.main()
