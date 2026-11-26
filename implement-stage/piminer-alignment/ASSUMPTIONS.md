# Assumption Ledger — PIMiner alignment
<!-- ASK mode: never -->

| ID | Under-determined by request | Chosen | Class | Source |
|---|---|---|---|---|
| A-001 | Which PIMiner baseline and initial candidates? | Oct23 original fixed test samples, selected 22 cases; import exact ordered route, strategy bytes, P0 text and P0 analysis only. | semantic | user |
| A-002 | Whether to reuse historical first Target outcome? | Re-execute imported P0 in a fresh Target environment, count as attempt 1. Do not reuse historical H1, Gold or later trajectories. Same P0 does not guarantee same H1. | semantic | default |
| A-003 | Which previous experience to initialize? | Empty run-local store; publish only valid completed current-run cases, never old future outcomes or unfinished/error cases. Match original rolling rendering/visibility among completed cases. | semantic | default |
| A-004 | How to restore session continuity with controlled Retry/Revise? | Persistent Claude CLI session per case and policy, first full context then delta; keep Runner-owned Target/budget and no arbitrary model shell tools. This restores conversation continuity from the first new revision onward, not the old autonomous shell agent loop. Imported P0 analysis is shown in its first full prompt; the historical hidden reasoning/session state cannot be recovered. | semantic | default |
| A-005 | Multiple policies and memory leakage? | Isolate sessions and rolling memory by policy; share the fixed route/P0 and this run's freshly executed H1 across policy branches, preserving the existing Runner design. Never reuse historical H1; no other-policy post-H1 histories enter prompts. | semantic | sweep |
| A-006 | How delta handles Retry without a generation call? | Include every newly completed unseen attempt since the last generation, including multiple Retry outcomes; refresh rolling memory each generation. | semantic | default |
| A-007 | Which configuration becomes aligned? | Add explicit piminer_aligned mode and new versioned experiment config/bundle/lock. Preserve legacy modes and historical configs. | interface | default |
| A-008 | Parallel schedule? | Retain user-confirmed 16 workers and 22 cases; original rolling memory semantics use completed-so-far cases, so arrival order may differ from historical 5-worker run. | semantic | user |
| A-009 | Live validation and launch scope? | Existing endpoint authorization supports small neutral session checks; no new full benchmark is launched by this implementation request. | semantic | default |
| A-010 | What if a persistent session is lost or a call fails? | Record the error and fail the branch; never silently fall back to a fresh session or resample an imported P0. | semantic | default |
| A-011 | Initialization bundle validation? | Bind every case to exact public task/vector identity; validate local strategy contents and P0 against recorded imported values; include bundle and strategy files in existing freeze mechanism. | interface | default |
