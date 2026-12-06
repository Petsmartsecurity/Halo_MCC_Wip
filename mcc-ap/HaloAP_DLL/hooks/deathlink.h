#pragma once
#include <cstdint>
#include <string>
#include "../pipe_client.h"
#include "deathlink_logic.h"

// DeathLink in the game (ADR-008, DL1 Halo CE; DL5a the shared plumbing for every game). Pure rules: deathlink_logic.h. Nothing here
// writes game memory: the kill is one self-checking HaloScript line posted through the live game's post channel (CE PostHaloScript, H2
// H2PostHaloScript, Halo 3 / ODST / Reach Gen3PostHaloScript). Which games HAVE a receive path is dl::HasReceivePath.
namespace haloap {
    // Pipe thread: "DEATHLINK: <seq>" from the launcher. One pending kill; anything else is answered DEATHLINK_DONE <seq> dropped <why>.
    void DeathLinkOnMessage(PipeClient* pipe, const std::string& message);

    // Effects worker, effects lock HELD (the post must not race a teardown): decide and, when every gate is open, post the kill.
    // `effectsGame` = the game the effects module has live (CE or H2; None otherwise); a gen3 game that DeathLinkSetLive reported takes
    // its place when the effects module has none. `invulnerable` = an Invulnerable timer runs, `coopHold` = H2 co-op.
    void DeathLinkTick(PipeClient* pipe, uint64_t nowMs, dl::LiveGame effectsGame, bool invulnerable, bool coopHold);

    // Any thread, lock-free: a Halo 3 / ODST / Reach mission went live (live = true; also at a restart or revert, which is a new load: the
    // pending kill's mission epoch moves) or is over (false: unload, quit, won, menu). Only the gen3 games: CE and H2 live state comes
    // from the effects module. Called by the gen3 observers from DL5c on; nothing calls it in DL5a.
    void DeathLinkSetLive(dl::LiveGame game, bool live);

    // Effects lock held: a mission load restarts the settle clock (same moment as the queue's).
    void DeathLinkOnMissionLoad(uint64_t nowMs);

    // The player-death detour of `game`, game thread, BEFORE the original: the unit that is about to die. The CALLER has checked that `unit`
    // is the local player's. `ekf` = the scripted-kill flags as CE's `obj+0xF6 & 0x60` reads (0x20 = unit_kill; 0xFF unreadable; other games:
    // dl::NormalizeKillFlags). Reports DEATH to the launcher, or consumes the echo of our own kill.
    void DeathLinkOnUnitDeath(PipeClient* pipe, dl::LiveGame game, uint32_t unit, uint32_t ekf, bool feign, bool inErase, bool coop = false,
                              uint64_t holdMs = 0);
    // holdMs > 0 (Reach Lone Wolf only): a death that would be sent is held that long and sent only if the same mission is still running then.

    // Pipe thread: "DEATHLINK_SEED: <0|1>" from the launcher (this seed has death_link on). While on, the game observers keep their hooks even
    // with observe_logging=0 (QA M1). Lock-free.
    void DeathLinkOnSeed(const std::string& message);
    bool DeathLinkSeedOn();

    // The player-death hook body shared by Halo 3, ODST and Reach (DL5c / DL5d), game thread, BEFORE the original unit_die. `tls` = the calling
    // game thread's TLS block of that game's module. Identifies the player's unit, normalises the scripted-kill flag, holds a co-op game (more than
    // one player element in use, or unreadable) and reports through DeathLinkOnUnitDeath. Reads only.
    void DeathLinkGen3UnitDie(PipeClient* pipe, dl::LiveGame game, const uint8_t* tls, uint32_t unit, uint64_t holdMs = 0);

    // Bumped on every real player death (lock-free): the effects worker ends a stale Invulnerable timer when it changes.
    uint32_t DeathLinkPlayerDeathSeq();

    // Worker thread, after the halo1 hooks are (re)installed: DEATHLINK_CAPS game=ce to the launcher (only when it changed).
    void DeathLinkSendCaps(PipeClient* pipe, bool unitDeathHooked);

    // The same for any game (DL5b-d call it once their send / receive path is installed or fails): remembered per game, sent when it
    // changed or after a pipe reconnect. `why` = 1..24 chars of [a-z0-9_]. Worker thread.
    // Threading (QA m2): the caps table is unsynchronised and is only touched on the single worker thread (every observer's Tick, the
    // effects tick and dllmain's install all run on it); do not call it from a detour or the pipe thread.
    void DeathLinkReportCaps(PipeClient* pipe, dl::LiveGame game, bool send, bool recv, const char* why);
}
