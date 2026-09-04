# agent-experiment-kit

Reusable evidence-first contracts for agent, model, harness, and product
experiments. It combines a decision skill with deterministic JSON contracts, a
CLI, behavioral tests, and a private-repository-compatible composite GitHub
Action.

The kit enforces a narrow bargain: predeclare one candidate, freeze its
configuration, derive metrics from hashed per-item observations, beat a paired
control with a predeclared uncertainty bound, reproduce the win on the exact
item set and source revision, touch a disjoint holdout only after reproduction,
make claims only in the tested lane, and restore rejected runtime code to its
baseline state while preserving its evidence.

## What is enforced

- Frozen manifest digest and evidence timestamps reject post-hoc declarations.
- Every run must match the sealed manifest, configuration fingerprint, and
  measured source commit. Repository-wide provenance holds the newest accepted
  candidate for each runtime path to `HEAD`; a later accepted experiment may
  supersede an earlier candidate without invalidating its historical evidence.
- Artifact files are required, SHA-256 verified, immutable after first commit,
  and used to recompute sample size, metric value, and guardrail state.
- Baseline and candidate observations must be paired on identical inputs.
- Promotion uses a predeclared paired-bootstrap lower confidence bound rather
  than an aggregate point estimate alone.
- Promotion requires passing development, exact-repeat, disjoint-validation,
  and product-guardrail evidence.
- `model-capacity`, `harness-capability`, and `product-quality` are independent
  claim lanes.
- Rejected candidates fail validation while any declared runtime content still
  differs from the baseline commit.
- Protected runtime changes fail CI unless the current PR contains a valid
  accepted experiment measured from the current merge base and unchanged candidate SHA.
- `benchmark-qualified` and `contract-verified` are distinct terminal decisions;
  deterministic hardening cannot masquerade as benchmark uplift.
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
  --claim-scope benchmark-uplift `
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
  --minimum-sample-size 30 `
  --control unchanged-harness `
  --holdout-id opaque-cert-v1 `
  --holdout-fingerprint bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb `
  --rollback "Remove the verifier path and restore the baseline route."
```

Commit that manifest before producing evidence. Store per-item observation
artifacts under `experiments/<id>/raw/`, reference their hashes from immutable
run files under `experiments/<id>/runs/`, and list the runs in `evidence.runs`.
Then use:

```powershell
aek --repository-root . compare --id exp-verifier-v1 --output experiments/exp-verifier-v1/comparison.json
aek --repository-root . finalize --id exp-verifier-v1 --decision benchmark-qualified --reason "All sealed gates passed."
aek --repository-root . validate --id exp-verifier-v1 --git-provenance
```

See [scientific acceptance](docs/SCIENTIFIC_ACCEPTANCE.md),
[repository integration](docs/REPOSITORY_INTEGRATION.md), the
[manifest schema](schemas/experiment-manifest-v2.schema.json), the
[run schema](schemas/run-result-v2.schema.json), the
[observation schema](schemas/observations-v1.schema.json), and the discoverable skill at
`.codex/skills/evidence-first-experiments/SKILL.md`.

The portable wrappers `scripts/initialize.py`, `scripts/validate.py`,
`scripts/compare.py`, and `scripts/finalize.py` expose the same commands when an
installed console entry point is inconvenient. They always target the current
repository and return the gate's exact exit code.

## Boundaries

This repository does not run benchmark workloads, hide holdout answers, prove
that an untrusted runner executed the command it reports, or decide whether a
metric is meaningful. It verifies committed evidence and derives its decision
from that evidence. Trusted-runner attestations remain future work. Alas,
wizardry can seal a manifest; it cannot make a bad metric wise.
