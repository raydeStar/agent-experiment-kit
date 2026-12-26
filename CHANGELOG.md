# Changelog

## Unreleased

Added

- `aek choose` picks the version to carry forward when no affordable test can prove a
  gain. It keeps the baseline unless a version leads by more than one standard error. It
  is advisory and never evidence. `examples/choosing/simulate.py` tests the rule.
- [Where each rule comes from](docs/METHODS.md): the evidence for every rule in the skill,
  its limits, and what was taken out.
- `aek init` accepts a JSON file of items for `--development-item-set` and
  `--validation-item-set`, and refuses two files that share an item.

Changed

- The skill is rewritten around three questions: learn, choose or claim. It is less than
  half its former length. Fixed budgets and `aek rank` are no longer part of it. The
  commands remain and are marked experimental.
- **The holdout rule asks for more.** Both item sets must be sealed, no earlier run may
  have used an unseen item's id or input, development must pass before the unseen items
  are run, the confidence level must be at least 0.9 and the minimum sample size at
  least 20. Each closes a way in which bad evidence was accepted. Schema v3 keeps its
  number because no release has carried it yet: experiments sealed under this rule with
  an unreleased version must be sealed again. The default rule judges as before.
- With `--changed-base`, an experiment whose decision rule the target branch does not
  allow fails, even when it touches no protected path or the branch has no policy file.

Fixed

- Under the holdout rule, a shown gain exactly equal to the minimum delta no longer
  fails on floating-point rounding.
- A malformed `allowed_decision_rules` or `allowed_claim_lanes` is reported as a policy
  error instead of a crash.

## 0.6.0 (2026-12-26)

An opt-in rule that a small panel can pass, a way to find the next idea before
spending on it, and a skill that works wherever it is installed. The default
decision rule, schema v2 and existing evidence are unchanged: experiments
recorded with 0.4.1 get the same verdicts and the same comparison reports.
Version 0.5.0 was never released.

**Upgrading.** Move the composite action's pin to this release before adding
`allowed_decision_rules` to `experiments/policy.json`. Older versions refuse a
policy key they do not know, and schema v3 manifests, rather than ignore them.

Added

