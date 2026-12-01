# Contributing

Thank you for considering a contribution. This repository is the experiment
gate itself: a change here alters how every caller's experiments are judged.
Read [AGENTS.md](AGENTS.md) for what must not weaken.

## Before you start

- For a bug, open an issue with the smallest evidence that shows it: the
  manifest, run file or command, what you expected and what happened.
- For a change to the acceptance contract or a schema, open an issue first.
  These changes need a decision before a pull request.
- Security problems go through the private process in [SECURITY.md](SECURITY.md).

## Development setup

```
python -m pip install -e ".[dev]"
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m mypy
```

Python 3.10 to 3.13 are supported and tested on Linux and Windows. Tests use
synthetic evidence only. Nothing in the suite may run a model, a benchmark
workload or a network call.

`python examples/quickstart/run.py` walks one synthetic experiment through the
whole gate and is a quick way to see a change's effect end to end.

## Pull requests

- One purpose per pull request, with tests for the behavior it changes.
- A test that shows bad evidence being rejected is worth more than a test that
  shows good evidence passing.
- Keep the skill's three copies identical and the version numbers in step; the
  packaging tests check both.
- Add a line to [CHANGELOG.md](CHANGELOG.md) for anything a user would notice.
- Say plainly in the description what you verified and what you did not.

## Versioning

The package follows semantic versioning. Until 1.0, a minor version may change
behavior; the changelog says when it does. Schemas carry their own version in
the file name and are never edited in a way that would fail existing evidence:
an incompatible change is a new schema version.

## Releasing

1. Update the version in `pyproject.toml`, `src/agent_experiment_kit/__init__.py`
   and the four plugin and marketplace manifests.
2. Move the changelog entries under the new version.
3. Merge to `main` with every check green.
4. Tag the merge commit `vX.Y.Z` and publish a GitHub release from the tag,
   with the wheel and sdist from `python -m build` attached and their SHA-256
   hashes in the notes. Publishing the release runs `publish.yml`, which uploads
   those same two files to PyPI through trusted publishing.
5. Callers pin the composite action to the release's full commit SHA.
