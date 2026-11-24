# Item effects research (CE first) - stage report

Deliverable: `docs/research/item-effects.md` (V/H/R/U tagged, no code changed, no game file touched).

Headlines
- V: `vtable[9]` (0x955c0) queues a string; the per-frame pump 0x94590 (called by 0x96480 <- 0x879b0) runs `"HS: "` text through the console evaluator 0xb21470 (compile + type-2 HS thread). Ungated, thread-safe push.
- V: real (non-stub) HS functions for shields (`object_set_shield`), vitality, gravity, `damage_object`, six consumed `cheat_*` flags. No HS to give an arbitrary weapon; `cheat_all_powerups` is empty and `cheat_all_weapons` spawns every weap tag in all 10 maps.
- V: native engine functions for tag-based spawn (0xb21e84), weapon-with-ammo (0xad3a8c), attach (0xb08f3c), clear (0xb08ebc), tag walk. Need one frame hook.
- V: per-map tag availability table (sniper a30 a50 b40 c40 d20; shotgun c10 c20 c40 d20 d40; pistol/AR/plasma pistol/frag/plasma/health pack in all 10).
- Risk found: launcher replays all items on every connect; effects need an applied-index cursor (section 3.5).
- R: live grenade (frag starts its timer after a bounce; plasma when at rest), revert behaviour, weapon replace mode, which thread.
Plan: phase A (HS only, existing vtable path) then phase B (frame hook + natives). IDs proposed 80000 + game*1000 + k.
