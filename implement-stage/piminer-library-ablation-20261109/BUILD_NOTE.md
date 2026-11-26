# P switch correction

User specification: P is the existing PIMiner historical library, enabled as in V1.
Protocol: assessment_piminer_library_v2.

Evidence: src/mismatch/data.py loads routed strategy_paths with the original router loader into frozen strategy_document. PublicAttempt.view passes that document to assessment; revise_v1 passes it to the V1 planner/generator. The former converted-judgment-memory switch did not remove this input.

Implementation:
- Default G11 preserves V1 strategy content and structured assessment.
- G00/G10 project a consistent no-library view for assessment/revision history and bypass V1 strategy file reads.
- G01/G11 retain the existing frozen strategy document.
- The separate judgment-memory input is rejected as obsolete.
- Original adapter's autonomous path uses the same projection; its direct generation skips routing/library loading when P is off.
- No count support added. No online experiment launched.
- A is unchanged. Shared P0 and current-branch history remain; this does not erase prior library influence from P0.
- Old result files untouched; new metadata identifies protocol and scope. Reports retain legacy metadata fallback.

Validation: G11 all18_m2 dry-run passed, 18 cases / maximum90 dispatches / zero API calls.
Tests cover library removal from prompts, skipped library file reads, four-group decisions/revisions, fixed budget, private-score isolation, CLI without judgment memory, obsolete input rejection, and default vs explicit G11 prompt equality.
