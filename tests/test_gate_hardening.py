"""Regression tests for defects found in the pre-release review.

Each test reproduces one way the gate could be made to accept what it should
refuse, refuse what it should accept, or do something it should never do.
"""

from __future__ import annotations

import subprocess
import sys
from datetime import timezone
from pathlib import Path

import pytest
from test_evidence_gate import (
    base_manifest,
    complete_runs,
    git,
    messages,
    promote,
    write_case,
)

from agent_experiment_kit.cli import main
from agent_experiment_kit.core import (
    ContractError,
    added_in_commit,
    is_commit_sha,
    load_json,
    manifest_digest,
    parse_time,
    write_json,
)
from agent_experiment_kit.validation import (
    accepted_runtime_frontier,
    schema_path,
    validate_changed_runtime,
)

RUNTIME = "src/runtime_candidate.py"
POLICY = {"schema_version": "1.0", "protected_runtime_paths": ["src/**"]}


def repository(root: Path, *, policy: dict | None = None) -> str:
    """A git repository with one runtime file. Returns the baseline commit."""
    git(root, "init", "-b", "main")
    git(root, "config", "user.email", "tests@example.invalid")
    git(root, "config", "user.name", "Evidence Gate Tests")
    git(root, "config", "core.autocrlf", "false")
    (root / "src").mkdir()
    (root / RUNTIME).write_text("candidate = False\n", encoding="utf-8")
    if policy is not None:
        write_json(root / "experiments" / "policy.json", policy)
    git(root, "add", ".")
    git(root, "commit", "-m", "Baseline")
    return git(root, "rev-parse", "HEAD")


def commit(root: Path, message: str) -> str:
    git(root, "add", "-A")
    git(root, "commit", "-m", message)
    return git(root, "rev-parse", "HEAD")


def experiment(root: Path, baseline: str, experiment_id: str) -> tuple[Path, dict]:
    """Seal and commit a manifest for `experiment_id` on top of `baseline`."""
    manifest = base_manifest()
    manifest["id"] = experiment_id
    manifest["repository"]["baseline_sha"] = baseline
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    path = write_case(root, manifest, [])
    commit(root, f"Predeclare {experiment_id}")
    return path, manifest


def accept(
    root: Path,
    manifest: dict,
    baseline: str,
    candidate: str,
    cases: list[dict] | None = None,
) -> Path:
    """Commit complete, passing evidence and an accepted verdict."""
    cases = complete_runs(manifest) if cases is None else cases
    for case in cases:
        arm = case["result"]["arm"]
        case["result"]["source_sha"] = baseline if arm == "baseline" else candidate
    promote(manifest)
    path = write_case(root, manifest, cases)
    commit(root, f"Evidence for {manifest['id']}")
    return path


# --- security ---------------------------------------------------------------


def test_run_file_content_never_reaches_git_as_an_option(tmp_path: Path) -> None:
    baseline = repository(tmp_path, policy=POLICY)
    path, manifest = experiment(tmp_path, baseline, "exp-injection")
    (tmp_path / RUNTIME).write_text("candidate = True\n", encoding="utf-8")
    candidate = commit(tmp_path, "Candidate")
    cases = complete_runs(manifest)
    for case in cases:
        arm = case["result"]["arm"]
        case["result"]["source_sha"] = baseline if arm == "baseline" else candidate
    promote(manifest)
    write_case(tmp_path, manifest, cases)
    # An attacker edits the committed run files in a pull request.
    for run_path in (path.parent / "runs").glob("*candidate*.json"):
        run = load_json(run_path)
        run["source_sha"] = "--output=victim.txt"
        write_json(run_path, run)
    commit(tmp_path, "Hostile evidence")

    loaded = [(path, load_json(path))]
    assert accepted_runtime_frontier(tmp_path, loaded) == {}
    errors = validate_changed_runtime(tmp_path, loaded, baseline, POLICY)
    assert errors == [
        f"protected runtime change lacks an accepted experiment: {RUNTIME}"
    ]
    assert not (tmp_path / "victim.txt").exists()


def test_only_full_commit_shas_count_as_revisions() -> None:
    assert is_commit_sha("a" * 40)
    for value in ("--output=x", "HEAD", "a" * 39, "A" * 40, "a" * 40 + "\n", None, 7):
        assert not is_commit_sha(value)


def test_a_base_ref_cannot_be_an_option(tmp_path: Path) -> None:
    repository(tmp_path, policy=POLICY)
    with pytest.raises(ContractError):
        validate_changed_runtime(tmp_path, [], "--output=victim.txt", POLICY)
    assert not (tmp_path / "victim.txt").exists()


