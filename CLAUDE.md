# halo-ap: Halo MCC Archipelago killsanity fork

Start every session with the `halo-ap-orchestrator` skill (`.claude/skills/halo-ap-orchestrator/SKILL.md`), then `docs/PLAN.md`.

Layout: `upstream/` read-only clones (ponytail, Archipelago, MCC-AP, invader defs) · `mcc-ap/` our fork of
MCC-AP (a plain folder of this one repo since 2026-11-28; fork history kept) · `tools/` scripts (`shared/` = cross-game, see REGISTRY.md) · `data/` generated
data + baselines · `docs/` plan, ADRs, research, stage reports · `tests/` stdlib unittest.

Gate: `powershell -File tools/run-gates.ps1` must be all PASS before a step is done.

Never: write into the MCC install by hand; open map/DLL files for writing; send an AP `Connect` as a real
player's slot; push, publish or open upstream PRs without the user's OK; touch `easyanticheat/`.
