from __future__ import annotations

import hashlib
import json
import subprocess
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LANES = {"model-capacity", "harness-capability", "product-quality"}
PHASES = {"development", "exact-repeat", "validation", "product-guardrail"}


class ContractError(ValueError):
    """Raised when evidence violates the experiment contract."""


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_json(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ContractError(f"timestamp must include a timezone: {value}")
    return parsed.astimezone(timezone.utc)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def load_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ContractError(f"cannot read JSON from {path}: {exc}") from exc


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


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
    completed = subprocess.run(
        ["git", *args], cwd=repository, text=True, capture_output=True, check=False
    )
    if completed.returncode:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise ContractError(f"git {' '.join(args)} failed: {detail}")
    return completed.stdout.strip()


def added_in_commit(repository: Path, path: Path) -> str:
    relative = path.resolve().relative_to(repository.resolve()).as_posix()
    output = run_git(repository, "log", "--diff-filter=A", "--format=%H", "--", relative)
    commits = [line for line in output.splitlines() if line]
    if not commits:
        raise ContractError(f"git provenance missing: {relative} has no committed add")
    return commits[-1]

