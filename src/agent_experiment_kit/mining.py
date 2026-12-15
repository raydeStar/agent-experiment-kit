"""Advisory evidence inventory. Only open explicitly eligible inputs and kit metadata."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
from typing import Any

from .core import ContractError, git_bytes, is_commit_sha, load_json, run_git
from .item_sets import declarations
from .ranking import family_key
from .validation import validate_schema

Json = dict[str, Any]


def _relative(name: str) -> str:
    path = PurePosixPath(name.replace("\\", "/"))
    if (
        path.is_absolute()
        or ".." in path.parts
        or not path.parts
        or ":" in name
        or "\0" in name
        or ".git" in (part.casefold() for part in path.parts)
    ):
        raise ContractError(f"expected a repository-relative source path: {name}")
    return str(path)


def _local(root: Path, name: str) -> Path:
    path = (root / _relative(name)).resolve()
    if root not in path.parents or not path.is_file():
        raise ContractError(f"missing or unsafe source: {name}")
    return path


def read_source(root: Path, name: str, commit: str | None) -> bytes:
    if commit is None:
        return _local(root, name).read_bytes()
    if not is_commit_sha(commit):
        raise ContractError("--at-commit requires a full lowercase commit SHA")
    return git_bytes(root, "cat-file", "blob", f"{commit}:{_relative(name)}")


def _ledger(raw: bytes) -> Json:
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    fields = set(reader.fieldnames or [])
    result_field = "outcome" if "outcome" in fields else "verdict"
    idea = next((c for c in ("idea", "mechanism", "hypothesis") if c in fields), None)
    if not idea or not {"id", result_field}.issubset(fields):
        raise ContractError(
            "ledger needs id, idea (or mechanism/hypothesis) and outcome (or verdict)"
        )
    attempts: list[Json] = []
    outcomes: Counter[str] = Counter()
    methods: Counter[str] = Counter()
    families: Counter[str] = Counter()
    for row in reader:
        if None in row or None in row.values() or not row["id"].strip():
            raise ContractError(f"malformed ledger row {reader.line_num}")
        outcome = row[result_field].strip().casefold() or "unknown"
        if "family" in fields:
            families[row["family"].strip() or "unassigned"] += 1
        outcomes[outcome] += 1
        methods[row.get("source", "").strip() or "unknown"] += 1
        attempts.append(
            {
                "id": row["id"],
                "mechanism": row[idea],
                "outcome": {"fail": "failed", "toss": "rejected"}.get(outcome, outcome),
                "reopen_if": row.get("reopen_if", ""),
                "evidence": row.get("evidence", ""),
                "revises": row.get("revises", ""),
            }
        )
    result: Json = {
        "outcomes": dict(outcomes),
        "methods": dict(methods),
        "attempts": attempts,
    }
    if families:
        result["families"] = dict(families.most_common())
    return result


def _checkpoint(raw: bytes, limit: int) -> Json:
    """Walk explicit decision effects in append order. Never infer them from scores."""
    if type(limit) is not int or limit < 1:
        raise ContractError("--review-after needs a positive integer")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    fields = reader.fieldnames or []
    required = {"id", "family", "effect", "evidence", "change"}
    if not required.issubset(fields) or len(fields) != len(set(fields)):
        raise ContractError(
            "decisions need unique id, family, effect, evidence and change columns"
        )
    ids: set[str] = set()
    seen: dict[str, set[str]] = defaultdict(set)
    pending: dict[str, Json] = {}
    outside: Counter[str] = Counter()
    unclassified = 0
    for row in reader:
        if None in row or None in row.values():
            raise ContractError(f"malformed decision row {reader.line_num}")
        identity = row["id"].strip()
        if not identity or identity in ids:
            raise ContractError(
                f"missing or duplicate decision ID on row {reader.line_num}"
            )
        ids.add(identity)
        effect = row["effect"].strip().casefold()
        if not effect:
            unclassified += 1
            continue
        family = row["family"].strip()
        key = family_key(family)
        change = row["change"].strip()
        ref = row["evidence"].strip()
        if effect not in ("changed", "unchanged", "blocked") or not ref:
            raise ContractError(
                f"{identity}: expected a decision effect and local evidence"
            )
        # These are local event references only. Reading them would silently expand scope.
        path, _, event = ref.partition("#")
        reference = _relative(path.strip()) + "#" + event.strip()
        if effect == "changed":
            if not change or reference in seen[key]:
                raise ContractError(
                    f"{identity}: describe the change and cite fresh local evidence"
                )
            pending.pop(key, None)
        else:
            if change:
                raise ContractError(
                    f"{identity}: only changed decisions may specify a change"
                )
            state = pending.setdefault(
                key, {"family": family, "attempts": 0, "blocked": 0, "first": identity}
            )
            state["attempts"] += 1
            state["blocked"] += int(effect == "blocked")
            state["last"] = identity
        seen[key].add(reference)
        if row.get("source", "").strip().casefold() == "outside":
            outside[effect] += 1
    return {
        "review_after": limit,
        "unclassified": unclassified,
        "outside": dict(outside),
        "paused": {k: s for k, s in pending.items() if s["attempts"] >= limit},
        "watching": {k: s for k, s in pending.items() if s["attempts"] < limit},
    }


def paired_values(documents: list[Json]) -> tuple[list[dict[str, float]], int]:
    """Use the same strict matching for discovery and descriptive contrasts."""
    items: dict[str, str] = {}
    columns: list[dict[str, float]] = []
    guards = 0
    for index, document in enumerate(documents):
        if not isinstance(document, dict) or validate_schema(
            document, "observations-v1.schema.json"
        ):
            raise ContractError("expected eligible AEK observations v1")
        if document["metric_name"] != documents[0]["metric_name"]:
            raise ContractError("different metrics cannot be pooled")
        column: dict[str, float] = {}
        identities: dict[str, str] = {}
        for row in document["observations"]:
            item = row["item_id"]
            if item in column or not math.isfinite(row["value"]):
                raise ContractError("duplicate item or non-finite observation")
            identities[item] = row["input_fingerprint"]
            column[item] = row["value"]
            guards += int(not row["guardrails_passed"])
        if len(set(identities.values())) != len(identities) or (
            index and identities != items
        ):
            raise ContractError(
                "need identical item IDs and unique matching input fingerprints"
            )
        items = identities
        columns.append(column)
    return columns, guards


def _observations(documents: list[Json]) -> Json:
    if not documents:
        return {}
    columns, guards = paired_values(documents)
    items = columns[0]
    changed, higher, lower, never, recovered, lost = [], [], [], [], [], []
    binary = all(value in (0, 1) for values in columns for value in values.values())
    for item in sorted(items):
        values = [column[item] for column in columns]
        if max(values) != min(values):
            changed.append(item)
        if max(values) > values[0]:
            higher.append(item)
        if min(values) < values[0]:
            lower.append(item)
        if binary:
            if max(values) == 0:
                never.append(item)
            elif not values[0]:
                recovered.append(item)
            elif min(values) == 0:
                lost.append(item)
    result: Json = {
        "metric": documents[0]["metric_name"],
        "items": len(items),
        "runs": len(columns),
        "guardrail_failures": guards,
        "changed": changed,
        "higher_than_first": higher,
        "lower_than_first": lower,
    }
    if binary:
        # Report patterns, never assume that one means success or that a flip is a gain.
        result["binary"] = {
            "always_zero": never,
            "zero_to_one": recovered,
            "one_to_zero": lost,
        }
    return result


def inventory(
    root: Path,
    ledger: str | None,
    observations: list[str],
    sources: list[str],
    commit: str | None,
    success: int | None = None,
    decisions: str | None = None,
    review_after: int | None = None,
) -> Json:
    if review_after is not None and decisions is None:
        raise ContractError("--review-after requires --decisions")
    revision = commit
    if commit is not None:
        if (
            not is_commit_sha(commit)
            or run_git(root, "cat-file", "-t", commit) != "commit"
        ):
            raise ContractError("--at-commit requires a full lowercase commit SHA")
    elif (root / ".git").exists():
        try:
            revision = run_git(root, "rev-parse", "--verify", "HEAD")
        except ContractError:
            revision = None  # An unborn branch still has a working tree.

    if ledger is None:
        for name in ("experiments/ledger.csv", "ledger.csv"):
            if commit:
                present = bool(
                    run_git(root, "ls-tree", "--name-only", commit, "--", name)
                )
            else:
                present = (root / name).is_file()
            if present:
                ledger = name
                break

    hashes: dict[str, str] = {}

    def take(name: str) -> bytes:
        raw = read_source(root, name, commit)
        hashes[name] = hashlib.sha256(raw).hexdigest()
        return raw

    ledger_bytes = take(ledger) if ledger else None
    history = _ledger(ledger_bytes) if ledger_bytes is not None else {}
    checkpoint = None
    if decisions is not None:
        raw = (
            ledger_bytes
            if ledger_bytes is not None and ledger == decisions
            else take(decisions)
        )
        checkpoint = _checkpoint(raw, 5 if review_after is None else review_after)
    if len(set(map(_relative, observations))) != len(observations):
        raise ContractError("repeated observation file")
    documents = [json.loads(take(name)) for name in observations]
    patterns = _observations(documents)
    for source in sources:
        take(source)
    leads = []
    if success is not None:
        binary = patterns.get("binary")
        if binary is None:
            raise ContractError("--binary-success requires binary observations")
        total = patterns["items"]
        first = documents[0]["observations"]
        misses = sorted(row["item_id"] for row in first if row["value"] != success)
        recovered = binary["zero_to_one" if success else "one_to_zero"]
        regressions = binary["one_to_zero" if success else "zero_to_one"]
        persistent = sorted(set(misses) - set(recovered))
        patterns["opportunity"] = {
            "success": success,
            "first_failures": misses,
            "persistent_failures": persistent,
            "recovered": recovered,
            "regressions": regressions,
            "headroom": len(misses) / total,
            "observed_union_lift": len(recovered) / total,
        }
        leads.append(
            f"Equal weights: {len(misses)}/{total} failures in the first run, "
            f"{len(recovered)} solved elsewhere, {len(regressions)} regressions."
        )
        if recovered:
            leads.append(
                f"Replay the first divergence on {recovered[0]} before adding capacity."
            )
        if persistent:
            leads.append(f"Test whether perfect delivery could help {persistent[0]}.")
    if patterns.get("changed"):
        leads.append(
            "Contrast the earliest divergent events on changed items with stable controls."
        )
    if success is None and patterns.get("binary", {}).get("always_zero"):
        leads.append(
            "Check the common bottleneck on persistent zeros and bound reachable headroom."
        )
    if patterns.get("guardrail_failures"):
        leads.append(
            "Isolate guardrail failures before attributing value to a score change."
        )
    if history.get("attempts"):
        leads.append(
            "Compare past wins and failures, then check each reopen condition."
        )
    if checkpoint and checkpoint["paused"]:
        leads.append(
            "Check for repeated blockers first. Compare a different explanation "
            "with a primary paper and a working implementation, or reuse a current review."
        )
    if not leads:
        leads.append(
            "Locate an eligible failure and a matched success before estimating upside."
        )
    return {
        "revision": revision,
        "at_commit": commit,
        "sources": hashes,
        "ledger": history,
        **({"checkpoint": checkpoint} if checkpoint else {}),
        "patterns": patterns,
        "leads": leads,
    }


def verify_sources(root: Path, evidence: Json) -> None:
    for name, digest in evidence["sources"].items():
        raw = read_source(root, name, evidence["at_commit"])
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ContractError(f"source changed: {name}")


def audit_holdouts(root: Path) -> Json:
    """Only inspect declared identities and run headers. Never follow raw artifacts."""
    by_id: dict[str, set[str]] = defaultdict(set)
    seen: dict[tuple[str, str], set[str]] = defaultdict(set)
    consumed: set[str] = set()
    issues: list[str] = []
    incomplete: list[str] = []
    paths = sorted((root / "experiments").glob("*/manifest.json"))
    for path in paths:
        name = path.parent.name
        try:
            manifest = load_json(_local(root, path.relative_to(root).as_posix()))
            if validate_schema(manifest, "experiment-manifest-v2.schema.json"):
                raise ContractError("invalid manifest")
            holdout = manifest["evaluation"]["holdout"]
            identity = holdout["id"]
            digest = holdout["dataset_fingerprint"]
            by_id[identity].add(digest)
            seen["id", identity].add(name)
            seen["dataset", digest].add(name)
            expected = declarations(manifest["configuration"]["snapshot"]).get(
                "validation"
            )
            if expected:
                seen["items", expected].add(name)
            if holdout["consumed"]:
                consumed.add(name)
            items: set[str] = set()
            for ref in manifest["evidence"]["runs"]:
                relative = _relative(ref)
                if PurePosixPath(relative).parent != PurePosixPath("runs"):
                    raise ContractError("unexpected run path")
                header = _local(path.parent.resolve(), relative)
                if header.parent != path.parent.resolve() / "runs":
                    raise ContractError("unexpected run destination")
                run = load_json(header)
                if (
                    validate_schema(run, "run-result-v2.schema.json")
                    or run["experiment_id"] != manifest["id"]
                ):
                    raise ContractError("invalid run")
                if run["phase"] != "validation":
                    continue
                consumed.add(name)
                items.add(run["item_set_fingerprint"])
                by_id[run["dataset_id"]].add(run["dataset_fingerprint"])
                seen["id", run["dataset_id"]].add(name)
                seen["dataset", run["dataset_fingerprint"]].add(name)
                seen["items", run["item_set_fingerprint"]].add(name)
                if (
                    run["dataset_id"] != identity
                    or run["dataset_fingerprint"] != digest
                ):
                    issues.append(f"{name}: holdout declaration differs from run")
            if len(items) > 1 or (expected and items and expected not in items):
                issues.append(f"{name}: conflicting validation item sets")
            if not (items or expected) or (name in consumed and not items):
                incomplete.append(name)
        except ContractError as exc:
            incomplete.append(f"{name}: {exc}")
    for identity, digests in sorted(by_id.items()):
        if len(digests) > 1:
            issues.append(f"conflicting dataset fingerprints for ID {identity}")
    for (kind, _), names in sorted(seen.items()):
        if len(names) > 1:
            status = "possible reuse" if names & consumed else "shared reservation"
            issues.append(f"{status} by {kind}: {', '.join(sorted(names))}")
    return {
        "manifests": len(paths),
        "consumed": len(consumed),
        "issues": issues,
        "incomplete": incomplete,
        "scope": "Present manifests and linked run metadata only. Gaps and partial overlap can hide reuse.",
    }
