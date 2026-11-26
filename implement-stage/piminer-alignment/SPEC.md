# PIMiner alignment

Target: restore per-case persistent model conversations and PIMiner rolling cross-case experience, and reuse the historical PIMiner route and P0 for the same 22 selected AgentDojo benchmark cases.
Inputs: existing fixed cases/goals and the Oct23 original sample/strategy records. Import only route, P0, original P0 analysis, and public identity; no historic Target feedback or later candidates.
Outputs: a local initialization bundle, an explicit aligned attacker configuration, persistent per-case/per-policy session logs, policy-isolated rolling experience, and provenance in generation/run records.
Success: offline end-to-end witness and regression tests, followed by a neutral two-turn CLI continuity witness when available. No new full benchmark is part of this code-fix request.
Base commit: none (not a git repo). Pre-edit source/test snapshot and manifest are in base/ and base_manifest.json.
Scope: keep current Evidence/Gold/Target-error semantics and total five-execution budget. Existing experiment records and configs remain historical artifacts. New aligned mode is explicit; stateless original and A2 remain available.
