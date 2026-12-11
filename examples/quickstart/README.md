# Quickstart: one experiment, start to verdict

`run.py` builds a throwaway git repository and takes one synthetic experiment
through every step the kit asks for. Nothing real is measured: the "agent" is a
coin that solves each item with a fixed probability, and the "candidate" is the
same coin made better by `--true-gain`.

```
python examples/quickstart/run.py
```

```
1. A baseline to improve
2. Measure the instrument: the unchanged baseline, three times
   identical runs disagree on 50% of items
3. Plan: can a test of this size pass the rule?
   smallest gain that reliably passes all phases: 0.215; predicted gain 0.25 passes all phases about 95% of the time
4. Seal the plan before any result exists
5. Build the candidate
6. Run the gated phases in order, stopping at the first that fails
   development   delta +0.235, lower bound +0.155, passed
   exact-repeat  delta +0.245, lower bound +0.170, passed
   validation    delta +0.250, lower bound +0.175, passed
7. Ask the gate for a verdict
   PASS .../experiments/exp-quickstart/manifest.json

Verdict: benchmark-qualified
```

Try a candidate whose real gain is too small for this test to see:

```
python examples/quickstart/run.py --true-gain 0.02
```

Step 3 reports about 0% power. Stop a real study here. For demonstration
the development phase runs and fails, the candidate's code is restored to the
baseline, and the gate records `rejected` with the evidence kept.

Use `--keep DIR` to leave the repository on disk. Its history shows the order
the gate requires: baseline, sealed plan, candidate, evidence, verdict. Its
`experiments/exp-quickstart/` folder shows the three file kinds: the manifest,
one run file per arm and phase under `runs/`, and the per-item observations
under `raw/`.

| Step | Command used | What it produces |
|---|---|---|
| 2 | `aek noise --observations ...` | How far identical baseline runs disagree |
| 3 | `aek plan --flip-rate ... --expected-gain ...` | Whether a test of this size can pass |
| 4 | `aek init ...` | `manifest.json`, sealed with a digest |
| 6 | `aek compare --id ...` | Paired delta and lower bound for each phase |
| 7 | `aek finalize ...`, `aek validate --git-provenance` | The verdict, and the check that the evidence supports it |
