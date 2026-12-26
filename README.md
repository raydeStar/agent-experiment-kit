# agent-experiment-kit

[![PyPI](https://img.shields.io/pypi/v/agent-experiment-kit)](https://pypi.org/project/agent-experiment-kit/)

**Know whether a change to your AI agent actually helped, before you ship it.**

Benchmark scores for agents and models move from run to run. A change that
looks like a win is often noise, and it ships anyway. This kit is a small
command-line tool and CI check that makes a claimed improvement earn its place:

- the plan is sealed before any result exists;
- the change is compared with an unchanged baseline on the same items;
- the gain must clear a confidence bound, happen again, and hold on items it
  has never seen;
- a change that fails is removed, and the record of its failure is kept.

It is for teams who tune prompts, tools, models or routing against a benchmark
and want a merge gate they can defend. It does not run your benchmark. It
judges the evidence your runs produce.

The ideas behind it are in [seven principles](PRINCIPLES.md), written for
anyone, with or without a statistics background.

## Find a worthwhile idea first

Most changes are too small to see, so the idea matters more than the test. Ask the
[skill](skills/evidence-first-experiments/SKILL.md) what limits your system. It splits
the system into parts, finds which one fails, and swaps in a perfect version of it to
see how much the whole could gain. Then it tries to kill the idea cheaply, before any
score is bought. [Where each rule comes from](docs/METHODS.md) gives the evidence.

## Choose when nothing can be proven

Often no affordable test can prove a gain, and you still have to pick a version.
Give `aek choose` every score you have:

```
aek choose --baseline old --scores old 0.36 0.38 0.37 0.35 0.39 --scores new 0.395 --scores other 0.39 0.38 0.40 0.39
```

It keeps the baseline unless a version leads by more than one standard error, so a
single run needs a larger lead than several do. The answer is a choice for the next
step, never evidence of a gain. `python examples/choosing/simulate.py` tests the rule on projects
whose true gains are known.

## Rank ideas by formula (experimental)

`aek discover`, `aek rank` and `aek replay` list evidence, order ideas and save the
decision. The weights in the ranking are invented and nothing yet shows that they pick
better ideas. Try `python examples/discovery/run.py` and see
[discovery and replay](docs/DISCOVERY.md).

## When progress stalls

Run `python examples/discovery/checkpoint.py` to see an agent choose a
different next test after five attempts on the same idea. The optional
[decision log](docs/DISCOVERY.md#carry-decisions-across-sessions) carries
that history across sessions. A negative result that changes the next
action counts as progress. [Prior work](docs/PRIOR_WORK.md) shows how to
check a paper against running code and decide what to borrow.

Run `python examples/diagnose/run.py` from an installed checkout. In this
example, a retry appears useless until indexing works. A single group then
accounts for the entire gain. Use `aek diagnose` to test a pair of changes,
inspect results with each group omitted and check whether early leads last.
[Research when stalled](docs/RESEARCH_WHEN_STALLED.md) covers the winning
teams' methods, the input format and time-ordered paper simulations.
[Discovery options](docs/DISCOVERY.md#when-proposals-cluster) let you
compare different approaches and rank a diagnostic with a small score ceiling.
None of these results can promote a change.

## Decide whether to spend another run

Start with what could change your next action. Look at saved failures and
try a replay. If the question is whether the agent follows an instruction,
use a [bounded probe](templates/exploration-plan.md) before buying a score
comparison. No manifest or noise study is needed for that question.

Suppose delivery requires four successes in five public episodes. The first
two were misses. Is a third call worth buying for this decision?

```
aek screen --total 5 --required 4 --completed 2 --successes 0
```

The best possible count is three. If you predeclared this stop, skip optional
attempts and keep any required controls. An exploratory count can never pass
a sealed phase. A promising candidate starts qualification with fresh evidence.

## Try it in five minutes

You need Python 3.10 or newer and Git. To use the kit, run
`python -m pip install agent-experiment-kit`. To follow the quickstart, take a
clone, which has the examples, and run these steps in a virtual environment.

```
git clone https://github.com/raydeStar/agent-experiment-kit
cd agent-experiment-kit
python -m pip install -e .
aek --version
python examples/quickstart/run.py
python examples/quickstart/run.py --true-gain 0.02
```

The [quickstart](examples/quickstart/README.md) takes one synthetic experiment
from a noise measurement to a verdict in a few seconds:

```
3. Plan: can a test of this size pass the rule?
   smallest gain that reliably passes all phases: 0.215; predicted gain 0.25 passes all phases about 95% of the time
6. Run the gated phases in order, stopping at the first that fails
   development   delta +0.235, lower bound +0.155, passed
   exact-repeat  delta +0.245, lower bound +0.170, passed
   validation    delta +0.250, lower bound +0.175, passed
Verdict: benchmark-qualified
```

The first command returns `Verdict: benchmark-qualified`. The second returns `Verdict: rejected`: the smaller synthetic gain misses the gate, and the example removes the candidate code. Both records can print `PASS` because the evidence is internally consistent.

To run model workloads and collect observations, see [Local Benchmark Runner](https://github.com/raydeStar/local-benchmark-runner-public).

## How qualification runs

| Step | Command | What happens |
|---|---|---|
| 1. Measure the noise | `aek noise` | Run the unchanged baseline against itself and see how far identical runs disagree. |
| 2. Plan the test | `aek plan` | Check that a test of your size can pass at the gain you predict. |
| 3. Seal the plan | `aek init` | Write a manifest with the hypothesis, metric, minimum delta and sample size, and commit it before any result. |
| 4. Run and record | your runner, then `aek record` | Save per-item results for the baseline and the candidate, phase by phase. |
| 5. Compare | `aek compare --id ID --require-pass PHASE` | Check the paired bound and stop automation if a phase is missing or failed. |
| 6. Decide | `aek finalize` | Write a verdict, which is refused unless the evidence supports it. |
| 7. Enforce | `aek validate` | In CI, block a protected change that lacks an accepted experiment. |

The [experiment lifecycle](docs/EXPERIMENT_LIFECYCLE.md) walks through every
step with its commands, files and rules. Terms are defined in the
[glossary](docs/GLOSSARY.md).

## What the gate checks

- **The plan came first.** The manifest carries a digest of everything declared
  in it. A changed declaration fails. With `--git-provenance`, the manifest
  must be committed before any result, and results after the code they measure.
- **Evidence is what it says it is.** Every run names the sealed manifest, the
  frozen configuration and the commit it measured. Artifacts are checked
  against their SHA-256 and may not change after their first commit. Sample
  size, metric value and guardrail state are recomputed from the per-item rows.
- **The comparison is like for like.** Baseline and candidate must cover the
  same items with the same inputs.
- **The gain clears a bound.** A phase passes only when the lower confidence
  bound of the paired difference reaches the minimum delta, at the minimum
  sample size. A point estimate alone is never enough. Small panels can opt in
  to [the holdout rule](docs/SCIENTIFIC_ACCEPTANCE.md#the-holdout-rule), where
  only unseen items carry that burden.
- **It happened twice, then held.** Acceptance needs the development run, an
  exact repeat on the same items at the same commit, and a validation run on a
  disjoint holdout, in that order, plus a product-guardrail run.
- **Claims stay in their lane.** `model-capacity`, `harness-capability` and
  `product-quality` are separate. A gain in one is not a claim about another.
  `benchmark-qualified` and `contract-verified` are different verdicts, so
  deterministic hardening cannot pass as a benchmark gain.
- **Failures are cleaned up and kept.** A rejected candidate fails validation
  while any of its declared runtime code still differs from the baseline. Its
  evidence stays.
- **Protected code needs an accepted experiment.** In CI, a pull request that
  changes a protected path fails unless it contains an accepted experiment
  measured from the current merge base at the candidate commit.

The decision rule is described in
[scientific acceptance](docs/SCIENTIFIC_ACCEPTANCE.md).

## What it does not prove

- It does not run workloads, and it cannot attest that a runner executed the
  command it reports. Timestamps and results are self-reported; the gate checks
  that they are complete, consistent and unedited. Use a controlled CI runner
  where fabricated evidence is a real risk.
- It does not hide holdout answers or sandbox candidate code.
- It does not decide whether your metric is meaningful. Alas, wizardry can seal
  a manifest; it cannot make a bad metric wise.
- An acceptance means the evidence supports one predeclared claim under one
  predeclared rule. It is not proof that a hypothesis is true.

See the [security policy](SECURITY.md) for the trust boundary.

## Use it in your repository

Add the composite action to a pull-request workflow and list the paths that
may not change without an accepted experiment.
[Repository integration](docs/REPOSITORY_INTEGRATION.md) has the workflow, the
policy file and the commit order the provenance check expects.

```
aek --repository-root . validate --git-provenance
```

If commands are missing, compare `aek --version` with
`python -m agent_experiment_kit --version` in the active environment.
Check `Get-Command aek` on Windows or `command -v aek` on Unix.
An editable install may still refer to a different checkout.

Every command has `--help`. `scripts/*.py` wrap the same commands for
environments where the `aek` entry point is not on the path; they need the
package to be importable.

## Check a frozen file on its own

An evaluator with its own evidence format can call
`agent_experiment_kit.provenance.verify_frozen_file(repository, path, after_commit=...)`.
Give it the Git worktree root and a file path relative to that root or absolute.
It checks the file at HEAD and on disk against the bytes at its first committed
addition. An optional full prior commit SHA requires the addition to come strictly
after that commit.

Keep the returned path, first commit, blob ID and SHA-256 outside the file.
Use complete history and preserve exact bytes with a rule like `packet/** -text`
in `.gitattributes`. This check establishes local content and ancestry only.
Publication, execution times and statistical acceptance need separate evidence.

## For coding agents

The kit ships guidance for AI coding agents as well as the CLI:

- [`skills/evidence-first-experiments/SKILL.md`](skills/evidence-first-experiments/SKILL.md):
  the procedure an agent follows to plan, run and judge an experiment.
- [`agents/experiment-judge.md`](agents/experiment-judge.md): a read-only
  reviewer that checks one experiment's evidence independently of its builder.
- Plugin manifests for Claude Code and Codex.

The skill and agent use the layout of [ECC](https://github.com/affaan-m/ECC),
an open-source collection of skills, agents and hooks for coding-agent
harnesses, so the two install side by side.
[Using the kit with ECC](docs/USING_WITH_ECC.md) says who does what.

## Documentation

| Document | Read it for |
|---|---|
| [Principles](PRINCIPLES.md) | The seven ideas, in plain language |
| [Quickstart](examples/quickstart/README.md) | One synthetic experiment, start to verdict |
| [Experiment lifecycle](docs/EXPERIMENT_LIFECYCLE.md) | Every step, file and rule |
| [Where each rule comes from](docs/METHODS.md) | The evidence for the method, and its limits |
| [Planning](docs/PLANNING.md) | Noise measurement, whether a test can pass, and choosing when none can |
| [Project checkpoint](docs/PROJECT_CHECKPOINT.md) | Ceiling, hit rate and when to stop |
| [Scientific acceptance](docs/SCIENTIFIC_ACCEPTANCE.md) | The decision rule |
| [Repository integration](docs/REPOSITORY_INTEGRATION.md) | CI setup |
| [Using the kit with ECC](docs/USING_WITH_ECC.md) | Working beside a general harness toolkit |
| [Case study](docs/CASE_STUDY_NOISY_INSTRUMENT.md) | The project that prompted the planning steps |
| [Proxy case study](docs/CASE_STUDY_PROXY_CALIBRATION.md) | A fast proxy that missed a known gain, and the calibration step it prompted |
| [Glossary](docs/GLOSSARY.md) | Every term used here |

Schemas: [manifest](schemas/experiment-manifest-v2.schema.json),
[manifest for the holdout rule](schemas/experiment-manifest-v3.schema.json),
[run file](schemas/run-result-v2.schema.json),
[observations](schemas/observations-v1.schema.json).

## Status and versioning

The kit is pre-1.0. It follows semantic versioning, and until 1.0 a minor
version may change behavior; the [changelog](CHANGELOG.md) says when. Schemas
carry their own version in the file name, and a change that existing evidence
would fail is a new schema version.

Python 3.10 to 3.13 are tested on Linux and Windows.

## Contributing, security, license

- [Contributing](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md).
- Report vulnerabilities privately, as described in [SECURITY.md](SECURITY.md).
- [AGENTS.md](AGENTS.md) lists what must not weaken when changing the gate.
- MIT licensed; see [LICENSE](LICENSE).

[From Emberworks](https://github.com/raydeStar)