# --- a pull request cannot slip a protected change past the gate --------------


def changed_base_exit(root: Path, base: str, capsys: pytest.CaptureFixture[str]) -> str:
    code = main(["--repository-root", str(root), "validate", "--changed-base", base])
    output = capsys.readouterr().out
    assert code == 1, output
    return output


def test_a_new_file_with_a_non_ascii_name_is_still_protected(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    baseline = repository(tmp_path, policy=POLICY)
    (tmp_path / "src" / "hélper.py").write_text("x = 1\n", encoding="utf-8")
    commit(tmp_path, "Add a helper")
    assert "src/hélper.py" in changed_base_exit(tmp_path, baseline, capsys)


def test_moving_a_protected_file_away_is_still_a_change_to_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    baseline = repository(tmp_path, policy=POLICY)
    (tmp_path / "lib").mkdir()
    git(tmp_path, "mv", RUNTIME, "lib/runtime_candidate.py")
    commit(tmp_path, "Move the runtime")
    assert RUNTIME in changed_base_exit(tmp_path, baseline, capsys)


def test_a_pull_request_cannot_remove_its_own_protection(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    baseline = repository(tmp_path, policy=POLICY)
    write_json(
        tmp_path / "experiments" / "policy.json",
        {"schema_version": "1.0", "protected_runtime_paths": []},
    )
    (tmp_path / RUNTIME).write_text("candidate = True\n", encoding="utf-8")
    commit(tmp_path, "Edit the runtime and empty the policy")
    assert RUNTIME in changed_base_exit(tmp_path, baseline, capsys)


def test_a_declared_directory_authorizes_the_files_beneath_it(tmp_path: Path) -> None:
    baseline = repository(tmp_path, policy=POLICY)
    manifest = base_manifest()
    manifest["id"] = "exp-directory"
    manifest["repository"]["baseline_sha"] = baseline
    manifest["candidate"]["runtime_paths"] = ["src"]
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    path = write_case(tmp_path, manifest, [])
    commit(tmp_path, "Predeclare")
    (tmp_path / RUNTIME).write_text("candidate = True\n", encoding="utf-8")
    candidate = commit(tmp_path, "Candidate")
    path = accept(tmp_path, manifest, baseline, candidate)
    loaded = [(path, load_json(path))]
    assert validate_changed_runtime(tmp_path, loaded, baseline, POLICY) == []


# --- evidence history ----------------------------------------------------------


def test_a_file_deleted_and_re_added_through_a_merge_keeps_its_first_commit(
    tmp_path: Path,
) -> None:
    repository(tmp_path)
    # The side branch forks before the failed run exists, so the failed run is
    # not in its history. Plain `git log -- path` follows only the side branch
    # through the merge and would report the re-add as the first commit.
    git(tmp_path, "branch", "side")
    evidence = tmp_path / "experiments" / "exp-history" / "runs" / "validation.json"
    evidence.parent.mkdir(parents=True)
    evidence.write_text('{"result": "failed"}' + chr(10), encoding="utf-8")
    first = commit(tmp_path, "Record a failed run")
    evidence.unlink()
    commit(tmp_path, "Delete it")
    git(tmp_path, "checkout", "side")
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text('{"result": "passed"}' + chr(10), encoding="utf-8")
    commit(tmp_path, "Record a passing run under the same name")
    git(tmp_path, "checkout", "main")
    git(tmp_path, "merge", "--no-ff", "side", "-m", "Merge")
    assert evidence.read_text(encoding="utf-8").startswith('{"result": "passed"}')
    assert added_in_commit(tmp_path, evidence) == first


def test_two_experiments_on_one_commit_both_stay_responsible(tmp_path: Path) -> None:
    baseline = repository(tmp_path)
    first_path, first = experiment(tmp_path, baseline, "exp-first")
    second_path, second = experiment(tmp_path, baseline, "exp-second")
    (tmp_path / RUNTIME).write_text("candidate = True\n", encoding="utf-8")
    candidate = commit(tmp_path, "Candidate")
    first_path = accept(tmp_path, first, baseline, candidate)
    second_path = accept(tmp_path, second, baseline, candidate)
    loaded = [
        (first_path, load_json(first_path)),
        (second_path, load_json(second_path)),
    ]
    frontier = accepted_runtime_frontier(tmp_path, loaded)
    assert frontier == {
        first_path.resolve(): {RUNTIME},
        second_path.resolve(): {RUNTIME},
    }

    # Editing the runtime after it was measured must now fail repository-wide.
    (tmp_path / RUNTIME).write_text("candidate = 'edited later'\n", encoding="utf-8")
    commit(tmp_path, "Edit after measurement")
    assert (
        main(["--repository-root", str(tmp_path), "validate", "--git-provenance"]) == 1
    )


def test_a_rejected_experiment_does_not_freeze_its_paths_forever(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    baseline = repository(tmp_path)
    rejected_path, rejected = experiment(tmp_path, baseline, "exp-rejected")
    (tmp_path / RUNTIME).write_text("candidate = 'first idea'\n", encoding="utf-8")
    commit(tmp_path, "First candidate")
    (tmp_path / RUNTIME).write_text("candidate = False\n", encoding="utf-8")
    rejected["status"] = "rejected"
    rejected["verdict"] = {
        "decision": "rejected",
        "claim_lane": rejected["lane"],
        "reason": "The lower bound did not clear the minimum delta.",
        "decided_at": "2026-09-03T13:00:00Z",
    }
    write_json(rejected_path, rejected)
    restored = commit(tmp_path, "Reject and restore")

    _, accepted = experiment(tmp_path, restored, "exp-accepted")
    (tmp_path / RUNTIME).write_text("candidate = 'second idea'\n", encoding="utf-8")
    candidate = commit(tmp_path, "Second candidate")
    accept(tmp_path, accepted, restored, candidate)

    code = main(["--repository-root", str(tmp_path), "validate", "--git-provenance"])
    assert code == 0, capsys.readouterr().out
    # Checked alone, the rejected experiment still reports that its path moved on.
    assert "not restored to baseline" in messages(
        rejected_path, tmp_path, git_provenance=True
    )


def test_an_unlisted_run_file_is_a_hidden_attempt(tmp_path: Path) -> None:
    manifest = base_manifest()
    promote(manifest)
    path = write_case(tmp_path, manifest, complete_runs(manifest))
    hidden = path.parent / "runs" / "validation-candidate-first-try.json"
    write_json(hidden, load_json(path.parent / "runs" / "validation-candidate-7.json"))
    assert "unlisted run file: runs/validation-candidate-first-try.json" in messages(
        path, tmp_path
    )


# --- evidence that should fail ---------------------------------------------------


def corrupted(tmp_path: Path, corrupt) -> str:
    manifest = base_manifest()
    promote(manifest)
    cases = complete_runs(manifest)
    corrupt(manifest, cases)
    return messages(write_case(tmp_path, manifest, cases), tmp_path)


def test_a_baseline_run_cannot_stand_in_for_the_product_guardrail(
    tmp_path: Path,
) -> None:
    def corrupt(manifest: dict, cases: list[dict]) -> None:
        cases[-1]["result"]["arm"] = "baseline"

    assert "product guardrail evidence is missing or failed" in corrupted(
        tmp_path, corrupt
    )


def test_one_input_cannot_be_counted_under_many_item_ids(tmp_path: Path) -> None:
    def corrupt(manifest: dict, cases: list[dict]) -> None:
        for case in cases:
            rows = case["observations"]["observations"]
            for row in rows:
                row["input_fingerprint"] = rows[0]["input_fingerprint"]

    assert "duplicate input fingerprint" in corrupted(tmp_path, corrupt)


@pytest.mark.parametrize("delta", [0, -0.5])
def test_an_uplift_claim_needs_a_positive_minimum_delta(
    tmp_path: Path, delta: float
) -> None:
    def corrupt(manifest: dict, cases: list[dict]) -> None:
        manifest["evaluation"]["primary_metric"]["minimum_delta"] = delta
        manifest["preregistration"]["digest"] = manifest_digest(manifest)

    assert "benchmark-uplift requires a positive minimum delta" in corrupted(
        tmp_path, corrupt
    )


@pytest.mark.parametrize(
    ("decided_at", "expected"),
    [
        ("last tuesday", "verdict: invalid timestamp"),
        ("2026-09-03T12:15:00Z", "verdict predates the evidence it judges"),
        ("2026-09-03T11:00:00Z", "verdict predates the manifest seal"),
    ],
)
def test_a_verdict_must_be_dated_after_its_evidence(
    tmp_path: Path, decided_at: str, expected: str
) -> None:
    def corrupt(manifest: dict, cases: list[dict]) -> None:
        manifest["verdict"]["decided_at"] = decided_at

    assert expected in corrupted(tmp_path, corrupt)


# --- malformed input is reported, never a crash ----------------------------------


def test_an_unreadable_seal_time_is_an_error_not_a_crash(tmp_path: Path) -> None:
    def corrupt(manifest: dict, cases: list[dict]) -> None:
        manifest["preregistration"]["sealed_at"] = "yesterday"
        manifest["preregistration"]["digest"] = manifest_digest(manifest)

    assert "preregistration seal: invalid timestamp" in corrupted(tmp_path, corrupt)


def test_an_unreadable_run_time_is_an_error_not_a_crash(tmp_path: Path) -> None:
    def corrupt(manifest: dict, cases: list[dict]) -> None:
        cases[0]["result"]["started_at"] = "soon"

    assert "invalid timestamp" in corrupted(tmp_path, corrupt)


def test_an_absurdly_large_value_is_an_error_not_a_crash(tmp_path: Path) -> None:
    def corrupt(manifest: dict, cases: list[dict]) -> None:
        cases[0]["observations"]["observations"][0]["value"] = 10**400

    assert "non-finite observation value" in corrupted(tmp_path, corrupt)


def test_a_manifest_that_is_not_an_object_fails_cleanly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = tmp_path / "experiments" / "exp-broken" / "manifest.json"
    broken.parent.mkdir(parents=True)
    broken.write_text("[]", encoding="utf-8")
    assert main(["--repository-root", str(tmp_path), "validate"]) == 1
    assert "expected a JSON object" in capsys.readouterr().out


def test_a_missing_repository_is_an_error_not_a_pass(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "no-such-repository"
    assert main(["--repository-root", str(missing), "validate"]) == 2
    assert "not a directory" in capsys.readouterr().err


# --- valid evidence that used to fail ---------------------------------------------


@pytest.mark.parametrize("decision", ["blocked", "inconclusive", "rejected"])
def test_an_undersized_phase_does_not_block_a_non_acceptance_verdict(
    tmp_path: Path, decision: str
) -> None:
    manifest = base_manifest()
    manifest["evaluation"]["primary_metric"]["analysis"]["minimum_sample_size"] = 50
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    manifest["status"] = decision
    manifest["verdict"] = {
        "decision": decision,
        "claim_lane": manifest["lane"],
        "reason": "The run could not reach the planned sample.",
        "decided_at": "2026-09-03T13:00:00Z",
    }
    cases = [
        case
        for case in complete_runs(manifest)
        if "development" in case["result"]["id"]
    ]
    assert messages(write_case(tmp_path, manifest, cases), tmp_path) == ""


def test_a_plain_mean_of_large_values_is_accepted(tmp_path: Path) -> None:
    manifest = base_manifest()
    promote(manifest)
    cases = complete_runs(manifest)
    for case in cases:
        rows = case["observations"]["observations"]
        for index, row in enumerate(rows):
            row["value"] = 100000.1 + index * 0.3 + case["result"]["primary_value"]
        values = [row["value"] for row in rows]
        case["result"]["primary_value"] = sum(values) / len(values)
    report = messages(write_case(tmp_path, manifest, cases), tmp_path)
    assert "primary value was not derived" not in report


@pytest.mark.parametrize(
    "text",
    [
        "2026-09-03T12:00:00Z",
        "2026-09-03T12:00:00.5Z",
        "2026-09-03T12:00:00+0000",
        "2026-09-03T14:00:00.123456789+02:00",
        "2026-09-03T12:00Z",
    ],
)
def test_timestamps_parse_the_same_on_every_python(text: str) -> None:
    parsed = parse_time(text)
    assert parsed.tzinfo == timezone.utc
    assert (parsed.year, parsed.month, parsed.day, parsed.hour) == (2026, 9, 3, 12)


@pytest.mark.parametrize("text", ["2026-09-03T12:00:00", "yesterday", "", None, 12])
def test_timestamps_without_a_timezone_are_refused(text: object) -> None:
    with pytest.raises(ContractError):
        parse_time(text)


# --- packaging ---------------------------------------------------------------------


def test_schemas_ship_inside_the_package_and_match_the_published_copies() -> None:
    published = Path(__file__).resolve().parents[1] / "schemas"
    names = sorted(path.name for path in published.glob("*.json"))
    assert len(names) == 4
    for name in names:
        packaged = schema_path(name)
        assert packaged.parent.name == "schemas"
        assert packaged.parent.parent.name == "agent_experiment_kit"
        assert packaged.read_bytes() == (published / name).read_bytes()


def test_the_package_runs_as_a_module() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "agent_experiment_kit", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0
    assert completed.stdout.startswith("aek ")
