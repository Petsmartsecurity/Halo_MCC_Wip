# Shields Down: damage resets the recharge delay (2026-11-25)

Trigger: playtest, 81101 (`object_set_shield 0`) was undone almost at once by shield recharge.

## Tag choice (V, read-only from the 10 campaign maps)
31 `jpt!` tags exist in all 10 maps. Candidates with nonzero damage: assault rifle bullet 10, pistol bullet 25, plasma pistol/rifle bolts 10-20 with stun, melee 40-60 (radius, side effect), grenades 80-120 (area), falling 10..155 (distance scaled), distance 105, flaming death 5000, vehicle collision 1000. `weapons\assault rifle\bullet`: lower 10, upper 10..10, radius 0, aoe core 0, stun 0, side effect none, acceleration 0, flags 0, identical in all 10 maps. Smallest possible and single target. (Its breaking-effect velocities only affect breakable surfaces.)

## damage_object (V code / H)
`damage_object` 0xb19a1c resolves the tag and object, then 0xc58310 -> 0xb9ea28 (the generic damage routine) with the damage range at tag +0x1d4/+0x1d8 (scale 1: exactly 10). H: shield takes it first and body only after it is gone (standard CE; not traced through 0xb9ea28). 10 is 13 % of the player's 75 body points; it kills only a player with no shield and under 13 % health.

## Change
- `effect_table.h` 81101 apply: `(begin (damage_object "weapons\assault rifle\bullet" (list_get (players) 0)) (object_set_shield (list_get (players) 0) 0))`. Id, name, trap flag unchanged.
- `tools/h1/check_effect_commands.py`: string literals (C escapes in the table, quoted names ignored as identifiers), `begin` as a variadic form, `damage_object` allowed only with a tag in `DAMAGE_TAGS` on `(list_get (players) 0)`; new map check (tag is `jpt!` in all 10 maps, <= 10 damage, no radius/aoe/stun/side effect/acceleration). Baseline gained `begin`, `damage_object`. Tests: mutations (other tag, wrong target, arity, empty/unbalanced begin, nested kill) and a map test.

## Still R (needs the game)
- Whether `object_set_shield` after the hit keeps the recharge delay (it may rewrite the shield state/timer).
- Delay length on Normal: cyborg collision model says stun time 6.0 s, recharge time 4.0 s (V values; H that stun time gates the delay after depletion).
- Flinch/screen effect of the hit; that the compile of the quoted tag name works from the `HS:` channel (compile errors print to the game console).
