"""Resolve a tracked repository to an exact, isolated source revision."""

from __future__ import annotations

from dataclasses import dataclass
import fcntl
import hashlib
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import tempfile
from urllib.parse import unquote, urlsplit


_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_BRANCH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_./-]*$")
_SHA = re.compile(r"^[0-9a-f]{40}$")


class RepositoryError(RuntimeError):
    """A classified intake failure; callers may put ``code`` in a receipt."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class SubmoduleAsset:
    path: str
    sha: str
    initialized: bool


@dataclass(frozen=True)
class LfsPointerAsset:
    path: str
    oid: str
    size: int


@dataclass(frozen=True)
class SourceAssets:
    submodules: tuple[SubmoduleAsset, ...] = ()
    lfs_pointers: tuple[LfsPointerAsset, ...] = ()
    submodule_error: str | None = None
    lfs_tool_available: bool = True

    @property
    def complete(self) -> bool:
        return (self.submodule_error is None
                and all(asset.initialized for asset in self.submodules)
                and not self.lfs_pointers)

    @property
    def block_code(self) -> str | None:
        if self.submodule_error is not None:
            return self.submodule_error
        if any(not asset.initialized for asset in self.submodules):
            return "submodule_unavailable"
        if self.lfs_pointers:
            return "lfs_objects_missing" if self.lfs_tool_available else "missing_git_lfs"
        return None

    def as_dict(self) -> dict:
        return {
            "complete": self.complete,
            "block_code": self.block_code,
            "missing_tools": ["git-lfs"] if self.lfs_pointers and not self.lfs_tool_available else [],
            "submodules": [
                {"path": item.path, "sha": item.sha, "initialized": item.initialized}
                for item in self.submodules
            ],
            "lfs_pointers": [
                {"path": item.path, "oid": item.oid, "size": item.size}
                for item in self.lfs_pointers
            ],
        }


@dataclass(frozen=True)
class RepositoryRevision:
    core_key: str
    url: str
    branch: str
    sha: str
    checkout: Path
    assets: SourceAssets = SourceAssets()


def canonical_repository_url(url: str, *, allow_local: bool = False) -> tuple[str, str]:
    """Accept a plain GitHub repository URL; local file URLs are test-only."""
    if not isinstance(url, str) or not url or url != url.strip():
        raise RepositoryError("invalid_url", "repository URL is missing or has surrounding space")
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError as exc:
        raise RepositoryError("invalid_url", "malformed repository URL") from exc
    if (parsed.scheme == "https" and parsed.hostname == "github.com"
            and not parsed.username and not parsed.password and not port
            and not parsed.query and not parsed.fragment):
        parts = parsed.path.strip("/").split("/")
        if len(parts) != 2:
            raise RepositoryError("invalid_url", "expected a GitHub repository root URL")
        owner, repo = parts
        if repo.endswith(".git"):
            repo = repo[:-4]
        if not _NAME.fullmatch(owner) or not _NAME.fullmatch(repo) or repo in {".", ".."}:
            raise RepositoryError("invalid_url", "invalid GitHub owner or repository name")
        return f"https://github.com/{owner.lower()}/{repo.lower()}.git", f"{owner.lower()}/{repo.lower()}"
    if allow_local and ((parsed.scheme == "file" and parsed.netloc in {"", "localhost"})
                        or (not parsed.scheme and Path(url).is_absolute())):
        try:
            path = Path(unquote(parsed.path)).resolve(strict=True)
        except OSError as exc:
            raise RepositoryError("invalid_url", "local repository path is unavailable") from exc
        if not path.is_dir():
            raise RepositoryError("invalid_url", "local repository is not a directory")
        digest = hashlib.sha256(str(path).encode()).hexdigest()[:12]
        name = re.sub(r"[^A-Za-z0-9_.-]", "_", path.name) or "repository"
        return path.as_uri(), f"local-{name}-{digest}"
    raise RepositoryError("invalid_url", "expected an HTTPS github.com repository URL")


def _git(argv: list[str], *, cwd: Path | None = None, timeout: int = 180,
         preserve: bool = False, protocols: str | None = None) -> str:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    env["GIT_ASKPASS"] = "/bin/false"
    if protocols is not None:
        env["GIT_ALLOW_PROTOCOL"] = protocols
    try:
        process = subprocess.Popen(["git", *argv], cwd=cwd, env=env,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, start_new_session=True)
    except OSError as exc:
        raise RepositoryError("remote_unavailable", "Git operation could not complete") from exc
    try:
        stdout, _stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.communicate()
        raise RepositoryError("git_timeout", "Git operation timed out") from exc
    if process.returncode:
        raise RepositoryError("remote_unavailable", f"Git operation failed (exit {process.returncode})")
    return stdout if preserve else stdout.strip()


def _head(url: str, branch: str | None) -> tuple[str, str]:
    if branch is None:
        text = _git(["ls-remote", "--symref", url, "HEAD"])
        match = re.search(r"^ref: refs/heads/([^\t\n]+)\tHEAD$", text, re.MULTILINE)
        if not match:
            raise RepositoryError("branch_missing", "remote HEAD does not name a branch")
        branch = match.group(1)
    if (not _BRANCH.fullmatch(branch) or ".." in branch or "//" in branch
            or branch.endswith("/") or branch.endswith(".lock")):
        raise RepositoryError("invalid_branch", "invalid tracked branch")
    text = _git(["ls-remote", url, f"refs/heads/{branch}"])
    rows = [row.split("\t", 1) for row in text.splitlines() if "\t" in row]
    selected = [sha for sha, ref in rows if ref == f"refs/heads/{branch}"]
    if len(selected) != 1 or not _SHA.fullmatch(selected[0]):
        raise RepositoryError("branch_missing", "tracked branch is absent or ambiguous")
    return branch, selected[0]


def _verify_checkout(path: Path, sha: str) -> None:
    if not path.is_dir() or path.is_symlink():
        raise RepositoryError("checkout_conflict", "revision checkout path is not a directory")
    actual = _git(["rev-parse", "HEAD"], cwd=path)
    if actual != sha:
        raise RepositoryError("checkout_conflict", "existing checkout has a different revision")
    if _git(["status", "--porcelain", "--untracked-files=all"], cwd=path):
        raise RepositoryError("checkout_conflict", "existing checkout contains local changes")


def inspect_source_assets(checkout: Path, *, _depth: int = 0) -> SourceAssets:
    """Report tracked nested sources still absent from this exact checkout."""
    checkout = Path(checkout)
    if _depth >= 8:
        return SourceAssets(submodule_error="submodule_depth_limit")
    submodules = []
    nested_repositories = []
    for entry in _git(["ls-files", "--stage", "-z"], cwd=checkout, preserve=True).split("\0"):
        if not entry:
            continue
        try:
            header, name = entry.split("\t", 1)
            mode, sha, _stage = header.split(" ", 2)
        except ValueError as exc:
            raise RepositoryError("source_asset_error", "malformed tracked source entry") from exc
        if mode != "160000":
            continue
        path = checkout / name
        initialized = False
        if path.is_dir() and (path / ".git").exists():
            try:
                initialized = _git(["rev-parse", "HEAD"], cwd=path) == sha
            except RepositoryError:
                pass
        submodules.append(SubmoduleAsset(name, sha, initialized))
        if initialized:
            nested_repositories.append((name, path))

    pointers = []
    submodule_paths = {item.path for item in submodules}
    for name in _git(["ls-files", "-z"], cwd=checkout, preserve=True).split("\0"):
        if not name or name in submodule_paths:
            continue
        path = checkout / name
        try:
            info = path.lstat()
        except OSError as exc:
            raise RepositoryError("source_asset_error", "tracked source is missing") from exc
        if not stat.S_ISREG(info.st_mode) or info.st_size > 1024:
            continue
        try:
            lines = path.read_text(encoding="ascii").splitlines()
        except (OSError, UnicodeError):
            continue
        if not lines or lines[0] != "version https://git-lfs.github.com/spec/v1":
            continue
        oids = [line[11:] for line in lines[1:] if line.startswith("oid sha256:")]
        sizes = [line[5:] for line in lines[1:] if line.startswith("size ")]
        if (len(oids) == 1 and re.fullmatch(r"[0-9a-f]{64}", oids[0])
                and len(sizes) == 1 and sizes[0].isdigit()):
            pointers.append(LfsPointerAsset(name, oids[0], int(sizes[0])))
    error = None
    for name, path in nested_repositories:
        nested = inspect_source_assets(path, _depth=_depth + 1)
        submodules.extend(SubmoduleAsset(f"{name}/{item.path}", item.sha, item.initialized)
                          for item in nested.submodules)
        pointers.extend(LfsPointerAsset(f"{name}/{item.path}", item.oid, item.size)
                        for item in nested.lfs_pointers)
        error = error or nested.submodule_error
        if len(submodules) > 64:
            error = "submodule_limit"
            break
    return SourceAssets(tuple(submodules), tuple(pointers), error,
                        lfs_tool_available=shutil.which("git-lfs") is not None)


def _materialize_submodules(checkout: Path, assets: SourceAssets, *, allow_local: bool) -> SourceAssets:
    if assets.submodule_error is not None:
        return assets
    if not any(not item.initialized for item in assets.submodules):
        return assets
    if len(assets.submodules) > 64:
        return SourceAssets(assets.submodules, assets.lfs_pointers,
                            "submodule_limit", assets.lfs_tool_available)
    try:
        _git(["submodule", "update", "--init", "--recursive", "--jobs=1"],
             cwd=checkout, timeout=240,
             protocols="https:file" if allow_local else "https")
    except RepositoryError as exc:
        checked = inspect_source_assets(checkout)
        code = "submodule_timeout" if exc.code == "git_timeout" else "submodule_unavailable"
        return SourceAssets(checked.submodules, checked.lfs_pointers,
                            code, checked.lfs_tool_available)
    checked = inspect_source_assets(checkout)
    if any(not item.initialized for item in checked.submodules):
        return SourceAssets(checked.submodules, checked.lfs_pointers,
                            "submodule_unavailable", checked.lfs_tool_available)
    return checked


def fetch_repository(url: str, work_root: Path, *, branch: str | None = None,
                     allow_local: bool = False,
                     selected_sha: str | None = None) -> RepositoryRevision:
    """Fetch a branch and materialize its tip or an already queued commit.

    The cache is mutable under a lock; each SHA checkout is separate. A ref
    moving between resolution and fetch never changes the selected SHA.
    A queued SHA can remain selectable after the branch advances.
    """
    canonical, core_key = canonical_repository_url(url, allow_local=allow_local)
    selected_branch, observed_sha = _head(canonical, branch)
    if selected_sha is not None and not _SHA.fullmatch(selected_sha):
        raise RepositoryError("invalid_revision", "selected source SHA is not a full Git SHA")
    sha = selected_sha if selected_sha is not None else observed_sha
    root = Path(work_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    cache_name = hashlib.sha256(canonical.encode()).hexdigest()
    cache = root / "cache" / f"{cache_name}.git"
    checkout = root / "sources" / cache_name / sha
    cache.parent.mkdir(parents=True, exist_ok=True)
    lock_path = cache.parent / f"{cache_name}.lock"
    with lock_path.open("a+b") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        if not cache.exists():
            _git(["init", "--bare", str(cache)])
            _git(["remote", "add", "origin", canonical], cwd=cache)
        elif _git(["remote", "get-url", "origin"], cwd=cache) != canonical:
            raise RepositoryError("cache_conflict", "repository cache has another remote")
        _git(["fetch", "--no-tags", "origin", f"+refs/heads/{selected_branch}:refs/heads/{selected_branch}"], cwd=cache)
        try:
            actual = _git(["rev-parse", "--verify", f"{sha}^{{commit}}"], cwd=cache)
        except RepositoryError as exc:
            raise RepositoryError("revision_unavailable", "observed commit disappeared before fetch") from exc
        if actual != sha:
            raise RepositoryError("revision_unavailable", "observed revision is not a commit")
        if checkout.exists():
            # A generator may have left its reviewed output in the prior
            # isolated checkout. Keep that checkout and its receipt intact,
            # then use a new clean checkout for this attempt. Tracked edits
            # remain an error rather than being silently discarded.
            if not checkout.is_dir() or checkout.is_symlink() or _git(["rev-parse", "HEAD"], cwd=checkout) != sha:
                raise RepositoryError("checkout_conflict", "existing checkout has a different revision")
            if _git(["status", "--porcelain", "--untracked-files=no"], cwd=checkout):
                raise RepositoryError("checkout_conflict", "existing checkout contains tracked changes")
            if _git(["status", "--porcelain", "--untracked-files=all"], cwd=checkout):
                checkout = Path(tempfile.mkdtemp(prefix=f"{sha}-retry-", dir=checkout.parent))
                try:
                    _git(["clone", "--no-checkout", "--no-hardlinks", str(cache), str(checkout)])
                    _git(["checkout", "--detach", sha], cwd=checkout)
                except Exception:
                    shutil.rmtree(checkout)
                    raise
            _verify_checkout(checkout, sha)
        else:
            checkout.parent.mkdir(parents=True, exist_ok=True)
            temp_root = Path(tempfile.mkdtemp(prefix="checkout-", dir=checkout.parent))
            temporary = temp_root / "source"
            try:
                # A local clone avoids mutating the bare cache during checkout.
                _git(["clone", "--no-checkout", "--no-hardlinks", str(cache), str(temporary)])
                _git(["checkout", "--detach", sha], cwd=temporary)
                temporary.rename(checkout)
            finally:
                shutil.rmtree(temp_root)
            _verify_checkout(checkout, sha)
        assets = _materialize_submodules(checkout, inspect_source_assets(checkout),
                                         allow_local=allow_local)
    return RepositoryRevision(core_key, canonical, selected_branch, sha, checkout, assets)
