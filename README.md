# agent-experiment-kit

Reusable evidence-first contracts for agent, model, harness, and product
experiments. It combines a decision skill with deterministic JSON contracts, a
CLI, behavioral tests, and a reusable GitHub Actions gate.

The kit enforces a narrow bargain: predeclare one candidate, freeze its
configuration, beat a paired control, reproduce the win exactly, touch the
holdout only after reproduction, make claims only in the tested lane, and
remove rejected runtime code while preserving its evidence.

## What is enforced

- Frozen manifest digest and evidence timestamps reject post-hoc declarations.
- Every run must match the sealed manifest and configuration fingerprints.
- Promotion requires passing development, exact-repeat, disjoint-validation,
  and product-guardrail evidence.
- `model-capacity`, `harness-capability`, and `product-quality` are independent
  claim lanes.
- Rejected candidates fail validation while any declared runtime path remains.
- Git provenance can require the manifest to be committed before result files.

## Install and verify

```powershell
python -m pip install -e ".[test]"
python -m pytest
aek --repository-root . validate --git-provenance
```

## Start an experiment

```powershell
aek --repository-root . init `
  --id exp-verifier-v1 `
  --lane harness-capability `
  --hypothesis "A bounded read-back verifier improves strict completion by 0.10." `
  --mechanism bounded-read-back `
  --baseline-sha 0123456789012345678901234567890123456789 `
  --branch experiment/verifier-v1 `
  --runtime-path src/runtime/verifier.py `
  --configuration-file experiment-configuration.json `
  --development-slice public-dev-v1 `
  --metric strict-completion `
  --minimum-delta 0.10 `
  --control unchanged-harness `
  --holdout-id opaque-cert-v1 `
  --holdout-fingerprint bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb `
  --rollback "Remove the verifier path and restore the baseline route."
```

Commit that manifest before producing evidence. Add immutable run files under
`experiments/<id>/runs/`, list them in `evidence.runs`, then use:

```powershell
aek --repository-root . compare --id exp-verifier-v1 --output experiments/exp-verifier-v1/comparison.json
aek --repository-root . finalize --id exp-verifier-v1 --decision promoted --reason "All sealed gates passed."
aek --repository-root . validate --id exp-verifier-v1 --git-provenance
```

See [repository integration](docs/REPOSITORY_INTEGRATION.md), the
[manifest schema](schemas/experiment-manifest-v1.schema.json), the
[run schema](schemas/run-result-v1.schema.json), and the discoverable skill at
`.codex/skills/evidence-first-experiments/SKILL.md`.

The portable wrappers `scripts/initialize.py`, `scripts/validate.py`,
`scripts/compare.py`, and `scripts/finalize.py` expose the same commands when an
installed console entry point is inconvenient. They always target the current
repository and return the gate's exact exit code.

## Boundaries

This repository does not run benchmark workloads, hide holdout answers, or
decide whether a metric is meaningful. It makes declared evidence auditable and
rejects several common forms of self-deception. Alas, wizardry can seal a
manifest; it cannot make a bad metric wise.
