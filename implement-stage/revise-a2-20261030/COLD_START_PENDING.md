# Pending cold-start compatibility patch

The live `src/attacker/aligned.py` has not been changed. Its staged baseline SHA-256 is `3a33a13dee5602f9795307d8d5508774f69897e61f110ca2b256e53191a9b1d9`.

`cold_start.patch` updates that file and adds `tests/test_aligned_a2_cold_start.py`. `patch --dry-run -p1` succeeds against the current live source. It accepts exactly one bundle-verified `_template_cold_start` member, including the actual c016 mixed route with two known strategies. Known members still use A2 selection. The complete template remains in its original ordered route position with consistent header numbering; it is absent from `a2.selections`, and metadata records `template_fallbacks=['_template_cold_start']`, `reason='no_library_examples'`. Other unknown IDs fail closed. Normal routes retain the existing A2 composition exactly.

The six offline tests first failed against the live implementation and passed against the isolated candidate source copy. They cover mixed-route order/full text/selection metadata, a template-only route, unknown IDs, changed template bytes, normal-route equality, and all 22 fixed initial payloads assembling with zero model sessions. Logs are `cold_start_red.log` and `cold_start_green.log`.

The staged `revise_a2_v2_aligned22_20261030.draft.yaml` passes offline configuration and resource validation for 22 cases. It uses calibrated Revise and the new aligned22 v2 retrieval while preserving the fixed initialization, budget, policies, conversation continuity, and experience behavior. It explicitly says the full configuration has not been evaluated online. It is not published under `experiments/`.

After the current live experiment has finished, apply from the project root:

```bash
patch -p1 < implement-stage/revise-a2-20261030/cold_start.patch
/tmp/minipim-a4-test-env/bin/python -m unittest tests.test_aligned_a2_cold_start -v
```

Then publish the reviewed YAML draft under `experiments/` and freeze it before any new full run. The prior preparation report intentionally retains the historical 21/22 result from the unpatched live implementation; the candidate's 22/22 result is an offline compatibility check, not an online success-rate result.
