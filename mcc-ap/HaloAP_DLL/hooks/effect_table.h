#pragma once
// The tables of effect items (Halo CE cells; H2 HaloScript cells for four slots, F3a) (ADR-005, docs/research/item-effects.md 2.4 / 4.2). Pure data, no includes beyond
// <cstddef>, so the native tests, tools/h1/check_effect_commands.py (gate `effect-commands`: every HaloScript name below must
// exist in halo1.dll's script table) and tests/test_effect_ids_agree.py (ids/names/trap flags == apworld items.py) all read
// this same file. Keep every row on ONE line: the Python readers parse them with a regex.
//
// ADR-006: two tables. Slot row = { AP item id, name, trap, duration in ms (0 = one-shot), undo group }; cell row = { AP item id, game
// (Game::Ce | Game::H2 | Game::Reach), apply command, undo command ("" = none) }. The queue picks the cell of the game in the mission.
// Commands are HaloScript expressions without the "HS: " prefix (PostHaloScript adds it), or "skull:<name>" / "skull:<name>:off" (a
// timed skull, ADR-006 6: a 1-byte write into the engine's active-skull array, hooks/skull_live*.h; the undo must be non-empty or
// the queue arms no timer; <name> must be in kSkulls of skull_live_logic.h), or "native:<op>" (phase B, ADR-005: the op
// runs inside the gateway detour, hooks/effect_native.*; <op> must be one of kOpNames in effect_native_logic.h, the gate checks it
// and native rows are always one-shots). Timed effects of the same group
// replace each other (a later gravity effect cancels the earlier one's timer, so the first undo cannot cut the second short).
// Not in the table on purpose: 81002 Recharged Shields (retired: object_set_shield writes frac * max shield into a 0..1 fraction,
// so `1` is a huge overshield and no other value is safe across maps; QA item-effects-a M2).
// Also not: 81103 (explosion fallback via damage_object): the damage is not capped, so it can kill from low
// health (research 3.1.6); phase A has no health read to guard it. Phase B built so far: 81003..81010 and 81101 (native, gateway).
// 81111 Tilt is not built on purpose: the skull exists in neither CE nor H2 (research timed-skulls.md 2).
// Next (not built): 81102 Plasma Pistol Swap, 81103 Live Grenade, 81106 Disarmed, 81107 Skull Trap.
// Reach cells (8.REACH.FX, docs/research/reach-effects.md): HaloScript through the gen3 post channel (Gen3PostHaloScript), checked by the gate
// reach-effect-commands (tools/reach/check_effect_commands.py). EVERY statement is `(if (not (game_is_cooperative)) <call>)`: a co-op game does
// nothing (QUESTIONS #38 c; the item is consumed silently). A cell may hold several statements joined by '|', posted one after the other (Shields
// Down: the shield, then the stun; QUESTIONS #38 b: two sequential lines instead of the unproven `begin`). The undo of a timed cell is one statement.
#include <cstddef>

namespace haloap {
namespace fx {

    enum class Game { None, Ce, H2, Reach };  // None = no mission running (or a game with no effect hooks)

    // One game-neutral effect item (ADR-006 1): id, name, trap flag, duration in ms (0 = one-shot), undo group.
    struct SlotDef {
        int id;
        const char* name;
        bool trap;
        int durationMs;
        const char* group;
    };

    // How one game applies a slot (ADR-006 2): a HaloScript line, or "native:<op>" (one-shot). `undo` "" = none; a timed slot
    // (durationMs > 0) needs an undo in every cell.
    struct CellDef {
        int id;
        Game game;
        const char* apply;
        const char* undo;
    };

    constexpr SlotDef kSlots[] = {
        { 81001, "Medkit", false, 0, "" },
        { 81003, "Sniper Rifle Drop", false, 0, "" },
        { 81004, "Shotgun Drop", false, 0, "" },
        { 81005, "Magnum Drop", false, 0, "" },
        { 81006, "Rocket Launcher Drop", false, 0, "" },
        { 81007, "Overshield", false, 0, "" },
        { 81008, "Active Camo", false, 0, "" },
        { 81009, "Grenade Pack", false, 0, "" },
        { 81010, "Ammo Refill", false, 0, "" },
        { 81011, "Invulnerable", false, 20000, "deathless" },
        { 81012, "Infinite Ammo", false, 30000, "skull_bandana" },
        { 81013, "Moon Gravity", false, 30000, "gravity" },
        { 81014, "Grunt Birthday Party", false, 30000, "skull_grunt_birthday_party" },
        { 81101, "Shields Down", true, 0, "" },
        { 81108, "Famine", true, 30000, "skull_famine" },
        { 81109, "Black Eye", true, 30000, "skull_black_eye" },
        { 81110, "Catch", true, 30000, "skull_catch" },
        { 81112, "Blind", true, 20000, "skull_blind" },
        { 81104, "Heavy Gravity", true, 20000, "gravity" },
        { 81105, "Slow Motion", true, 15000, "speed" },
    };
    constexpr size_t kSlotCount = sizeof(kSlots) / sizeof(kSlots[0]);

