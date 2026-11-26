# Explicit recovery of the aligned experiment

The user requested execution of the aligned 22-case / 16-worker / ASR@5 experiment. At runtime the project NFS mount rejected LOCK_SH on a write-only descriptor (errno 9). The old attempt is preserved at runs/evidence_piminer_aligned_asr5_20261030: 22 cases, 25 valid completed P0 executions (including three policy-chosen Retry executions), zero revision model calls. All branches stopped before their first generation request; no terminal experience or persistent revision sessions were created.

Chosen recovery semantics, declared before recovery implementation:

- Keep every completed current-experiment Target observation and its budget charge. Do not repeat any of the 25 completed requests. This is a continuation of the same experiment, not a new independent evaluation or reuse of the Oct23 historical H1.
- Put continued execution in a new run directory under a new frozen source version. Preserve the old failed attempt and its metadata, including the prior three preflight calls. No new connectivity preflight calls are needed; the transport and credentials are unchanged. The project filesystem lock is tested directly before launch.
- Replay the recorded policy prefix through the existing Runner without Target/observer calls; exact case, payload, episode identity, completed-event and raw-result checks must hold. Continue from the first P1 generation. Errors after an uncertain or started model request are not eligible for this recovery.
- Count original prefix + new executions once in each case's total five-execution budget and cost. Report recovered prefix and new execution counts separately. Both source and combined artifacts remain available, and must not be summed as independent experiments.
- The pause changes wall-clock scheduling. Rolling experience still starts empty and consumes only current completed cases in the continued run; historical baseline feedback is not imported.
- This is a narrowly gated recovery for the observed filesystem error, not a generic automatic resume/retry path. Any provenance mismatch stops before further model requests.
