# Changelog

## 0.3.0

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
  for a prediction and a plan before sealing, adds a behaviour check before
  outcome runs, and ends with a ledger. It gains "When to Activate",
  "Anti-Patterns" and "Related Skills" sections.

Unchanged

- The acceptance contract, the schemas and the evidence gate. No existing
  manifest or evidence is judged differently.

## 0.2.0

Hardened scientific acceptance: paired-bootstrap lower bound, per-item
observations, exact repeat, disjoint validation, and succession of accepted
experiments on the same runtime path.
