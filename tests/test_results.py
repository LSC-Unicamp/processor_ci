"""Run receipts preserve comparisons while bounding raw-log storage."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from processorci.results import RunStore


class RunStoreTests(unittest.TestCase):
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
