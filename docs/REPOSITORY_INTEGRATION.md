# Repository integration

Copy `templates/repository-policy.json` to `experiments/policy.json`. Replace
the example `protected_runtime_paths` with the source and configuration globs
whose behavior may not merge without measured acceptance. The v2 gate's non-negotiable
contract remains preregistration, frozen configuration, exact reproduction,
disjoint holdout use, lane-scoped claims, evidence retention, and rejected-code
cleanup.

Create a caller workflow:

```yaml
name: Experiment evidence
on: [pull_request]

jobs:
  evidence:
    uses: raydeStar/agent-experiment-kit/.github/workflows/evidence-gate.yml@FULL_COMMIT_SHA
    with:
      kit_ref: FULL_COMMIT_SHA
    secrets:
      KIT_REPOSITORY_TOKEN: ${{ secrets.KIT_REPOSITORY_TOKEN }}
```

Before a private caller can resolve this workflow, open this repository's
**Settings > Actions > General > Access** and allow access from private
repositories owned by the same account. `KIT_REPOSITORY_TOKEN` must then be a
fine-grained token with read-only Contents access to this repository. Pin the
full kit commit SHA in both locations; do not call `main` from a required gate.

Make the caller's `evidence-gate` job a required pull-request check. The workflow
passes the pull request's base SHA to the validator, so an older acceptance for
the same path cannot authorize a new change.

The provenance gate expects two commits:

1. Add and commit the sealed `experiments/<id>/manifest.json`.
2. Run the experiment, then add run JSON and update only the manifest's mutable
   `evidence`, `status`, and `verdict` fields.

Committing a new manifest alongside already-produced evidence is rejected as
post-hoc registration.

Run and artifact files are immutable after their first commit. Corrections are
new runs, never edits to inconvenient evidence.
