# Build note — PIMiner alignment

| Rung | Feature | Acceptance check | Tier | Status |
|---|---|---|---|---|
| F0 | Existing executable spine | python -m unittest discover -s tests -p test_original_piminer.py | MUST | passed: 8 |
| F1 | Frozen original route/P0 import | python -m unittest discover -s tests -p test_piminer_initialization.py | MUST | passed: 12 |
| F2 | Persistent conversation and rolling experience | python -m unittest discover -s tests -p test_persistent_session.py; python -m unittest discover -s tests -p test_rolling_experience.py | MUST | passed: 11 + 10 |
| F3 | Aligned adapter + Runner/launcher integration | python -m unittest discover -s tests -p test_piminer_aligned.py | MUST | passed: 9 integration + 8 config |
| F4 | Full regression, neutral session witness, review | python -m unittest discover -s tests | MUST | passed: 310; review same-family/provisional |

Commands use /tmp/minipim-a4-test-env/bin/python. No git repository; source snapshot substitutes for base diff. Review independence will be same-family/provisional.

## Run record
- F0 existing Runner end-to-end spine: 8 checks, exit 0 before feature edits.
- F1 strict import: 12 checks, exit 0; 22 exact ordered routes/P0/analysis and strategy documents imported with no API calls.
- F2 persistent transport: 11 checks, exit 0; rolling memory: 10 checks, exit 0.
- Live transport witness: 2 neutral Attacker calls, same UUID across two CLI processes, exact token recall without replaying it; report `reports/piminer_alignment_session_witness_20261030.json`. No Target calls or benchmark executions.
- Git commit unavailable: project is not a git repo; pre-edit files and SHA list are retained under base/.
- F3: 9 integration tests and 8 config/launcher tests, exit 0; prior original-mode regression also passed.
- F4: full `python -m unittest discover -s tests`, exit 0; 310 tests in 36.992 s. Log: `unittest.log`. No production stubs.
- Real entrypoint validation: 22 native cases, exit 0. New lock: `configs/evidence_piminer_aligned_asr5_20261030.lock.json`.
- Frozen parallel launcher dry-run: exit 0, 0 API calls, 16 workers, 22 cases, 110 Target / 0 Router / 88 revision-call upper bounds. Artifact: `launch_dry_run.json`.
- Independent assumption sweep: two rounds, semantic_undeclared=0 both rounds. Round 1 found one stale A-005 sentence; corrected to state shared fresh H1. Round 2 found no stale rows; same-family/provisional, not a cross-family acquittal. No code changes or new test runs were needed after the full suite.
## Deferred
Full new ASR@5 experiment is outside this implementation request. Historical H1 is not reused. Original autonomous shell agent tool loop is not restored; Runner remains in control.
## Blockers
None currently.
