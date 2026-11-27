# Changelog

## 0.4.0 (unreleased)

Preparation for public release.

Added

- `aek record`: writes a run file from an observations artifact and lists it in
  the manifest, computing the sample size, mean, guardrail state, artifact hash
  and item-set fingerprint.
- `aek --version`, and help text with defaults for every `init` option.
- `examples/quickstart`: one synthetic experiment from noise measurement to a
  verdict, accepted or rejected, in a few seconds.
- Docs: experiment lifecycle, glossary, principles. README rewritten.
- `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, issue and pull-request
  templates, Dependabot configuration, code owners.
- CI: Python 3.10 to 3.13 on Linux and Windows, lint, format check, type check,
  coverage floor, and a job that builds the wheel and runs the quickstart from
  it.
- Tests that corrupt valid evidence one way at a time and check the gate names
  each defect.
- `py.typed`; the package passes `mypy` with untyped definitions disallowed.

Changed

- `aek init` refuses a configuration that still contains `replace-with-...`
  template placeholders, refuses a manifest that `validate` would reject, and
  in a git repository checks that the baseline commit exists.
- `aek init` writes `experiments/.gitattributes` (`* -text`) so git never
  converts line endings in evidence. Without it a Windows clone could fail the
  artifact hash check.
- The composite action installs the gate with pinned dependency versions
  (`requirements-gate.txt`), pins `actions/setup-python` to a commit, and no
  longer enables a pip cache that fails in repositories without Python
  dependency files.
- One name for the threshold, "minimum delta", across the docs and the skill.

Unchanged

- The decision rule and the schemas. No existing manifest or evidence is judged
  differently.

## 0.3.0 (2026-11-27)

Added

- `aek noise`: how far repeated runs of an unchanged baseline disagree, from
  totals or from observation files.
- `aek plan`: the smallest true gain the lower-bound rule can pass at a planned
  sample size, the chance a predicted gain passes, and the items needed.
- Docs: planning, project checkpoint, a case study, and a guide to using the
  kit with ECC.
- Templates: prediction ledger, one-page beliefs file, exploration plan.
- `experiment-judge` agent: an independent, read-only review of one
  experiment's evidence.
- Plugin manifests for Claude Code and Codex, and a root `AGENTS.md`.

Changed

- The skill moved to `skills/evidence-first-experiments/`, the layout ECC uses,
  with identical copies under `.agents/skills/` and `.codex/skills/`.
- The skill now starts with noise measurement and a project checkpoint, asks
  for a prediction and a plan before sealing, adds a behavior check before
  outcome runs, and ends with a ledger. It gains "When to Activate",
  "Anti-Patterns" and "Related Skills" sections.

Unchanged

- The acceptance contract, the schemas and the evidence gate. No existing
  manifest or evidence is judged differently.

## 0.2.0 (2026-09-04)

Hardened scientific acceptance: paired-bootstrap lower bound, per-item
observations, exact repeat, disjoint validation, and succession of accepted
experiments on the same runtime path.