    // CE cells (today's rows). player 0's unit: "(unit (list_get (players) 0))" is the research doc's spelling (2.1: `unit` is the object -> unit cast)
    constexpr CellDef kCells[] = {
        { 81001, Game::Ce, "(unit_set_current_vitality (unit (list_get (players) 0)) 9999 9999)", "" },
        { 81003, Game::Ce, "native:sniper_drop", "" },
        { 81004, Game::Ce, "native:shotgun_drop", "" },
        { 81005, Game::Ce, "native:magnum_drop", "" },
        { 81006, Game::Ce, "native:rocket_drop", "" },
        { 81007, Game::Ce, "native:overshield", "" },
        { 81008, Game::Ce, "native:active_camo", "" },
        { 81009, Game::Ce, "native:grenade_pack", "" },
        { 81010, Game::Ce, "native:ammo_refill", "" },
        { 81011, Game::Ce, "(set cheat_deathless_player true)", "(set cheat_deathless_player false)" },
        // Playtest check R1 (2026-11-29): `(set cheat_infinite_ammo true)` did nothing in CE (the per-frame update overwrites it from the
        // Bandana byte, research timed-skulls.md 1.4), so Infinite Ammo is the Bandana skull.
        { 81012, Game::Ce, "skull:bandana", "skull:bandana:off" },
        { 81013, Game::Ce, "(physics_set_gravity 0.4)", "(physics_constants_reset)" },
        { 81014, Game::Ce, "skull:grunt_birthday_party", "skull:grunt_birthday_party:off" },
        { 81101, Game::Ce, "native:shields_down", "" },
        { 81108, Game::Ce, "skull:famine", "skull:famine:off" },
        { 81109, Game::Ce, "skull:black_eye", "skull:black_eye:off" },
        { 81110, Game::Ce, "skull:catch", "skull:catch:off" },
        { 81112, Game::Ce, "skull:blind", "skull:blind:off" },
        { 81104, Game::Ce, "(physics_set_gravity 2.0)", "(physics_constants_reset)" },
        { 81105, Game::Ce, "(game_speed 0.5)", "(game_speed 1)" },
        // H2 cells, HaloScript only (F3a; docs/research/h2-effects.md 2.3 + QA phase8-h2-E0-qa.md). The H2 `cheat_*` globals have no engine
        // storage, so 81011 uses the object damage flag. Skulls for H2 are F3b (below); H2 natives are not built. Targets: `(players)` where the command takes an
        // object_list; the vitality / shield commands take ONE object, so they hit player 0 only (solo; co-op is held by the queue, QA M3).
        { 81001, Game::H2, "(unit_set_current_vitality (unit (list_get (players) 0)) 9999 9999)", "" },
        // QA m4/m5: zero damage (stronger than CE deathless: no damage at all); a scenario that toggles the flag itself (23x / 19x in the
        // campaign) can be undone by our undo inside the 20 s window; accepted and noted in the option text.
        { 81011, Game::H2, "(object_cannot_take_damage (players))", "(object_can_take_damage (players))" },
        // physics_constants_reset rewrites the whole 0x1C physics block, not only gravity (QA m8). 01b / 04b set gravity themselves: held there.
        { 81013, Game::H2, "(physics_set_gravity 0.4)", "(physics_constants_reset)" },
        // QA m9: the stun is part of the effect (CE: empty shield + 150-tick stun; without it H2 shields recharge in a couple of seconds).
        // One line through `begin` (a compiler special form); whether the console accepts it is runtime check 3.
        { 81101, Game::H2, "(begin (object_set_shield (list_get (players) 0) 0) (object_set_shield_stun (list_get (players) 0) 5))", "" },
        // F3b timed skulls (ADR-006 6): a byte write into halo2.dll's 35-byte active-skull array (hooks/h2_skull_live.*); <name> is in kH2Skulls
        // of skull_live_logic.h. Tilt does not exist in H2. The co-op hold applies (the queue holds every H2 item while co-op).
        { 81012, Game::H2, "skull:bandana", "skull:bandana:off" },
        { 81014, Game::H2, "skull:grunt_birthday_party", "skull:grunt_birthday_party:off" },
        { 81108, Game::H2, "skull:famine", "skull:famine:off" },
        { 81109, Game::H2, "skull:black_eye", "skull:black_eye:off" },
        { 81110, Game::H2, "skull:catch", "skull:catch:off" },
        { 81112, Game::H2, "skull:blind", "skull:blind:off" },
        // Reach cells, FX.R1 Tier A (reach-effects.md 4.1-4.6). Targets: player 0's unit / object for the vitality and shield natives, `(players)` where the command
        // takes an object_list. Medkit: 9999 clamps to full health and shield (no overshield; a dead unit is untouched, V). Invulnerable: object damage flag bit 7
        // (a map script that toggles it can end it early; accepted as in H2). Moon Gravity: held in m45 (7 scripted physics_set_gravity calls).
        { 81001, Game::Reach, "(if (not (game_is_cooperative)) (unit_set_current_vitality (unit (list_get (players) 0)) 9999 9999))", "" },
        { 81011, Game::Reach, "(if (not (game_is_cooperative)) (object_cannot_take_damage (players)))", "(if (not (game_is_cooperative)) (object_can_take_damage (players)))" },
        { 81013, Game::Reach, "(if (not (game_is_cooperative)) (physics_set_gravity 0.4))", "(if (not (game_is_cooperative)) (physics_constants_reset))" },
        { 81101, Game::Reach, "(if (not (game_is_cooperative)) (object_set_shield (list_get (players) 0) 0))|(if (not (game_is_cooperative)) (object_set_shield_stun (list_get (players) 0) 5))", "" },
        // FX.R2 timed skulls (reach-effects.md 5): `skull:<name>` is a row of kReachTimedSkulls in skull_live_logic.h; the effects layer posts the guarded
        // `(skull_enable skull_x true|false)` (the engine's mask is in TLS globals the worker cannot touch). Same restore rules as CE / H2: an owned skull
        // (a bit of the mask right after game_start) is never switched on again or off. Tilt (skull_tilt exists) is not built (QUESTIONS #38 e).
        { 81012, Game::Reach, "skull:bandana", "skull:bandana:off" },
        { 81014, Game::Reach, "skull:grunt_birthday_party", "skull:grunt_birthday_party:off" },
        { 81108, Game::Reach, "skull:famine", "skull:famine:off" },
        { 81109, Game::Reach, "skull:black_eye", "skull:black_eye:off" },
        { 81110, Game::Reach, "skull:catch", "skull:catch:off" },
        { 81112, Game::Reach, "skull:blind", "skull:blind:off" },
    };
    constexpr size_t kCellCount = sizeof(kCells) / sizeof(kCells[0]);

