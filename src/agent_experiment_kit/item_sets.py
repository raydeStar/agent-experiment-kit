"""Optional precommitments inside the already sealed configuration."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .core import ContractError, load_json, sha256_json

KEY = "_aek_item_sets_v1"


def read_item_set(value: str) -> tuple[str, list[tuple[str, str]]]:
    """A digest as given, or the digest and the items listed in a JSON file.

    The file is an observations document, or `{"items": [...]}` with an `item_id`
    and an `input_fingerprint` for each item. Values and answers are not read.
    """
    if re.fullmatch("[0-9a-f]{64}", value):
        return value, []
    document = load_json(Path(value))
    rows = document.get("items", document.get("observations"))
    pairs = []
    for row in rows if isinstance(rows, list) else []:
        item = row.get("item_id") if isinstance(row, dict) else None
        fingerprint = row.get("input_fingerprint") if isinstance(row, dict) else None
        if (
            not isinstance(item, str)
            or not item
            or not isinstance(fingerprint, str)
            or not re.fullmatch("[0-9a-f]{64}", fingerprint)
        ):
            raise ContractError(
                f"{value}: every item needs a text item_id and a SHA-256 "
                "input_fingerprint"
            )
        pairs.append((item, fingerprint))
    if not pairs or any(len(set(column)) != len(pairs) for column in zip(*pairs)):
        raise ContractError(f"{value}: needs items, each id and input listed once")
    pairs.sort()
    identities = [{"item_id": i, "input_fingerprint": f} for i, f in pairs]
    return sha256_json(identities), pairs


def shared_items(seen: list[tuple[str, str]], unseen: list[tuple[str, str]]) -> bool:
    """True if any item id or any input appears in both lists."""
    return any(set(a) & set(b) for a, b in zip(zip(*seen), zip(*unseen)))


def declarations(snapshot: dict[str, Any]) -> dict[str, str]:
    if KEY not in snapshot:
        return {}
    sets = snapshot[KEY]
    if (
        not isinstance(sets, dict)
        or not sets
        or sets.keys() - {"development", "validation"}
        or any(
            not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest)
            for digest in sets.values()
        )
    ):
        raise ContractError("expected development or validation item-set SHA-256")
    if len(set(sets.values())) != len(sets):
        raise ContractError("development and validation item sets must be disjoint")
    return dict(sets)


def check_items(snapshot: dict[str, Any], phase: str, actual: str) -> None:
    expected = declarations(snapshot).get(
        "development" if phase == "exact-repeat" else phase
    )
    if expected and actual != expected:
        raise ContractError(
            f"{phase} item-set fingerprint differs from the sealed declaration"
        )
