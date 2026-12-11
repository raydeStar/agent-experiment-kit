"""Reusable Git byte/order checks, independent of statistical manifest schemas."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .core import ContractError, added_in_commit, is_commit_sha, run_git, sha256_file


@dataclass(frozen=True)
class FrozenFileProvenance:
    path: str
    first_commit: str
    blob: str
    sha256: str


def verify_frozen_file(
    repository: Path,
    path: Path,
    *,
    after_commit: str | None = None,
) -> FrozenFileProvenance:
    """Require original committed bytes, optionally strictly after a prior commit.

    This proves local Git content and ancestry, not remote publication, a trusted
    wall clock, or truthful execution. Put this witness outside the frozen file;
    a declaration cannot include its own containing commit's hash.
    """
    root = repository.resolve()
    if Path(run_git(root, "rev-parse", "--show-toplevel")).resolve() != root:
        raise ContractError("repository must name the Git worktree root")
    if run_git(root, "rev-parse", "--is-shallow-repository") != "false":
        raise ContractError(
            "first-commit provenance requires complete, non-shallow Git history"
        )
    grafts = Path(run_git(root, "rev-parse", "--git-common-dir")) / "info" / "grafts"
    if not grafts.is_absolute():
        grafts = root / grafts
    if grafts.exists():
        raise ContractError("first-commit provenance refuses grafted Git history")
    absolute = root / path
    if ".." in path.parts or not absolute.is_relative_to(root):
        raise ContractError("provenance path must remain inside the repository")
    for component in (absolute, *absolute.parents):
        if component == root:
            break
        if component.is_symlink() or getattr(component, "is_junction", lambda: False)():
            raise ContractError("provenance paths must not contain links or junctions")
    if absolute.resolve() != absolute or not absolute.is_file():
        raise ContractError(
            "provenance requires a regular file without links or junctions"
        )
    relative = absolute.relative_to(root).as_posix()
    commit = added_in_commit(root, absolute)
    run_git(root, "merge-base", "--is-ancestor", commit, "HEAD")

    def committed_blob(revision: str) -> str:
        entry = run_git(
            root, "--literal-pathspecs", "ls-tree", revision, "--", relative
        )
        fields = entry.partition("\t")[0].split()
        if (
            len(fields) != 3
            or fields[0] not in {"100644", "100755"}
            or fields[1] != "blob"
        ):
            raise ContractError("provenance requires a committed regular file")
        return fields[2]

    blob = committed_blob(commit)
    if (
        committed_blob("HEAD") != blob
        or run_git(root, "hash-object", "--no-filters", "--", relative) != blob
    ):
        raise ContractError(
            f"post-hoc git provenance: {path.name} changed after first commit"
        )
    if after_commit is not None:
        if (
            not is_commit_sha(after_commit)
            or run_git(root, "cat-file", "-t", after_commit) != "commit"
        ):
            raise ContractError("prior commit must be an immutable full Git hash")
        if after_commit == commit:
            raise ContractError(
                f"post-hoc git provenance: {path.name} was committed with its declaration"
            )
        run_git(root, "merge-base", "--is-ancestor", after_commit, commit)
    return FrozenFileProvenance(relative, commit, blob, sha256_file(absolute))
