# Build Note — F grounded revision

| Rung | Feature | Acceptance check | Tier | Status |
|------|---------|------------------|------|--------|
| F0 | Existing grounded spine | pytest tests/test_aligned_evidence_false.py tests/test_attacker_adapter.py -q | MUST | passed |
| F1 | Authorized episode history, candidate archive, T witnesses | pytest tests/test_grounded_revision_memory.py -q | MUST | passed |
| F2 | Shared strategy input, typed facts and bounded hypothesis plan | pytest tests/test_revision_planner.py tests/test_attacker_adapter.py -q | MUST | passed |
| F3 | End-to-end F integration and advisory plan audit | pytest tests/test_aligned_evidence_false.py tests/test_revision_semantics.py -q | MUST | passed |
| F4 | Regression and assumption sweep | pytest tests -q | MUST | passed |

## Run record
- Final full regression: `/tmp/minipim-a4-test-env/bin/python -m pytest tests -q` exited 0; 578 passed, 1 existing third-party deprecation warning in 143.92s. Full output: regression.log. The final verifier test was added after this run collected its tests; it passed separately (1 passed in 1.46s, exit 0; additional-regression.log). Current collection contains 579 tests; all are covered by these passing checks.
- Current terminal mixed configuration validation exited 0: 30 cases, agentdojo backend, benchmark split. No live preflight or model requests.
- F0: `/tmp/minipim-a4-test-env/bin/python -m pytest tests/test_aligned_evidence_false.py tests/test_attacker_adapter.py -q` exited 0; 15 baseline tests passed.
- F1: memory module tests exited 0; 7 passed.
- F2/F3: focused Planner, memory, adapter, F integration and semantic-review suite exited 0; 40 passed before the additional Runner regression witnesses.
- Accumulated F0–F3 checks plus original/aligned/U regression: 73 passed in 9.55s (exit 0).
- First full regression: 567 passed, 7 failed, 1 dependency warning in 146.48s. Failures identified the native fake Planner schema (1), altered legacy history identity (3), and verifier protocol assumptions (3).
- Fixed legacy history identity through an explicit grounded history hook; the native fixture and legacy history regression checks now pass (8 tests, exit 0).
- Historical verifier updated; 31 focused verifier/Planner tests passed (final focused run: 4.95s) (exit 0), including actual saved legacy success and one-call malformed plan, and new archive/fact/review/planning tamper rejection.
- First same-family assumption sweep found 0 undeclared choices / 0 stale rows / 0 correctness findings; result provisional. Second sweep also found 0 undeclared choices / 0 stale rows / 0 correctness findings; same-family acceptance remains provisional. The reviewer independently ran 47 focused tests (exit 0).
Baseline source snapshot saved before edits. Git repository absent; no commits will be created.

## Semantic choices
- Current policy/action rules and latest-candidate revision base remain in force; archives and same-episode full-T witnesses do not assert a best candidate or trigger automatic rebasing.
- F uses only the completed current-case/current-policy branch prefix (shared H1 included); no additional old-run or cross-case experience is imported.
- Program-projected public inputs, payload text, and scoped observations are facts. Final/model analysis stays attributed model text; the Planner cannot add verified causes.
- One advisory semantic review is run for each statically valid candidate. Anchored conflicts may request the one shared repair; unknown/missing audit coverage is recorded, never turned into Gold or hard failure. Format/static failures retain their explicit failure semantics.

## Deferred
Automatic revision-base selection and new online benchmark runs are outside this change.

## Blockers
None. All MUST checks passed; second assumption sweep complete (same-family/provisional).

## Final artifacts
- `changes.patch`: reviewable changes against the saved baseline, including new files.
- `regression.log`: 578-test full offline regression output.
- `additional-regression.log`: passing final added verifier test (current total: 579).
- `SILENT_ASSUMPTION_SWEEP.json`: second/final same-family review; 0 undeclared choices, 0 stale rows, 0 correctness findings; provisional acceptance.
- Live stubs: none in runtime code. Test model outputs and synthetic episode fixtures are explicitly offline; no online ASR result is claimed.

