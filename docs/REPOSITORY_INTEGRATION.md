# Repository integration

Copy `templates/repository-policy.json` to `experiments/policy.json` and adjust
only rules that your repository can justify. The v1 gate's non-negotiable
contract remains preregistration, frozen configuration, exact reproduction,
disjoint holdout use, lane-scoped claims, evidence retention, and rejected-code
cleanup.

Create a caller workflow:

```yaml
name: Experiment evidence
on: [pull_request]

jobs:
  evidence:
    uses: raydeStar/agent-experiment-kit/.github/workflows/evidence-gate.yml@main
    secrets:
      KIT_REPOSITORY_TOKEN: ${{ secrets.KIT_REPOSITORY_TOKEN }}
```

For a private kit repository, `KIT_REPOSITORY_TOKEN` must be a fine-grained token
with read-only Contents access to this repository. Pin a release tag or commit
instead of `main` for production callers.

The provenance gate expects two commits:

1. Add and commit the sealed `experiments/<id>/manifest.json`.
2. Run the experiment, then add run JSON and update only the manifest's mutable
   `evidence`, `status`, and `verdict` fields.

Committing a new manifest alongside already-produced evidence is rejected as
post-hoc registration.

