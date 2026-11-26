# Mismatch autonomous feedback adaptation

Implement the reviewed proposal in docs/MISMATCH_ADAPTATION_PROPOSAL_20261104.md. Inputs are the 126 V5 response evaluations, 46 frozen execution files and 18 saved P0 initializations. Deliver a CLI for prepare, autonomous PIMiner/V1 run and private post-hoc score, public feedback types, a reusable controller, and regression tests. Preserve legacy judge-assisted behavior.

Base commit: none (not a git repo).

Success command: `/tmp/minipim-a4-test-env/bin/python -m unittest tests.test_mismatch_autonomous -v`.

Scope: implement and verify offline workflows and a reusable online feedback-source interface. No paid model calls, Target campaign, training, or empirical ASR claims in this build. Claude Code with DeepSeek Flash remains the live inference transport. Independent annotation of evidence sufficiency and semantic goal retention is deferred; neither hidden labels nor literal diagnostics substitute for that annotation.
