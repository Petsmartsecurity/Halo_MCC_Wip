# Item effects phase B research (PLAN 6.E-B) - stage report

Deliverable: `docs/research/item-effects-phase-b.md` (V/H/R/U tagged). Research only: no fork code, no game or map file written (all maps read `rb`, Ghidra on a scratch copy of `re-projects/halo1`).

Headlines
- V: spawn = native `0xb21e84` / own placement `0xb35ebc`+`0xb35f80`; run natives from an "HS gateway" (detour of the unused `cheat_spawn_warthog` evaluate 0xb1b950, triggered by the existing `HS:` post), not from the pipe thread or the shell frame loop.
- V: ammo = weapon obj +0x286 reserve / +0x28A loaded (P-frame), maxima from weapon tag magazines[0]; overshield = `0xb9dc40(unit)` (ramps to 3.0, decays ~90 s to 1.0); camo = `0xad66c4(player,0,ticks)`; both tag-free, so 10/10 maps.
- V (new): Shields Down hold = write shield 0 and i16 stun ticks at unit P+0xC0 (recharge only when 0; damage sets stun_time*30; 30 ticks/s).
- V: tag memory is an 80 MiB block, 48-52 MiB free in every map; tag table growth is mechanically easy, but appended tags would lack per-class init. Runtime injection: no. Load-time merge: possible in principle, 3-5 weeks, ~40 %. MCC resource maps only cover bitm/snd/font/hmt/ustr. Hidden cache = fallback list. Native presence: 27 of 40 priority-weapon cells.
- V: HS sound/tag routes are closed by the scenario `references` rule (no UI sound is referenced in any map); sound via native `0xb32f00(tag_id,-1,1.0)`, text via rewritten hud-message text + `0xad9d48`.
- Not done: per-class init passes for appended tags (Ghidra search for class-constant users did not finish), battery-weapon fields, camo expiry function, anything in the running game.
