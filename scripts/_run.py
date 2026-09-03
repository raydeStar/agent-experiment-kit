from __future__ import annotations

import sys
from pathlib import Path

from agent_experiment_kit.cli import main


def run(command: str) -> int:
    """Run one deterministic subcommand against the current repository."""
    return main(["--repository-root", str(Path.cwd()), command, *sys.argv[1:]])

