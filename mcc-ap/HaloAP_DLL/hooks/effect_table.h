#pragma once
// The tables of effect items (so far only Halo CE cells) (ADR-005, docs/research/item-effects.md 2.4 / 4.2). Pure data, no includes beyond
// <cstddef>, so the native tests, tools/h1/check_effect_commands.py (gate `effect-commands`: every HaloScript name below must
// exist in halo1.dll's script table) and tests/test_effect_ids_agree.py (ids/names/trap flags == apworld items.py) all read
// this same file. Keep every row on ONE line: the Python readers parse them with a regex.
//
// ADR-006: two tables. Slot row = { AP item id, name, trap, duration in ms (0 = one-shot), undo group }; cell row = { AP item id, game
// (Game::Ce | Game::H2), apply command, undo command ("" = none) }. The queue picks the cell of the game in the mission.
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
#include <cstddef>

namespace haloap {
namespace fx {

    enum class Game { None, Ce, H2 };  // None = no mission running (or a game with no effect hooks)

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
        { 81012, "Infinite Ammo", false, 30000, "ammo" },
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
        // QA F2a / research 1.4: CE's per-frame update overwrites cheat_infinite_ammo from the Bandana byte, so this cell may do nothing.
        // Switch it to "skull:bandana" / "skull:bandana:off" ONLY after playtest check R1 (docs/research/timed-skulls.md 7.1) shows the
        // HS line is dead and the skull works (docs/stage-reports/phase8-fx-F2b.md "Playtest checks").
        { 81012, Game::Ce, "(set cheat_infinite_ammo true)", "(set cheat_infinite_ammo false)" },
        { 81013, Game::Ce, "(physics_set_gravity 0.4)", "(physics_constants_reset)" },
        { 81014, Game::Ce, "skull:grunt_birthday_party", "skull:grunt_birthday_party:off" },
        { 81101, Game::Ce, "native:shields_down", "" },
        { 81108, Game::Ce, "skull:famine", "skull:famine:off" },
        { 81109, Game::Ce, "skull:black_eye", "skull:black_eye:off" },
        { 81110, Game::Ce, "skull:catch", "skull:catch:off" },
        { 81112, Game::Ce, "skull:blind", "skull:blind:off" },
        { 81104, Game::Ce, "(physics_set_gravity 2.0)", "(physics_constants_reset)" },
        { 81105, Game::Ce, "(game_speed 0.5)", "(game_speed 1)" },
    };
    constexpr size_t kCellCount = sizeof(kCells) / sizeof(kCells[0]);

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
