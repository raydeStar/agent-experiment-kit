# Repository integration

This page sets the gate up as a required check in your own repository. The
steps an experiment goes through are in the
[experiment lifecycle](EXPERIMENT_LIFECYCLE.md).

## 1. Say which paths are protected

Copy [`templates/repository-policy.json`](../templates/repository-policy.json)
to `experiments/policy.json`. Replace the example `protected_runtime_paths`
with the source and configuration globs whose behavior may not merge without
an accepted experiment.

`allowed_decision_rules` says which acceptance rules your repository honors. The
default is `every-phase` alone. Add `holdout` to accept experiments sealed with
[the holdout rule](SCIENTIFIC_ACCEPTANCE.md#the-holdout-rule). The key needs
version 0.6.0 or newer. Older versions stop on a policy key they do not know, so
update the pinned action first, or leave the key out.

Without a policy file nothing is protected: the gate still validates every
experiment in the repository, but it does not block other changes.

## 2. Add the workflow

```yaml
name: Experiment evidence
on: [pull_request]

permissions:
  contents: read

jobs:
  evidence-gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
        with:
          fetch-depth: 0
      - uses: raydeStar/agent-experiment-kit@FULL_COMMIT_SHA
        with:
          changed-base: ${{ github.event.pull_request.base.sha }}
```

- `fetch-depth: 0` is required. The provenance check reads commit history.
- Pin the kit to the full commit SHA of a release. Do not call `main` from a
  required check.
- The action installs the gate with the dependency versions listed in the
  kit's `requirements-gate.txt`, so a run today and a run next year resolve the
  same packages.

Make the `evidence-gate` job a required status check on your default branch.
The workflow passes the pull request's base SHA to the validator, so an older
acceptance for the same path cannot authorize a new change.

Two consequences are worth knowing before you rely on it:

- **The pull request is judged by the target branch's policy.** A change to
  `experiments/policy.json` takes effect once it has merged, so a pull request
  cannot remove its own protection. A repository adding its first policy file
  is judged by the new one, except for `allowed_decision_rules`: an experiment under
  the holdout rule fails until a policy that allows it has merged.
- **An acceptance holds only while its sealed baseline is the merge base.** If
  the target branch moves after the experiment was sealed, the experiment no
  longer authorizes the change: rebase and measure again, or merge promptly.
  This is deliberate. A candidate is accepted against the code it was measured
  on, not against whatever the branch has since become.

If you keep the kit in a private fork, allow your other private repositories
to use its action under the fork's **Settings > Actions > General > Access**.

## 3. Keep evidence byte-exact

Evidence is hashed byte for byte. `aek init` writes
`experiments/.gitattributes` containing `* -text`, which stops git converting
line endings in that folder. Commit it. Without it, an experiment that passes
on Linux can fail its hash check in a Windows clone.

## 4. Commit in the order the gate expects

1. The sealed `experiments/<id>/manifest.json`, by itself.
2. The candidate code.
3. The run files and artifacts, after the code they measure. From here on,
   only the manifest's `evidence`, `status` and `verdict` fields change.
4. The verdict.

Committing a new manifest alongside already-produced evidence is rejected as
post-hoc registration.

Run files and artifacts are immutable after their first commit. A correction
is a new run, never an edit to inconvenient evidence.

## Successive experiments on the same path

Accepted experiments may follow one another on the same protected path. In a
repository-wide validation the gate enforces only the newest accepted
candidate on each path. Earlier manifests keep their declarations, runs and
artifacts; validating an earlier experiment by id still reports that its
measured candidate is no longer the current runtime.

## What the contract always requires

Preregistration, a frozen configuration, exact reproduction, a disjoint holdout
used once, lane-scoped claims, retained evidence, and removal of rejected code.
A policy file can narrow which lanes are allowed and which paths are
protected. It cannot switch these off.
