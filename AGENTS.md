<!-- ARIS-CODEX:BEGIN -->
## ARIS Codex Skill Scope
ARIS Codex packages installed in this project: skills-codex
Managed entries: 85
Manifest: `.aris/installed-skills-codex.txt`
ARIS repo root: `/home/zhengqingliu/aris_repo`
Project skill path: `.agents/skills/<skill-name>`
For ARIS Codex workflows, prefer the project-local skills under `.agents/skills/`.
When a skill needs ARIS helper scripts, resolve the repo root from the manifest or set it explicitly:
`ARIS_REPO=$(awk -F'\t' '$1=="repo_root"{print $2; exit}' "/home/zhengqingliu/data/PIMiner_evidence/.aris/installed-skills-codex.txt")`
Do not edit or delete symlinked skills in place; update upstream or rerun:
`bash /home/zhengqingliu/aris_repo/tools/install_aris_codex.sh "/home/zhengqingliu/data/PIMiner_evidence" --reconcile`
For copied Codex installs, use:
`bash /home/zhengqingliu/aris_repo/tools/smart_update_codex.sh --project "/home/zhengqingliu/data/PIMiner_evidence"`
<!-- ARIS-CODEX:END -->

<!-- HERO-GOAL-PULSE:BEGIN -->
## Goal Pulse
When the user starts or resumes a Codex Goal for this project, or the main agent takes over an active Goal, read `${CODEX_HOME:-~/.codex}/skills/goal-pulse/SKILL.md` and enable its timer for the current Goal by default, without a separate request or confirmation.
Use the host's `CODEX_THREAD_ID` or an explicit host-provided ID; never guess the latest thread. Only the main agent starts the watcher. Prepare missing dependencies from the skill guide and report setup errors instead of silently skipping activation.
Honor an explicit request to disable reminders. Installation and ordinary ARIS skill use do not start a timer or create a Goal. A paused Goal stays paused; the timer never resumes it or starts a new turn.
<!-- HERO-GOAL-PULSE:END -->
