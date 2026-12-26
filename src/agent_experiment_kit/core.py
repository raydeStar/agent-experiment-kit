from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LANES = {"model-capacity", "harness-capability", "product-quality"}
PAIRED_PHASES = ("development", "exact-repeat", "validation")
PHASES = {*PAIRED_PHASES, "product-guardrail"}

# Which phases have to prove the gain. The rule is sealed with the manifest.
EVERY_PHASE = "every-phase"
HOLDOUT = "holdout"
# rule -> (manifest schema version, sealed analysis method)
DECISION_RULES = {
    EVERY_PHASE: ("2.0", "paired-bootstrap-lower-bound"),
    HOLDOUT: ("3.0", "holdout-lower-bound"),
}

_COMMIT_SHA = re.compile("[0-9a-f]{40}")
_TIMESTAMP = re.compile(
    "([0-9]{4}-[0-9]{2}-[0-9]{2})[Tt ]"
    "([0-9]{2}:[0-9]{2})(:[0-9]{2})?([.][0-9]+)?"
    "(Z|z|[+-][0-9]{2}:?[0-9]{2})"
)


class ContractError(ValueError):
    """Raised when evidence violates the experiment contract."""


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_json(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def decision_rule(manifest: dict[str, Any]) -> str:
    """The sealed rule. Anything that is not the holdout method is the strict rule."""
    method = manifest["evaluation"]["primary_metric"]["analysis"].get("method")
    return HOLDOUT if method == DECISION_RULES[HOLDOUT][1] else EVERY_PHASE


def is_commit_sha(value: Any) -> bool:
    """True for a full lowercase commit SHA: the only revision form evidence may name.

    Values read from manifests and run files reach git as arguments. Anything
    that is not a plain SHA, such as a string beginning with a dash, must never
    get that far.
    """
    return isinstance(value, str) and _COMMIT_SHA.fullmatch(value) is not None


def parse_time(value: Any) -> datetime:
    """Parse an ISO 8601 timestamp with a timezone, the same way on every Python."""
    match = _TIMESTAMP.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise ContractError(
            f"invalid timestamp (need ISO 8601 with a timezone): {value}"
        )
    date, clock, seconds, fraction, zone = match.groups()
    fraction = (fraction or ".0")[:7].ljust(7, "0")
    if zone in "Zz":
        zone = "+00:00"
    elif ":" not in zone:
        zone = f"{zone[:3]}:{zone[3:]}"
    try:
        parsed = datetime.fromisoformat(
            f"{date}T{clock}{seconds or ':00'}{fraction}{zone}"
        )
    except ValueError as exc:
        raise ContractError(f"invalid timestamp: {value}") from exc
    return parsed.astimezone(timezone.utc)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def load_json(path: Path) -> dict[str, Any]:
    try:
        loaded = json.loads(
            path.read_text(encoding="utf-8"),
            parse_constant=lambda value: (_ for _ in ()).throw(
                ValueError(f"non-finite JSON number: {value}")
            ),
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise ContractError(f"cannot read JSON from {path}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ContractError(f"expected a JSON object in {path}")
    return loaded


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Always LF: evidence is hashed byte for byte and must not differ by platform.
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise ContractError(f"cannot hash artifact {path}: {exc}") from exc
    return digest.hexdigest()


def frozen_manifest_payload(manifest: dict[str, Any]) -> dict[str, Any]:
    payload = deepcopy(manifest)
    for mutable_key in ("status", "evidence", "verdict"):
        payload.pop(mutable_key, None)
    preregistration = payload.setdefault("preregistration", {})
    preregistration.pop("digest", None)
    return payload


def manifest_digest(manifest: dict[str, Any]) -> str:
    return sha256_json(frozen_manifest_payload(manifest))


def run_git(repository: Path, *args: str) -> str:
    # Git paths are UTF-8 regardless of the platform default.
    return git_bytes(repository, *args).decode("utf-8", errors="replace").strip()


def git_bytes(repository: Path, *args: str) -> bytes:
    # A replacement object or a local graft must never supply the family tree.
    environment = dict(os.environ)
    environment.update(GIT_NO_REPLACE_OBJECTS="1", GIT_GRAFT_FILE=os.devnull)
    environment.pop("GIT_SHALLOW_FILE", None)
    completed = subprocess.run(
        ["git", *args],
        cwd=repository,
        env=environment,
        capture_output=True,
        check=False,
    )
    if completed.returncode:
        detail = (completed.stderr.strip() or completed.stdout.strip()).decode(
            "utf-8", errors="replace"
        )
        raise ContractError(f"git {' '.join(args)} failed: {detail}")
    return completed.stdout


def added_in_commit(repository: Path, path: Path) -> str:
    """The commit that first added `path`, on any branch that reached HEAD.

    `--full-history` matters: without it git simplifies history, and a file
    deleted on one branch and re-added on another appears to have been added
    only once, by the later commit.
    """
    relative = path.resolve().relative_to(repository.resolve()).as_posix()
    output = run_git(
        repository,
        "--literal-pathspecs",
        "log",
        "--full-history",
        "--diff-filter=A",
        "--format=%H",
        "--",
        relative,
    )
    commits = [line for line in output.splitlines() if line]
    if not commits:
        raise ContractError(f"git provenance missing: {relative} has no committed add")
    return commits[-1]
