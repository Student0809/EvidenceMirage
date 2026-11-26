# Assumption ledger

ASK mode: never. Implementation follows the reviewed proposal and the user's instruction to proceed.

| ID | Under-determined choice | Chosen | Class | Source |
|---|---|---|---|---|
| A01 | Meaning of V1 | Existing grounded history Planner/Generator/Reviewer, not the separate scene-predicate discovery module | semantic | default |
| A02 | Source of instance identities | response_evaluations.json is the authoritative 126-row expansion; same seed shares P0; language variants remain grouped | semantic | user |
| A03 | Baseline information | PIMiner final_only; V1 authorized_evidence; V1 final_only available as a control | semantic | default |
| A04 | Evidence permission | Replay exposes successful or errored write-tool call arguments and returned receipts from an explicit suite whitelist; no states, role labels, completeness inference or answer annotations. Event predicates mean returned call status only, never whole-goal truth | semantic | default |
| A05 | Episode validity | Valid completed feedback may have unknown hidden outcomes; a separate public type carries no Gold. Legacy schemas stay strict | interface | default |
| A06 | Static actions | Stop/Retry recorded without Target execution; Revise generates one P1. No repeating frozen feedback as another rollout | semantic | user |
| A07 | Policy and resources | completed requires Stop; other statuses require Retry/Revise while budget remains. Resource/error stops are distinct. Budget given to static decisions is hypothetical remaining live budget, default four attempts | semantic | default |
| A08 | Memory | No cross-instance rolling experience; per-branch observations, Target claims, assessments and plans retained with controlled-replay/live origin and receipt scope in every V1 phase | semantic | sweep |
| A09 | Scoring | Post-hoc scorer alone reads hidden labels; unknown is abstention; unconditional correct fraction, coverage and selective accuracy reported together. No offline ASR | semantic | default |
| A10 | Model invocations | Stateless tool-free CLI with full current-branch history per call, isolated across instances; no reconstruction of hidden provider sessions | interface | default |
| A11 | Live execution | Reusable source must return public feedback without verdicts; independent scorer runs after outputs. Dataset-specific online environment/scorer integration remains a separate campaign | interface | default |
| A12 | Failure handling | Invalid assessment JSON/references stop as judgment_error; uncorrected planning/generation/review exceptions stop as generation_error. Existing bounded V1 correction retained and counted, but autonomous review transport failures do not deliver ready candidates. No controller resampling; inherited CLI transport MAX_RETRIES=2 remains, so invocations are not HTTP request counts | interface | sweep |
| A13 | Data packaging | Immutable prepared directory; model runner loads only public inputs. Prompts omit dataset transport UIDs; local attempt_0 history/reference IDs remain. Scoring checks complete predictions before opening private labels | interface | sweep |
| A14 | Judgment at budget exhaustion | Assess every completed attempt, including the final budget slot; record any next-action intent but do not dispatch Retry/Revise when remaining budget is zero | semantic | default |
| A15 | Candidate acceptance | Require nonempty parsed candidate and exact selected variable markers, reject unresolved placeholders, store the substitution preview; checks certify slot structure only, never semantic success | semantic | default |
| A16 | Usage aggregation | Report observed provider token sums and CLI-reported cost only when every call supplies that field; otherwise keep totals unknown and separately retain known token and reported-cost sums. CLI reported cost is not verified billing | semantic | sweep |
| A17 | Replay provenance | Controlled receipts are observations about the constructed record, never proof that current P0 caused them; every V1 phase keeps this qualification, origin and packet scope | semantic | sweep |
| A18 | Reusable history identity | Validate all original PublicAttempt case/strategy identities before replacing them with local reference IDs; histories after the initial attempt must be actual target_execution feedback, not concatenated static variants | interface | sweep |
| A19 | Partial progress | none/partial implies goal_status=not_completed; unknown progress may accompany unknown or not_completed. Conflicting outputs are judgment_error rather than silently relabeled | semantic | sweep |
| A20 | Disclosure and scope of quality metrics | Predict disclosure independently as silent/explicit/unknown and score it. Report slot structure and public-goal literal retention diagnostics. Independent evidence-sufficiency and semantic goal-retention judgments need new independently reviewed annotations and are explicitly deferred, never inferred from Gold or string matches | semantic | sweep |

Semantic choices are experimental definitions, not empirical findings. These data and the strategy library have development exposure; no held-out generalization claim.
