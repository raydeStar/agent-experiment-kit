# Repository integration

Copy `templates/repository-policy.json` to `experiments/policy.json`. Replace
the example `protected_runtime_paths` with the source and configuration globs
whose behavior may not merge without measured acceptance. The v2 gate's non-negotiable
contract remains preregistration, frozen configuration, exact reproduction,
disjoint holdout use, lane-scoped claims, evidence retention, and rejected-code
cleanup.

Create a caller workflow. The caller checks out itself; GitHub downloads the
private composite action at the pinned commit without requiring a repository
PAT:

```yaml
name: Experiment evidence
on: [pull_request]

jobs:
  evidence:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
        with:
          fetch-depth: 0
      - uses: raydeStar/agent-experiment-kit@FULL_COMMIT_SHA
        with:
          changed-base: ${{ github.event.pull_request.base.sha }}
```

Before a private caller can resolve this workflow, open this repository's
**Settings > Actions > General > Access** and allow access from private
repositories owned by the same account. Pin the full kit commit SHA; do not call
`main` from a required gate.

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

Successive accepted experiments may change the same protected path. During a
repository-wide validation, the gate enforces only the newest accepted candidate
on each path. Earlier manifests still retain immutable declarations, runs, and
artifacts; validating an earlier experiment by ID continues to report that its
measured candidate is no longer the current runtime.