- The holdout decision rule: `aek init --decision-rule holdout`. Development and
  its repeat must show the minimum delta, and unseen items alone must prove it
  with the lower bound. On a 58-item panel it accepts a true six-task gain about
  36% of the time, where the default rule accepts 9%. Both accept a candidate
  that only learned its development items about 2% of the time.
  [The rule, its cost and its limits](docs/SCIENTIFIC_ACCEPTANCE.md#the-holdout-rule).
  It uses manifest schema v3. The default rule, schema v2 and existing evidence
  are unchanged.
- `allowed_decision_rules` in `experiments/policy.json`. The default allows
  `every-phase` only, so a repository opts in to the holdout rule and a pull
  request cannot opt itself in.
- `aek plan --decision-rule holdout` and `--validation-items` forecast it.
- `aek noise` reports items that failed every baseline run and how often such an
  item could still be solved. [When to leave them out](docs/PLANNING.md#items-that-never-move).
- `aek discover --decisions FILE` counts attempts across sessions and
  pauses families in `aek rank` after five attempts without a decision
  change. Set `--review-after N` to choose the limit. A plan can include
  a `prior_work` note and record the decision before and after research.
  See [the example](examples/discovery/checkpoint.py) and
  [paper and repository comparisons](docs/PRIOR_WORK.md).
- `aek diagnose` reports matched two-factor contrasts, group contributions,
  leave-one-group-out means and early leader reversals. Try the
  [offline example](examples/diagnose/run.py) and [research guide](docs/RESEARCH_WHEN_STALLED.md).
- Discovery reads mechanism and hypothesis ledgers, recognizes `fail` and
  `toss` as prior negatives and summarizes optional family labels.
  Ranking can prioritize distinct families and explicit decision probes.
  Sealed evidence and promotion rules are unchanged.
- Discovery in the experiment skill and three advisory commands. Inventory
  public evidence, prioritize competing mechanisms under a shared probe
  budget and reproduce a saved decision. A local method history tracks
  outcomes and matched costs. Try the [offline example](docs/DISCOVERY.md).
- Optional item-set commitments at initialization and a repository-wide
  holdout metadata audit. Existing experiments need no migration.

- `aek screen` checks a fixed success count for a bounded exploratory probe.
  Required controls and complete sealed phases remain mandatory.
- `aek compare --require-pass PHASE` returns 1 if any paired phase through
  that point has failed or is incomplete. Plain comparison still reports
  valid evidence with exit 0. Validation and reporting now share one analysis.
- The skill starts with the decision, prior evidence and a bounded probe.
  The exploration template names a stop and a budget. Optional ledger
  columns track cost to a decision, evidence and reversals.
- [Proxy calibration](docs/CASE_STUDY_PROXY_CALIBRATION.md) includes four
  repeated comparisons at five durations and an unresolved second case.

- `agent_experiment_kit.provenance.verify_frozen_file` checks original file
  bytes and commit order for evaluators that use their own evidence format.
  Git checks ignore local object replacements and graft overrides.

- The quickstart shows both synthetic verdicts and explains the evidence check printed for each.

- The package is on PyPI, from 0.4.1: `pip install agent-experiment-kit`.
  Publishing a GitHub release uploads its attached wheel and sdist through
  trusted publishing (`.github/workflows/publish.yml`).

- Project checkpoint: when variants solve different items, compare their
  combined coverage with the same number of runs of the unchanged baseline
  before reading it as a difference between the variants. The skill says the
  same under exploration. Taught by the case study, where 12 of 23 tasks
  changed outcome between identical runs.

- Ledger: a `source` column recording where each idea came
  from, so the hit rate can be split by it. Add the column to an existing
  ledger; earlier rows may leave it empty.

Changed

- `aek noise` flags binary observations and recommends gain-aware flip-rate
  planning. `aek plan` estimates item costs and recalculates binary spread
  for the null and detectable gains. Forecasts remain advisory. The
  acceptance rule and evidence schemas are unchanged.
- The quickstart uses the pass/fail model and labels its synthetic example
  of an underpowered run.

- Skill and glossary: a holdout is consumed when anything seen in it
  influences the implementation, a success or a trace as much as a failure.
  The wording used to name failures only.

Fixed

- The skill's links work from every copy. They were relative to `skills/`,
  so they led nowhere from `.agents/`, `.codex/` or another project.
- The skill checks the installed `aek` version before relying on commands
  that 0.4.1 does not have.

## 0.4.1 (2026-12-01)

Maintenance release. The gate, the decision rule and all three schemas are
unchanged.

Changed

- The composite action sets up Python with `actions/setup-python` v7.1.0, up
  from v6, still pinned to a commit.
- The `test` and `dev` extras allow pytest 9.

Removed

- A coverage database committed by mistake. `.coverage` files are now ignored.

## 0.4.0 (2026-11-27)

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

Security

- Fixed a git argument injection. Run files were read without schema checks and
  their `source_sha` was passed to git, so a pull request could make
  `aek validate --changed-base` write to an arbitrary file. Run files are now
  schema-checked before any git call, and only a full commit SHA may be passed
  as a revision.

Gate changes: evidence that used to pass and now fails

- A run file under `runs/` that the manifest does not list.
- Two accepted experiments measured at the same commit no longer cancel each
  other's path enforcement.
- A file deleted and re-added through a merge is still held to its first
  commit (`git log --full-history`).
- Protected-path checks: non-ASCII file names, files renamed out of a protected
  path, and a pull request that edits `experiments/policy.json` to remove its
  own protection. The policy is now read from the target branch.
- A `benchmark-uplift` claim with a minimum delta of zero or less.
- A product guardrail satisfied only by a baseline-arm run.
- The same input counted under several item ids.
- A verdict dated before the seal or before its evidence, or with an unreadable
  date.

Gate changes: evidence that used to fail and now passes

- A rejected experiment no longer blocks a later accepted experiment from
  changing the same path in repository-wide validation.
- A phase below the minimum sample size no longer blocks a `rejected`,
  `inconclusive` or `blocked` verdict. It still cannot be accepted.
- A declared runtime directory authorizes the files beneath it.
- A reported mean is compared with a relative tolerance, so a plain mean of
  large values is not rejected for floating-point rounding.
- Timestamps parse the same on every supported Python, including fractional
  seconds and `+0000` offsets.

Fixed

- Installs with `pip install --target` or `--user` could not find the schemas.
  They now ship inside the package.
- `write_json` always writes LF, so evidence recorded on Windows hashes the same
  on Linux.
- Malformed input is reported instead of crashing: unreadable timestamps,
  values too large for a float, a manifest or policy that is not a JSON object,
  a repository root that does not exist, and characters the console cannot
  encode.
- `aek plan --flip-rate` no longer errors when the expected gain exceeds the
  flip rate, and a steady instrument can be planned for. `aek noise` shows the
  run count at the top of the spread's range as well as at its point estimate.
- A shallow clone is reported as such under `--git-provenance`.

Unchanged

- The bootstrap decision rule and all three schemas.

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
