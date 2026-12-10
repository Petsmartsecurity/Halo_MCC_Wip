#pragma once
// Pure, dependency-free parsers for DLL -> launcher pipe messages.
// None of these can throw: malformed input yields std::nullopt.

#include <cstdint>
#include <optional>
#include <string>
#include <string_view>

namespace haloap {

    // Parses a base-10 integer in (0, INT64_MAX]. Surrounding ASCII whitespace is trimmed;
    // empty text, '+', '-', trailing junk, zero, negatives and overflow all yield nullopt.
    std::optional<int64_t> ParsePositiveInt64(std::string_view text);

    // "LOCATION_CHECKED: <id>" -> id (> 0).
    std::optional<int64_t> ParseLocationChecked(std::string_view message);

    // "MISSION_COMPLETE: <code>" -> code (non-empty, printable, no spaces, <= 32 chars).
    std::optional<std::string> ParseMissionComplete(std::string_view message);

    // "MISSION_LOAD: ...levels\<code>\..." (CE), "...scenarios\solo\<code>\..." (Halo 2), "...levels\solo\<code>\<code>" (Halo 3) or
    // "...levels\atlas\<code>\<code>" (ODST) -> code (non-empty path component after the marker).
    std::optional<std::string> ParseMissionLoad(std::string_view message);

    // "CHAPTER:<n>" -> n in [0, 999].
    std::optional<int> ParseChapter(std::string_view message);

    // "REACH_CHAPTER:<sid>" -> the chapter string id value, decimal in [1, 4294967295] (Reach keys chapters by (map, string id value)).
    std::optional<uint32_t> ParseReachChapter(std::string_view message);

    // "ODST_BEACON:<k>" -> k in [1, 6] (ODST hub beacon number, ADR-007 ODST B addendum).
    std::optional<int> ParseOdstBeacon(std::string_view message);

    // "KILL: ah=0x<hex> unit=0x<hex> enc=<int> sq=<int> pl=<int> var=0x<hex> fl=0x<hex> ekf=0x<hex> living=<int>
    //  total=<int> el=<int> et=<int> tid=<uint>" (or "ERASE: ..."); see shared/ai_event_format.h.
    // All keys required exactly once, in any order; plus an optional "game=<digit>" (ADR-010: Halo 3-engine DLLs send game=3; absent = CE = 1).
    struct AiEvent {
        bool kill;  // true = KILL, false = ERASE
        uint32_t ah, unit;  // actor / unit handles (0xffffffff possible)
        int enc, sq, pl;  // -1 = none/unknown, else 0..65535
        uint32_t var;
        uint32_t flags;  // actor flags byte
        uint32_t ekf;  // unit kill flags (obj+0xF6 & 0x60), 0..0xFF
        int living, total;  // squad counters: -1 = unreadable, else 0..32767
        int el, et;  // encounter living/total: -1 = unreadable, else 0..32767
        uint32_t tid;
        int game{ 1 };  // optional key "game=<digit>" (ADR-010: 1 CE, 2 H2, 3 H3, 5 ODST, 6 Reach); a line without it is a CE line (game 1)
    };
    std::optional<AiEvent> ParseAiEvent(std::string_view message);

    // "SWARM: ah=0x<hex> unit=0x<hex> enc=<int> sq=<int> var=0x<hex> ekf=0x<hex> members=<int> tid=<uint>": a Flood
    // infection form died (PLAN 5.7, log-only). See shared/ai_event_format.h. All keys required exactly once, any order.
    struct SwarmEvent {
        uint32_t ah, unit, var, ekf, tid;
        int enc, sq;   // -1 = none/unreadable, else 0..65535
        int members;   // swarm member count before the death: -1 = unreadable, else 0..32767
    };
    std::optional<SwarmEvent> ParseSwarmEvent(std::string_view message);

    // "EFFECT_APPLIED: <item id> <index>" / "EFFECT_SKIPPED: <item id> <index>" (ADR-005): both non-negative decimal integers.
    struct EffectDone {
        int64_t id;
        int index;
        bool applied;  // false = skipped (the DLL can never apply it)
    };
    std::optional<EffectDone> ParseEffectDone(std::string_view message);

    // DeathLink (ADR-008).
    // The game tokens of the DeathLink pipe lines: ce | h2 | h3 | odst | reach (ADR-008 DL5: one system for every supported game).
    bool IsDeathGame(std::string_view token);

    // DLL -> launcher "DEATH: game=<ce|h2|h3|odst|reach> unit=0x<hex> ekf=0x<hex> tick=<uint>": the local player died (telemetry fields: unit handle,
    // unit kill flags 0..0xFF, game tick). All keys required exactly once, any order, no trailing junk.
    struct DeathReport {
        std::string game;  // "ce" | "h2" | "h3" | "odst" | "reach"
        uint32_t unit, ekf, tick;
    };
    std::optional<DeathReport> ParseDeathReport(std::string_view message);

    // DLL -> launcher "DEATHLINK_DONE: <seq> <result>[ <reason>]": telemetry only. result = posted | applied | not_observed | dropped;
    // reason = 1..24 chars of [a-z0-9_], required for `dropped`, not allowed for the others. seq > 0.
    struct DeathlinkDone {
        uint32_t seq;
        std::string result, reason;
    };
    std::optional<DeathlinkDone> ParseDeathlinkDone(std::string_view message);

    // DLL -> launcher "DEATHLINK_CAPS: send=<0|1> recv=<0|1> why=<token>[ game=<ce|h2|h3|odst|reach>]" (token = 1..24 chars of [a-z0-9_]):
    // what that game can do. Any key order; the 3-key form (no game, DL1-DL4 DLLs) stays valid and leaves `game` empty.
    struct DeathlinkCaps {
        bool send, recv;
        std::string why;
        std::string game;  // "" = not stated
    };
    std::optional<DeathlinkCaps> ParseDeathlinkCaps(std::string_view message);

    // launcher -> DLL "DEATHLINK_SEED: <0|1>" (QA M1): this seed has death_link on (1) or not / not connected (0). While 1 the DLL keeps its game hooks
    // even with observe_logging=0 (they are DeathLink's send and live-state source). Sent when the slot connects with death_link on, again whenever
    // a DLL says HELLO, and 0 when the socket drops.
    std::string DeathlinkSeedMessage(bool on);
    std::optional<bool> ParseDeathlinkSeed(std::string_view message);

    // launcher -> DLL "DEATHLINK: <seq>" (seq > 0): a DeathLink arrived, kill the player if the game allows it.
    std::string DeathlinkMessage(uint32_t seq);
    std::optional<uint32_t> ParseDeathlinkMessage(std::string_view message);

}  // namespace haloap
