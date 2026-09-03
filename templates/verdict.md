# Verdict: {{ decision }}

- Experiment: `{{ experiment_id }}`
- Lane: `{{ claim_lane }}`
- Baseline: `{{ baseline_sha }}`
- Manifest digest: `{{ manifest_digest }}`
- Decision time: `{{ decided_at }}`

## Reason

{{ reason }}

## Evidence

Record paired development, exact-repeat, disjoint validation, product guardrail,
resource, and artifact links. State missing evidence plainly. A pleasing story is
not a measurement; the Order has learned this the expensive way.

## Runtime disposition

For rejection, confirm every path in `candidate.runtime_paths` is absent while
the manifest, raw artifacts, and this verdict remain committed.

