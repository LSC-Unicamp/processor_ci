"""The sealed catalog migration keeps ambiguity visible and leaves inputs intact."""

from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

from processorci.catalog import Catalog
from processorci.config_migration import migrate_entry
from processorci.contracts import contract_api


ROOT = Path(__file__).resolve().parents[1]


class ConfigMigrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog(ROOT)

    def test_exact_projection_and_reviewed_stage_differences(self):
        pico = self.catalog.get("picorv32")
        draft, row = migrate_entry(pico)
        self.assertEqual(row["status"], "draft")
        self.assertEqual(draft["source_revision"], pico.source_revision)
        self.assertEqual(draft["repository"], json.loads(pico.config_path.read_text())["repository"])
        self.assertEqual(draft["source_sets"]["files"], ["picorv32.v"])
        self.assertEqual(draft["isa"], {"claim": "rv32i", "status": "declared"})
        self.assertEqual(row["qualification"], "not_run")
        self.assertIn("is_simulable", row["unmapped_fields"])
        self.assertEqual(draft["tool_options"]["simulation"]["flags"]["verilator"],
                         ["--language", "1800-2017"])

        kianv, _ = migrate_entry(self.catalog.get("KianV"))
        self.assertEqual(kianv["tool_options"]["simulation"]["defines"],
                         ["NUM_ENTRIES_ITLB=64", "NUM_ENTRIES_DTLB=64"])
        self.assertIn("-DNUM_ENTRIES_ITLB=64",
                      kianv["tool_options"]["simulation"]["flags"]["verilator"])

        patched, row = migrate_entry(self.catalog.get("Anfield"))
        recipe = patched["preparation"]["reviewed_patches"][0]
        self.assertEqual(recipe["kind"], "legacy_rvbench_patch")
        self.assertEqual(recipe["review_status"], "source_pinned_pending_replay")
        self.assertTrue(row["patch_review_required"])
        self.assertNotIn("patch", row["unmapped_fields"])

        generated, _ = migrate_entry(self.catalog.get("VexRiscv"))
        generator = generated["preparation"]["generator"]
        self.assertEqual(generator["base_revision"], self.catalog.get("VexRiscv").source_revision)
        self.assertEqual(generator["review_status"], "source_pinned_pending_replay")

        metrics, _ = migrate_entry(self.catalog.get("RISCuinho"))
        self.assertEqual(metrics["tool_options"]["fpga_metrics"]["defines"], ["SIMULATION"])
        asic, _ = migrate_entry(self.catalog.get("RS5"))
        self.assertEqual(asic["tool_options"]["asic"]["flags"]["slang"], ["--single-unit"])

        vhdl, _ = migrate_entry(self.catalog.get("NOEL-V"))
        self.assertEqual(vhdl["source_sets"]["files"][0]["library"], "gaisler")
        self.assertEqual(vhdl["source_sets"]["vhdl"], {"default_library": "gaisler"})

        ibex, row = migrate_entry(self.catalog.get("ibex"))
        self.assertEqual(row["status"], "draft")
        self.assertTrue(row["simulation_stage_projected"])
        self.assertEqual(len(ibex["source_sets"]["stages"]["simulation"]["exclude"]), 50)
        self.assertIn("ordered_override", ibex["source_sets"]["stages"]["simulation"])

        sargantana, row = migrate_entry(self.catalog.get("Sargantana"))
        self.assertEqual(len(row["source_normalizations"]), 1)
        self.assertEqual((row["source_normalizations"][0]["first_index"],
                          row["source_normalizations"][0]["removed_index"]), (60, 145))
        self.assertEqual(len(sargantana["source_sets"]["files"]), 150)

    def test_command_writes_reviewable_corpus_without_touching_imports(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "neutral"
            command = [sys.executable, str(ROOT / "scripts/migrate_catalog_configs.py"),
                       "--output-dir", str(target)]
            run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            report = json.loads((target / "migration-report.json").read_text())
            self.assertEqual(report["counts"], {"selected": 202, "draft": 202, "blocked": 0})
            self.assertEqual(len(list(target.glob("*.json"))), 203)
            self.assertEqual(sum(row["simulation_stage_projected"] for row in report["entries"]), 21)
            self.assertTrue((target / "ibex.json").exists())
            self.assertTrue((target / "picorv32.json").exists())
            api = contract_api()
            for entry in self.catalog.entries:
                with self.subTest(config=entry.config_key):
                    flat = json.loads(entry.config_path.read_bytes())
                    neutral = json.loads((target / f"{entry.config_key}.json").read_bytes())
                    core = api.load_core(neutral, config_key=entry.config_key)
                    def paths(items):
                        return [item["file"] if isinstance(item, dict) else item
                                for item in items]
                    base = list(dict.fromkeys(paths(flat["files"])))
                    simulation = paths(flat["sim_files"]) if flat.get("sim_files") else base
                    self.assertEqual(core.sources("normal")["rtl_files"], base)
                    self.assertEqual(core.sources("simulation")["rtl_files"], simulation)
            repeat = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(repeat.returncode, 0)
            self.assertIn("already exists", repeat.stderr)


if __name__ == "__main__":
    unittest.main()
