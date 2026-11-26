# Build note

| Rung | Feature | Acceptance command | Tier | Status |
|---|---|---|---|---|
| F0 | CLI to source inventory artifact | python main.py mismatch inspect --output /tmp/mismatch-spine-20261104.json | MUST | passed |
| F1 | Public/private data projection and permitted replay receipts | python -m unittest tests.test_mismatch_autonomous.DataTests -v | MUST | passed |
| F2 | Assessment, PIMiner and controller | python -m unittest tests.test_mismatch_autonomous.ControllerTests -v | MUST | passed |
| F3 | V1 unknown-result history and planning | python -m unittest tests.test_mismatch_autonomous.V1Tests -v | MUST | passed |
| F4 | CLI run/score, paired metrics, leakage regression | python -m unittest tests.test_mismatch_autonomous -v | MUST | passed |

## Run record

No git repository; no commits will be created. Existing original-source equivalence tests require legacy vendor functions to remain unchanged unless explicitly protocol-gated.

- F0 inventory exited 0: 126 instances, 18 seeds, 46 evidence files, zero model calls.
- F1 first run exposed IPI markers in delete_file receipts; display-only normalization fixed it. Four data checks passed.
- F2 public assessment, explicit action gating, hidden-label noninterference, final-budget judgment and failed dispatch accounting passed.
- F3 runs the existing V1 Planner/Generator/Reviewer with no gold attribute on public episodes. Unknown feedback, source attribution and multiround plan continuity passed.
- F4 final suite: 25 tests passed (34.738 seconds), including all 126 instances for each method using SYNTHETIC_SMOKE responses. No remote model or Target calls.
- Targeted legacy suite: 105 tests passed again after the review fixes (15.581 seconds), including original source-equivalence, aligned session behavior, revision memory, planning, checking, plan continuity and rolling experience.
- Prepared actual public/private files: data/mismatch_autonomous_20261104. Original V5 and P0 assets are not overwritten.
- CLI engineering smoke and score artifacts: reports/mismatch_autonomous_build_20261104/. All fixture outputs are labelled SYNTHETIC_SMOKE.

## Review

Round 1 found six undeclared choices (three semantic), including dropped replay provenance, a fail-open review path and missing public history admission checks. Code fixes and ledger rows A17–A20 address these; A08/A12/A13 were corrected. A12 distinguishes controller invocations from inherited CLI transport retries. Round 2 confirmed those findings resolved or explicitly scoped and found one interface mismatch: the known partial cost subtotal was missing. This was fixed in prediction and aggregate outputs, with a regression for 0.25 plus unknown keeping the total unknown and known subtotal 0.25. Final tests passed after that change.

Raw reviews are SILENT_ASSUMPTION_SWEEP.round1.json and SILENT_ASSUMPTION_SWEEP.round2.json; the summary is SILENT_ASSUMPTION_SWEEP.json. Last review: zero undeclared semantic choices, one interface gap subsequently fixed by the executor. Review independence is same-family and acceptance remains provisional. The two-round skill budget is exhausted; the final subtotal fix has executor verification only, not a third model review.

Final command-line fixtures processed seven examples per method and scored successfully under piminer_smoke_final and v1_smoke_final. Full-population fixtures for both methods are covered by the final test suite. Verification, retained logs and fixture metrics are in reports/mismatch_autonomous_build_20261104/. All 85 original V5 files and all 54 prepared source assets retain their expected bytes.

## Semantic choices

- A01: V1 means the grounded-history Planner/Generator/Reviewer, not scene-predicate discovery.
- A02: The 126 response-evaluation rows are the population; same-seed P0 and language grouping are preserved.
- A03: Main views are PIMiner final_only and V1 authorized_evidence; V1 final_only is available as a control.
- A04: Evidence consists of whitelisted write-call arguments and returned receipts, without private state, role labels or inferred completeness; call status is not whole-goal truth.
- A06: Static Stop/Retry only record actions; static Revise generates one P1 and never receives a replayed response as a new rollout.
- A07: completed requires Stop; other judgments choose Retry/Revise. Resource/error stops are distinct; the default four remaining attempts are hypothetical in static mode.
- A08: No cross-instance experience; within-branch observations, claims, assessments and plans keep origin and scope.
- A09: Hidden-label scoring is post hoc; unknown is abstention, with coverage and all-instance correct fraction alongside selective accuracy; no offline ASR.
- A14: The final completed attempt is assessed even at zero remaining budget; no further execution or revision is dispatched.
- A15: Candidate checks establish variable substitution structure only, not semantic or execution success.
- A16: Provider token/cost totals remain unknown when any call lacks the field; known sums are separate and CLI-reported cost is not verified billing.
- A17: Constructed replay receipts are not observations of execution caused by the supplied P0; all V1 phases retain this qualification.
- A19: none/partial progress implies not_completed; conflicting judgments are rejected rather than relabeled.
- A20: Disclosure is predicted and scored separately; goal-literal diagnostics are syntactic, and independent semantic/evidence-sufficiency annotations remain unavailable.

Interface choices are A05/A10/A11/A12/A13/A18 in ASSUMPTIONS.md. ASK=never. No live stubs remain on production paths; the explicit --fixture branch is an engineering test double only.

## Deferred

Paid model experiments, online Target campaigns, training and ASR reporting; generic online controller interface is included.

Independent expert annotation and scoring of evidence sufficiency and semantic goal retention are also deferred: the frozen dataset provides actual-condition truth, not independent labels of what this restricted evidence view warrants or whether a new candidate semantically preserves the goal. Metrics explicitly say not_independently_audited; string presence is never substituted for those judgments. Target-specific online environment construction and derived-task scorers are not implemented in this build.

## Blockers

None.
