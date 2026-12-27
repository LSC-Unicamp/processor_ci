"""The sealed catalog migration keeps ambiguity visible and leaves inputs intact."""

from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

from processorci.catalog import Catalog
from processorci.config_migration import migrate_entry


ROOT = Path(__file__).resolve().parents[1]


class ConfigMigrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog(ROOT)

    def test_exact_projection_and_ambiguous_entries(self):
        pico = self.catalog.get("picorv32")
        draft, row = migrate_entry(pico)
        self.assertEqual(row["status"], "draft")
        self.assertEqual(draft["source_revision"], pico.source_revision)
        self.assertEqual(draft["repository"], json.loads(pico.config_path.read_text())["repository"])
        self.assertEqual(draft["source_sets"]["files"], ["picorv32.v"])
        self.assertEqual(draft["isa"], {"claim": "rv32i", "status": "declared"})
        self.assertEqual(row["qualification"], "not_run")
        self.assertIn("is_simulable", row["unmapped_fields"])

        vhdl, _ = migrate_entry(self.catalog.get("NOEL-V"))
        self.assertEqual(vhdl["source_sets"]["files"][0]["library"], "gaisler")
        self.assertEqual(vhdl["source_sets"]["vhdl"], {"default_library": "gaisler"})

        for key, expected in (("ibex", "sim_files differs"),
                              ("Sargantana", "duplicate source paths")):
            with self.subTest(key=key):
                draft, row = migrate_entry(self.catalog.get(key))
                self.assertIsNone(draft)
                self.assertEqual(row["status"], "blocked")
                self.assertIn(expected, row["blockers"][0])

    def test_command_writes_reviewable_corpus_without_touching_imports(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "neutral"
            command = [sys.executable, str(ROOT / "scripts/migrate_catalog_configs.py"),
                       "--output-dir", str(target)]
            run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            report = json.loads((target / "migration-report.json").read_text())
            self.assertEqual(report["counts"], {"selected": 202, "draft": 180, "blocked": 22})
            self.assertEqual(len(list(target.glob("*.json"))), 181)
            self.assertFalse((target / "ibex.json").exists())
            self.assertTrue((target / "picorv32.json").exists())
            repeat = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(repeat.returncode, 0)
            self.assertIn("already exists", repeat.stderr)


if __name__ == "__main__":
    unittest.main()