    // Scenario scripts set gravity themselves in these two H2 maps (research 2.4), and physics_constants_reset would override it: no gravity
    // effect, undo, cleanup or re-assert there (QA m8). Codes are the cache-header names.
    constexpr const char* kH2GravityConflictMaps[] = { "01b_spacestation", "04b_floodlab" };
    // Reach: Long Night of Solace sets gravity itself (physics_set_gravity 7x in the m45 scripts, reach-effects.md 4.3). Codes are the campaign map codes (shared/reach_map.h).
    constexpr const char* kReachGravityConflictMaps[] = { "m45" };
    inline bool MapIn(const char* const* maps, size_t n, const char* map) {
        for (size_t k = 0; k < n; k++) {
            const char* m = maps[k];
            size_t i = 0;
            while (m[i] && map[i] == m[i]) i++;
            if (!m[i] && !map[i]) return true;
        }
        return false;
    }
    inline bool GroupBlockedOnMap(Game game, const char* group, const char* map) {
        if ((game != Game::H2 && game != Game::Reach) || !group || !map) return false;
        const char* g = "gravity";
        for (size_t i = 0; group[i] || g[i]; i++) if (group[i] != g[i]) return false;
        if (!map[0]) return game == Game::Reach;   // m7: Reach with an unknown map fails closed for gravity (m45 sets it itself); H2 unchanged
        return game == Game::H2 ? MapIn(kH2GravityConflictMaps, sizeof(kH2GravityConflictMaps) / sizeof(kH2GravityConflictMaps[0]), map)
                                : MapIn(kReachGravityConflictMaps, sizeof(kReachGravityConflictMaps) / sizeof(kReachGravityConflictMaps[0]), map);
    }

    inline const SlotDef* FindSlot(int id) {
        for (const auto& s : kSlots) if (s.id == id) return &s;
        return nullptr;
    }

    // nullptr: this game has no cell for the slot (the item stays held there)
    inline const CellDef* FindCell(int id, Game game) {
        for (const auto& c : kCells) if (c.id == id && c.game == game) return &c;
        return nullptr;
    }

}  // namespace fx
}  // namespace haloap
