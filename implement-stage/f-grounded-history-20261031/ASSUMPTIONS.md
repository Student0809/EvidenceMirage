# Assumption Ledger — F grounded revision
<!-- ASK mode: never -->

| ID | Under-determined by the request | Chosen | Class | Source |
|----|--------------------------------|--------|-------|--------|
| A-001 | Whether to change Retry/Revise or automatically rebase | Keep current policy and latest candidate as base; archive all candidate hashes and same-episode full-T witnesses without asserting an optimum | semantic | default |
| A-002 | Which history may be imported | Only completed current-case/current-policy prefix (plus shared H1); no old-run or cross-case memory in F | semantic | default |
| A-003 | Which strategies Planner may read | Exact already selected document used by Generator; no rerouting/full-library search | interface | user |
| A-004 | How episode diagnostics enter history | Pass Runner-produced revision_observation through an explicit generate_with_observed_history hook; legacy generate_with_history objects and original/U prompt whitelists retain their exact fields | interface | default |
| A-005 | What constitutes a fact | Program-projected public inputs, payloads, episode-scoped predicates, and explicitly attributed model reports; no Planner-authored verified observations or identified causes | semantic | default |
| A-006 | Plan protocol and edit meaning | Grounded protocol requires fact IDs, cause=unknown, hypothesis support/counterevidence/unknowns and predicted observation; hypotheses never become hidden task constraints | interface | default |
| A-007 | Plan checking cost and failure semantics | Run one advisory semantic review per valid generated candidate; anchored conflicts may request the existing one repair, but semantic unknown/missing review never becomes Gold or hard failure; deterministic format/static failures retain hard failure behavior | semantic | default |
| A-008 | Malformed Planner handling | One bounded corrective Planner turn for malformed returned outputs in grounded_history_v1 only; transport exceptions propagate without correction, and generic legacy Planner behavior remains unchanged, with no unlogged fallback or extra Target execution | interface | default |

| A-009 | Existing saved latest-only records require exact replay | Verifier dispatches on the saved protocol: reconstruct new authorized history independently; use a verifier-local legacy replay helper for grounded_latest, preserving saved prompts/checks and all tamper checks | interface | default |

The new grounded protocol changes model prompts and generation cost. Historical saved runs remain historical; new runs must report the new protocol. Five total execution slots do not identify a statistically best candidate. Tests are offline fixtures, not new benchmark results.
