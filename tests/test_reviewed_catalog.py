"""Integrity of the versioned RV-Bench correction 5 reference corpus."""

import hashlib
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
VERSION = "rvbench-v1.0-correction5-8653260"
CONFIG_ROOT = ROOT / "configs" / VERSION
WRAPPER_ROOT = ROOT / "wrappers" / VERSION
CATALOG = CONFIG_ROOT / "catalog.json"


class ReviewedCatalogTest(unittest.TestCase):
    def test_sealed_selection_and_imported_files(self):
        catalog = json.loads(CATALOG.read_text())
        edition = json.loads((CONFIG_ROOT / "edition.json").read_text())
        selection = json.loads((CONFIG_ROOT / "selection.json").read_text())
        source = catalog["source"]

        self.assertEqual(source["revision"], "8653260884c275554f287f755353e64176acb238")
        self.assertEqual((source["edition"], source["correction"]), ("v1.0", 5))
        self.assertEqual(source["edition_identity"], edition["identity"])
        self.assertEqual((edition["edition"], edition["correction"]), ("v1.0", 5))

        keys = selection["config_keys"]
        self.assertEqual(len(keys), 202)
        self.assertEqual(len(set(keys)), len(keys))
        self.assertEqual([row["config_key"] for row in catalog["configs"]], keys)
        self.assertEqual(
            set(edition["membership"]["cores"]),
            {f"config/cores/{key}.json" for key in keys},
        )

        records = [source["edition_file"], source["selection"], source["core_lock"]]
        statuses = {"validated": 0, "unvalidated": 0, "unrecorded": 0}
        for row in catalog["configs"]:
            key = row["config_key"]
            config_record = row["config"]
            self.assertEqual(config_record["source_path"], f"config/cores/{key}.json")
            config = ROOT / config_record["path"]
            json.loads(config.read_text())
            records.append(config_record)

            self.assertTrue(row["wrappers"], key)
            for item in row["wrappers"] + row["review_metadata"]:
                self.assertTrue(item["source_path"].startswith(f"overlay/{key}/wrappers/"))
                self.assertEqual(Path(item["path"]).parent, Path("wrappers") / VERSION / "cores" / key)
                records.append(item)

            bundle = next(
                (item for item in row["review_metadata"] if Path(item["path"]).name == "bundle.json"),
                None,
            )
            if bundle is None:
                expected = "unrecorded"
            else:
                validated = json.loads((ROOT / bundle["path"]).read_text())["validated"]
                expected = "validated" if validated is True else "unvalidated"
            self.assertEqual(row["rvbench_wrapper_validation"]["status"], expected)
            statuses[expected] += 1

        records.extend(catalog["shared_wrapper_files"])
        self.assertEqual(statuses, {"validated": 134, "unvalidated": 4, "unrecorded": 64})
        self.assertEqual(catalog["wrapper_validation_counts"], statuses)
        self.assertEqual(catalog["config_count"], len(keys))
        self.assertEqual(catalog["wrapper_hdl_count"], sum(len(row["wrappers"]) for row in catalog["configs"]))
        self.assertEqual(catalog["review_metadata_count"], sum(len(row["review_metadata"]) for row in catalog["configs"]))

        imported = set()
        for item in records:
            relative = Path(item["path"])
            self.assertNotIn(relative, imported)
            imported.add(relative)
            path = ROOT / relative
            self.assertTrue(path.is_file() and not path.is_symlink(), str(path))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(digest, item["sha256"], item["path"])
            if item["source_path"] != "config/edition.json":
                self.assertEqual(digest, edition["inputs"]["files"][item["source_path"]])

        actual = {
            path.relative_to(ROOT)
            for directory in (CONFIG_ROOT, WRAPPER_ROOT)
            for path in directory.rglob("*")
            if path.is_file()
        }
        self.assertEqual(actual - {CATALOG.relative_to(ROOT)}, imported)


if __name__ == "__main__":
    unittest.main()
