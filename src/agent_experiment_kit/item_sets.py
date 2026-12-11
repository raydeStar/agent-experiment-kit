"""Optional precommitments inside the already sealed configuration."""

from __future__ import annotations

import re
from typing import Any

from .core import ContractError

KEY = "_aek_item_sets_v1"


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
