"""Exercise URL intake and moving-commit registry against a real local Git remote."""

from pathlib import Path
import subprocess
import tempfile
import unittest

from processorci.registry import CoreRegistry, RegistryError
from processorci.repository import RepositoryError, canonical_repository_url, fetch_repository


def git(*args: str, cwd: Path | None = None) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, text=True,
                            capture_output=True, check=True)
    return result.stdout.strip()


class RepositoryRegistryTest(unittest.TestCase):
    def test_generated_output_keeps_prior_checkout_and_uses_clean_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            git("init", "-b", "main", cwd=source)
            git("config", "user.name", "Test", cwd=source)
            git("config", "user.email", "test@example.invalid", cwd=source)
            (source / "generator.txt").write_text("source\n")
            git("add", "generator.txt", cwd=source)
            git("commit", "-m", "source", cwd=source)
            remote = root / "remote.git"
            git("clone", "--bare", str(source), str(remote))

            first = fetch_repository(remote.as_uri(), root / "work", allow_local=True)
            (first.checkout / "generated.v").write_text("module generated; endmodule\n")
            retry = fetch_repository(remote.as_uri(), root / "work", allow_local=True)
            self.assertEqual(retry.sha, first.sha)
            self.assertNotEqual(retry.checkout, first.checkout)
            self.assertFalse((retry.checkout / "generated.v").exists())
            self.assertEqual((first.checkout / "generated.v").read_text(),
                             "module generated; endmodule\n")

    def test_unavailable_submodule_is_classified_without_source_promotion(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            remote = root / "remote.git"
            source.mkdir()
            git("init", "-b", "main", cwd=source)
            git("config", "user.name", "Test", cwd=source)
            git("config", "user.email", "test@example.invalid", cwd=source)
            (source / ".gitmodules").write_text(
                f'[submodule "missing"]\n\tpath = vendor/missing\n'
                f'\turl = {(root / "absent.git").as_uri()}\n'
            )
            git("add", ".gitmodules", cwd=source)
            git("update-index", "--add", "--cacheinfo",
                f"160000,{'1' * 40},vendor/missing", cwd=source)
            git("commit", "-m", "missing nested source", cwd=source)
            git("clone", "--bare", str(source), str(remote))

            revision = fetch_repository(remote.as_uri(), root / "work", allow_local=True)
            self.assertEqual(revision.assets.block_code, "submodule_unavailable")
            self.assertFalse(revision.assets.complete)
            self.assertEqual(revision.assets.submodules[0].path, "vendor/missing")
            self.assertFalse(revision.assets.submodules[0].initialized)

    def test_checkout_materializes_submodule_and_reports_lfs_pointer(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            deep = root / "deep-source"
            nested = root / "nested-source"
            source = root / "source"
            remote = root / "remote.git"
            for repo in (deep, nested, source):
                repo.mkdir()
                git("init", "-b", "main", cwd=repo)
                git("config", "user.name", "Test", cwd=repo)
                git("config", "user.email", "test@example.invalid", cwd=repo)
            (deep / "deep.sv").write_text("module deep; endmodule\n")
            git("add", ".", cwd=deep)
            git("commit", "-m", "deep", cwd=deep)
            (nested / "module.sv").write_text("module nested; endmodule\n")
            git("-c", "protocol.file.allow=always", "submodule", "add",
                str(deep), "deps/deep", cwd=nested)
            git("add", ".", cwd=nested)
            git("commit", "-m", "nested", cwd=nested)
            git("-c", "protocol.file.allow=always", "submodule", "add",
                str(nested), "vendor/nested", cwd=source)
            pointer_oid = "b" * 64
            (source / "asset.bin").write_text(
                "version https://git-lfs.github.com/spec/v1\n"
                f"oid sha256:{pointer_oid}\nsize 4096\n"
            )
            git("add", ".", cwd=source)
            git("commit", "-m", "top", cwd=source)
            git("clone", "--bare", str(source), str(remote))

            revision = fetch_repository(remote.as_uri(), root / "work", allow_local=True)
            assets = revision.assets.as_dict()
            self.assertFalse(assets["complete"])
            self.assertEqual(assets["submodules"], [
                {"path": "vendor/nested", "sha": git("rev-parse", "HEAD", cwd=nested),
                 "initialized": True},
                {"path": "vendor/nested/deps/deep", "sha": git("rev-parse", "HEAD", cwd=deep),
                 "initialized": True},
            ])
            self.assertEqual(assets["lfs_pointers"], [{
                "path": "asset.bin", "oid": pointer_oid, "size": 4096,
            }])
            self.assertEqual(assets["block_code"], "missing_git_lfs")
            self.assertEqual(assets["missing_tools"], ["git-lfs"])
            self.assertEqual((revision.checkout / "vendor/nested/module.sv").read_text(),
                             "module nested; endmodule\n")
            self.assertEqual(git("rev-parse", "HEAD", cwd=revision.checkout / "vendor/nested"),
                             git("rev-parse", "HEAD", cwd=nested))
            self.assertEqual((revision.checkout / "vendor/nested/deps/deep/deep.sv").read_text(),
                             "module deep; endmodule\n")

    def test_two_pushes_preserve_exact_checkouts_and_config(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            remote = root / "remote.git"
            source.mkdir()
            git("init", "-b", "main", cwd=source)
            git("config", "user.name", "Test", cwd=source)
            git("config", "user.email", "test@example.invalid", cwd=source)
            (source / "core.sv").write_text("first\n")
            git("add", ".", cwd=source)
            git("commit", "-m", "first", cwd=source)
            git("clone", "--bare", str(source), str(remote))
            git("remote", "add", "origin", str(remote), cwd=source)

            first = fetch_repository(remote.as_uri(), root / "work", allow_local=True)
            self.assertTrue(first.assets.complete)
            self.assertEqual(first.sha, git("rev-parse", "HEAD", cwd=source))
            self.assertEqual((first.checkout / "core.sv").read_text(), "first\n")
            registry = CoreRegistry(root / "registry" / "cores.json")
            registry.upsert_observed(first)
            registry.attach_config(first.core_key, digest="a" * 64, path="configs/core.json")
            registry.mark_tested(first.core_key, first.sha, qualified=True)

            (source / "core.sv").write_text("second\n")
            git("commit", "-am", "second", cwd=source)
            git("push", "origin", "main", cwd=source)
            second = fetch_repository(remote.as_uri(), root / "work", allow_local=True)
            self.assertNotEqual(first.sha, second.sha)
            self.assertEqual((first.checkout / "core.sv").read_text(), "first\n")
            self.assertEqual((second.checkout / "core.sv").read_text(), "second\n")
            queued_first = fetch_repository(remote.as_uri(), root / "work", branch="main",
                                            allow_local=True, selected_sha=first.sha)
            self.assertEqual(queued_first.sha, first.sha)
            self.assertEqual((queued_first.checkout / "core.sv").read_text(), "first\n")
            with self.assertRaises(RepositoryError) as invalid:
                fetch_repository(remote.as_uri(), root / "work", branch="main",
                                 allow_local=True, selected_sha="short")
            self.assertEqual(invalid.exception.code, "invalid_revision")
            registry.upsert_observed(second)
            registry.mark_tested(second.core_key, second.sha, qualified=False)
            entry = registry.get(second.core_key)
            self.assertEqual(entry["observed_history"], [first.sha, second.sha])
            self.assertEqual(entry["observed_commit"], second.sha)
            self.assertEqual(entry["tested_commit"], second.sha)
            self.assertEqual(entry["last_qualified_commit"], first.sha)
            self.assertEqual(entry["config"], {"digest": "a" * 64, "path": "configs/core.json"})
            registry.mark_tested(first.core_key, first.sha, qualified=True)
            self.assertEqual(registry.get(first.core_key)["tested_commit"], second.sha)
            with self.assertRaises(RegistryError):
                registry.attach_config(first.core_key, digest="b" * 64, path="configs/core.json")
            (second.checkout / "core.sv").write_text("locally changed\n")
            with self.assertRaises(RepositoryError) as raised:
                fetch_repository(str(remote), root / "work", allow_local=True)
            self.assertEqual(raised.exception.code, "checkout_conflict")

    def test_public_url_boundary_and_unknown_branch(self):
        self.assertEqual(canonical_repository_url("https://github.com/Org/Repo.git"),
                         ("https://github.com/org/repo.git", "org/repo"))
        for url in ("https://github.com/Org/Repo/tree/main",
                    "https://github.com/Org/Repo?token=x",
                    "https://github.com:bad/Org/Repo", "file:///tmp/example"):
            with self.assertRaises(RepositoryError) as raised:
                canonical_repository_url(url)
            self.assertEqual(raised.exception.code, "invalid_url")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            remote = root / "remote.git"
            git("init", "--bare", "-b", "main", str(remote))
            with self.assertRaises(RepositoryError) as raised:
                fetch_repository(remote.as_uri(), root / "work", branch="other", allow_local=True)
            self.assertEqual(raised.exception.code, "branch_missing")


if __name__ == "__main__":
    unittest.main()
