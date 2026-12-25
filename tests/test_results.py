"""Run receipts preserve comparisons while bounding raw-log storage."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from processorci.results import RunStore, _outcome_change


class RunStoreTests(unittest.TestCase):
    def test_late_old_revision_does_not_evict_newer_raw_logs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            history = [f"{number:040x}" for number in range(1, 5)]
            (root / "registry.json").write_text(json.dumps({
                "schema_version": 1, "cores": {"example/core": {
                    "branch": "main", "observed_history": history,
                }},
            }))
            store = RunStore(root)
            runs = {}
            for sha in history:
                run_id = store.start_run("example/core", "main", sha, None, {})
                store.record_stage(run_id, "directed", "passed", f"commit={sha}\n")
                runs[sha] = run_id
            for sha in reversed(history):
                store.finish_run(runs[sha], "passed")
            self.assertFalse(store.get_run(runs[history[0]])["raw_logs_available"])
            for sha in history[1:]:
                self.assertTrue(store.get_run(runs[sha])["raw_logs_available"])

    def test_nonexecuted_cases_are_not_classified_as_failures(self) -> None:
        expected = {
            (None, "blocked"): "new_blocked",
            ("blocked", "blocked"): "unchanged_blocked",
            ("passed", "blocked"): "new_blocked",
            ("failed", "unsupported"): "new_unsupported",
            ("unsupported", "unsupported"): "unchanged_unsupported",
            ("passed", "deferred"): "new_deferred",
            ("skipped", "skipped"): "unchanged_skipped",
            ("blocked", "failed"): "new_failure",
            ("passed", "crashed"): "new_failure",
            ("failed", "failed"): "unchanged_failure",
            ("failed", "crashed"): "changed_failure",
            ("failed", "passed"): "fixed_failure",
            ("blocked", "passed"): "new_pass",
        }
        for (old, new), change in expected.items():
            with self.subTest(old=old, new=new):
                self.assertEqual(_outcome_change(old, new), change)

    def test_four_revisions_keep_three_raw_log_sets_and_all_summaries(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(directory)
            run_ids = []
            for number in range(1, 5):
                sha = f"{number:040x}"
                run_id = store.start_run(
                    "example/core", "main", sha, None,
                    {"discover": "a" * 40},
                    target_digest="c" * 64,
                    package_digests={"addi": "d" * 64},
                )
                store.bind_config(run_id, "b" * 64)
                report = Path(directory) / "discover-report.json"
                report.write_text(f'{{"sha":"{sha}"}}')
                store.record_artifact(run_id, "discover", report)
                report.unlink()
                first = store.record_stage(
                    run_id, "directed", "passed" if number == 1 else "failed",
                    f"commit={sha} case=addi\n", "diagnostic\n",
                )
                if number == 2:
                    second = store.record_stage(run_id, "directed", "failed", "retry\n")
                    self.assertNotEqual(first, second)
                store.finish_run(
                    run_id, "passed" if number == 1 else "failed",
                    summary={"cases": {"addi": "passed" if number == 1 else "failed"}},
                )
                run_ids.append(run_id)

            oldest = store.get_run(run_ids[0])
            self.assertFalse(oldest["raw_logs_available"])
            self.assertEqual(oldest["summary"], {"cases": {"addi": "passed"}})
            self.assertEqual(oldest["attempts"][0]["stdout"]["bytes"], 58)
            self.assertFalse((Path(directory) / "runs" / run_ids[0] / "logs").exists())
            self.assertFalse((Path(directory) / "runs" / run_ids[0] / "artifacts").exists())
            self.assertEqual(oldest["status"], "passed")
            self.assertEqual(oldest["attempts"][0]["details"], {})
            self.assertNotIn("path", oldest["attempts"][0]["stdout"])
            self.assertNotIn("path", oldest["artifacts"][0])
            for run_id in run_ids[1:]:
                receipt = store.get_run(run_id)
                self.assertTrue(receipt["raw_logs_available"])
                self.assertTrue((Path(directory) / "runs" / run_id / "logs").is_dir())
                self.assertTrue((Path(directory) / "runs" / run_id / "artifacts").is_dir())
            self.assertEqual(len(store.get_run(run_ids[1])["attempts"]), 2)
            current = store.compare_runs(run_ids[2], run_ids[3])
            self.assertEqual(current["status"], "comparable")
            self.assertEqual(current["cases"][0]["change"], "unchanged_failure")
            self.assertTrue(current["stages"][0]["logs"]["old"]["stdout"].startswith("runs/"))
            pruned = store.compare_runs(run_ids[0], run_ids[3])
            self.assertEqual(pruned["status"], "raw_comparison_unavailable")
            self.assertEqual(pruned["cases"][0]["change"], "new_failure")
            self.assertNotIn("logs", pruned["stages"][0])

    def test_perf_targets_and_case_diagnostics_keep_distinct_raw_links(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(directory)
            ids = []
            for number, statuses in enumerate((("passed", "failed", "failed"),
                                               ("failed", "passed", "passed")), 1):
                run_id = store.start_run(
                    "core", "main", f"{number:040x}", "b" * 64,
                    {"discover": "a" * 40}, target_digest="c" * 64,
                    package_digests={"addi": "d" * 64},
                )
                for target_id, status in zip(("board-a", "board-b"), statuses[:2]):
                    store.record_stage(run_id, "perf_fpga_metrics", status,
                                       f"{target_id}: {status}\n",
                                       details={"target_id": target_id})
                store.record_stage(run_id, "tests_case", statuses[2],
                                   f"addi: {statuses[2]}\n",
                                   details={"case_id": "addi"})
                store.finish_run(run_id, "failed" if number == 1 else "passed",
                                 summary={"cases": {"addi": {
                                     "status": statuses[2],
                                     "first_diagnostic": "old failure" if number == 1 else "",
                                 }}})
                ids.append(run_id)
            compared = store.compare_runs(*ids)
            self.assertEqual(compared["status"], "comparable")
            boards = {row["target_id"]: row for row in compared["stages"]
                      if row["stage"] == "perf_fpga_metrics"}
            self.assertEqual(set(boards), {"board-a", "board-b"})
            self.assertEqual(boards["board-a"]["change"], "new_failure")
            self.assertEqual(boards["board-b"]["change"], "fixed_failure")
            self.assertTrue(boards["board-a"]["logs"]["old"]["stdout"].endswith("stdout.log"))
            self.assertEqual(compared["cases"][0]["change"], "fixed_failure")
            self.assertFalse(compared["cases"][0]["isa_regression"])
            self.assertEqual(compared["cases"][0]["old_first_diagnostic"], "old failure")
            self.assertEqual(set(compared["cases"][0]["logs"]), {"old", "new"})

    def test_missing_case_pin_and_non_equivalence_keep_diagnostics(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(directory)
            ids = []
            for number, config in enumerate(("b" * 64, "e" * 64), 1):
                run_id = store.start_run("core", "main", f"{number:040x}", config,
                                         {"discover": "a" * 40},
                                         target_digest="c" * 64,
                                         package_digests={"tests_catalog": "d" * 64})
                store.record_stage(run_id, "tests_case", "failed", "failure\n",
                                   details={"case_id": "addi"})
                store.finish_run(run_id, "failed", summary={"cases": {"addi": "failed"}})
                ids.append(run_id)
            result = store.compare_runs(*ids)
            self.assertEqual(result["status"], "non_equivalent")
            self.assertIn("config_digest_mismatch", result["reasons"])
            self.assertIn("package_digests_missing", result["reasons"])
            self.assertEqual(set(result["raw_log_examples"]), {"old", "new"})
            self.assertEqual(result["cases"], [])

    def test_changed_target_or_package_is_not_comparable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(directory)
            run_ids = []
            for number, target in enumerate(("c" * 64, "e" * 64)):
                run_id = store.start_run(
                    "core", "main", f"{number + 1:040x}", "b" * 64,
                    {"discover": "a" * 40}, target_digest=target,
                    package_digests={"addi": "d" * 64},
                )
                store.record_stage(run_id, "directed", "passed")
                store.finish_run(run_id, "passed", summary={"cases": {"addi": "passed"}})
                run_ids.append(run_id)
            result = store.compare_runs(*run_ids)
            self.assertEqual(result["status"], "non_equivalent")
            self.assertEqual(result["reasons"], ["target_digest_mismatch"])
            self.assertEqual(result["cases"], [])

    def test_distinct_admitted_profiles_are_not_comparable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(directory)
            ids = []
            for number, profile in enumerate(("a" * 64, "e" * 64), 1):
                run_id = store.start_run(
                    "core", "main", f"{number:040x}", "b" * 64,
                    {"wrapper": "c" * 40}, profile_id=profile,
                    target_digest="d" * 64, package_digests={"addi": "f" * 64})
                store.finish_run(run_id, "passed")
                ids.append(run_id)
            compared = store.compare_runs(*ids)
            self.assertEqual(compared["status"], "non_equivalent")
            self.assertEqual(compared["reasons"], ["profile_id_mismatch"])

    def test_completed_run_cannot_be_rewritten(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(directory)
            run_id = store.start_run("core", "main", "1" * 40, None, {})
            store.record_stage(run_id, "discover", "blocked", stderr="no top")
            store.finish_run(run_id, "blocked")
            with self.assertRaises(ValueError):
                store.record_stage(run_id, "discover", "passed")
            with self.assertRaises(ValueError):
                store.finish_run(run_id, "passed")


if __name__ == "__main__":
    unittest.main()
