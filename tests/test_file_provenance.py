from pathlib import Path

import pytest

from agent_experiment_kit.core import ContractError, run_git
from agent_experiment_kit.provenance import verify_frozen_file


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    run_git(tmp_path, "init")
    run_git(tmp_path, "config", "user.name", "Synthetic provenance test")
    run_git(tmp_path, "config", "user.email", "test@example.invalid")
    run_git(tmp_path, "config", "core.autocrlf", "false")
    return tmp_path


def commit(repo: Path, name: str, data: bytes = b"declaration\n") -> str:
    (repo / name).write_bytes(data)
    run_git(repo, "add", "--", name)
    run_git(repo, "commit", "-m", name)
    return run_git(repo, "rev-parse", "HEAD")


def test_frozen_witness_is_derived_after_commit_and_orders_evidence(repo: Path) -> None:
    declared = commit(repo, "declaration.json")
    evidence = commit(repo, "result.json", b"result\n")
    proof = verify_frozen_file(repo, repo / "declaration.json")
    assert proof.first_commit == declared
    assert len(proof.sha256) == 64
    assert (
        verify_frozen_file(
            repo, repo / "result.json", after_commit=declared
        ).first_commit
        == evidence
    )


@pytest.mark.parametrize("commit_edit", [False, True])
def test_rewritten_declaration_is_refused_even_after_recommit(
    repo: Path, commit_edit: bool
) -> None:
    commit(repo, "declaration.json")
    (repo / "declaration.json").write_bytes(b"revised\n")
    if commit_edit:
        run_git(repo, "add", ".")
        run_git(repo, "commit", "-m", "rewrite")
    with pytest.raises(ContractError, match="changed after first commit"):
        verify_frozen_file(repo, repo / "declaration.json")


def test_same_commit_evidence_is_not_prospective(repo: Path) -> None:
    declared = commit(repo, "result.json")
    with pytest.raises(ContractError, match="committed with its declaration"):
        verify_frozen_file(repo, repo / "result.json", after_commit=declared)


def test_reverse_commit_order_is_refused(repo: Path) -> None:
    commit(repo, "result.json")
    declaration = commit(repo, "declaration.json")
    with pytest.raises(ContractError):
        verify_frozen_file(repo, repo / "result.json", after_commit=declaration)


def test_uncommitted_file_and_outside_path_are_refused(repo: Path) -> None:
    commit(repo, "anchor")
    (repo / "uncommitted.json").write_bytes(b"new")
    with pytest.raises(ContractError, match="no committed add"):
        verify_frozen_file(repo, repo / "uncommitted.json")
    with pytest.raises(ContractError, match="inside"):
        verify_frozen_file(repo, repo / ".." / "outside")


def test_changed_line_endings_are_changed_bytes(repo: Path) -> None:
    commit(repo, "declaration.json", b"{\n}\n")
    (repo / "declaration.json").write_bytes(b"{\r\n}\r\n")
    with pytest.raises(ContractError, match="changed after first commit"):
        verify_frozen_file(repo, repo / "declaration.json")


def test_unrelated_work_is_not_modified_or_rejected(repo: Path) -> None:
    commit(repo, "declaration.json")
    (repo / "notes").write_bytes(b"user work")
    verify_frozen_file(repo, repo / "declaration.json")
    assert (repo / "notes").read_bytes() == b"user work"


def test_shallow_boundary_cannot_hide_a_prior_rewrite(
    repo: Path, tmp_path_factory
) -> None:
    commit(repo, "declaration.json", b"original")
    commit(repo, "declaration.json", b"rewritten")
    parent = tmp_path_factory.mktemp("shallow")
    clone = parent / "clone"
    run_git(parent, "clone", "--depth=1", repo.as_uri(), str(clone))
    with pytest.raises(ContractError, match="non-shallow"):
        verify_frozen_file(clone, clone / "declaration.json")


def test_replace_refs_cannot_hide_original_committed_bytes(repo: Path) -> None:
    first = commit(repo, "declaration.json", b"original")
    later = commit(repo, "declaration.json", b"rewritten")
    run_git(repo, "replace", first, later)
    with pytest.raises(ContractError, match="changed after first commit"):
        verify_frozen_file(repo, repo / "declaration.json")


def test_grafted_history_is_refused(repo: Path) -> None:
    first = commit(repo, "declaration.json")
    graft = repo / ".git/info/grafts"
    graft.write_bytes((first + "\n").encode())
    with pytest.raises(ContractError, match="grafted"):
        verify_frozen_file(repo, repo / "declaration.json")


def test_linked_provenance_file_is_refused_where_supported(repo: Path) -> None:
    commit(repo, "declaration.json")
    link = repo / "alias.json"
    try:
        link.symlink_to(repo / "declaration.json")
    except OSError:
        pytest.skip("symlink creation requires unavailable host privileges")
    with pytest.raises(ContractError, match="links or junctions"):
        verify_frozen_file(repo, link)


def test_replacement_cannot_forge_published_ancestry(repo: Path) -> None:
    declaration = commit(repo, "declaration.json")
    tree = run_git(repo, "rev-parse", "HEAD^{tree}")
    unrelated = run_git(repo, "commit-tree", tree, "-m", "unrelated root")
    run_git(repo, "replace", unrelated, declaration)
    with pytest.raises(ContractError):
        run_git(repo, "merge-base", "--is-ancestor", declaration, unrelated)


def test_relative_path_is_literal_and_rooted_at_repository(repo: Path) -> None:
    commit(repo, "data1")
    expected = commit(repo, "data[1]", b"\x00\xff")
    proof = verify_frozen_file(repo, Path("data[1]"))
    assert proof.first_commit == expected
    assert proof.blob == run_git(repo, "rev-parse", "HEAD:data[1]")
    with pytest.raises(ContractError, match="immutable"):
        verify_frozen_file(repo, Path("data[1]"), after_commit="HEAD")


def test_restoring_worktree_cannot_hide_rewritten_head(repo: Path) -> None:
    commit(repo, "declaration", b"original")
    commit(repo, "declaration", b"changed")
    (repo / "declaration").write_bytes(b"original")
    with pytest.raises(ContractError, match="changed after first commit"):
        verify_frozen_file(repo, Path("declaration"))
