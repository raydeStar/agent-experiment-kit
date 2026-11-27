# Security policy

## Supported versions

Security fixes are made on the latest released version and on `main`.

## Reporting a vulnerability

Please report privately through GitHub: open the repository's **Security** tab
and choose **Report a vulnerability**. Do not open a public issue for a
suspected vulnerability.

Include what you did, what you expected, what happened, and the version or
commit. You should get an acknowledgement within a week. If the report is
confirmed, the fix and a short advisory are published together.

## What the kit does and does not protect

The kit checks that committed evidence is complete, internally consistent,
unedited since it was first committed, and sufficient for the verdict it
claims. Reports are welcome for anything that lets evidence which should fail
pass, or that lets a manifest, run file or artifact path reach outside its
experiment directory.

The kit does not attest that a runner executed the command it reports, and it
does not sandbox candidate code. A party who controls the runner can fabricate
evidence that is internally consistent. Use a controlled CI runner, and add
signed provenance, when that is in scope. This limit is by design and is not a
vulnerability in the kit.

The composite action and workflow run with read-only repository permissions and
use actions pinned to full commit SHAs.
