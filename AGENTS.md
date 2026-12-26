# Working in this repository

This repository is the experiment gate itself. Changes here alter how every
caller's experiments are judged, so the bar is higher than for ordinary code.

## What must not weaken

- The sealed manifest digest and the rule that it is committed before results.
- Per-item pairing on identical input fingerprints.
- The lower-confidence-bound decision rule and its predeclared minimum effect
  and minimum sample size.
- Under the opt-in holdout rule, the same bound on unseen items alone, and the
  policy check that keeps the choice with the repository. Never pool seen items
  into that bound.
- Exact repeat, disjoint validation, lane-scoped claims, and removal of
  rejected runtime code.
- Immutability of committed run files and artifacts.

A change that relaxes any of these needs the owner's explicit decision. Do not
make it in passing.

## Conventions

- Run `python -m pytest`, `python -m ruff check .`, `python -m ruff format
  --check .` and `python -m mypy` before proposing a change. Tests use synthetic
  evidence only; nothing here runs a model, a benchmark workload or an upload.
- Schemas are versioned. A change that existing evidence would fail is a new
  schema version, not an edit.
- `aek noise`, `aek plan` and `aek choose` are advisory. They never read or write a
  manifest's decision and must stay that way.
- A rule in the skill needs a line in `docs/METHODS.md` that says what supports it.
- Discovery is advisory. Keep private evidence out of shared method history,
  never load live statistics at a historical cutoff and never treat a probe
  as qualification evidence.
- The skill's source is `skills/evidence-first-experiments/SKILL.md`. The copies
  under `.agents/skills/` and `.codex/skills/` must be byte-identical; a test
  checks this. Edit the source, then copy.
- Version numbers in `pyproject.toml`, `src/agent_experiment_kit/__init__.py`
  and the four plugin and marketplace manifests move together; a test checks
  this.
- The schemas ship inside the package at `src/agent_experiment_kit/schemas/`.
  The copies under `schemas/` are the published reference and must be
  byte-identical; a test checks this.
- Values read from manifests and run files reach git as arguments. Only a
  value that passed its schema, and for revisions `is_commit_sha`, may get
  that far.
- Record user-visible changes in `CHANGELOG.md`.

## Layout

```
src/agent_experiment_kit/   the gate, the CLI and the planning arithmetic
schemas/                    manifest, run and observation contracts
skills/                     the skill, in the layout shared with ECC
agents/                     the independent experiment judge
docs/                       lifecycle, acceptance rule, planning, glossary
examples/quickstart/        one synthetic experiment, start to verdict
examples/choosing/          simulation behind `aek choose`
templates/                  policy, configuration, ledger, beliefs, verdict
tests/                      behavioral tests on synthetic evidence
```
