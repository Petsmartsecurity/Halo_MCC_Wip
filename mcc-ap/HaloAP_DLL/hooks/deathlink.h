#pragma once
#include <cstdint>
#include <string>
#include "../pipe_client.h"

// DeathLink in the game (ADR-008, step DL1: Halo CE only). Pure rules: deathlink_logic.h. Nothing here writes game memory: the kill is
// one self-checking HaloScript line posted through the effects post channel.
namespace haloap {
    // Pipe thread: "DEATHLINK: <seq>" from the launcher. One pending kill; anything else is answered DEATHLINK_DONE <seq> dropped <why>.
    void DeathLinkOnMessage(PipeClient* pipe, const std::string& message);

    // Effects worker, effects lock HELD (the post must not race a teardown): decide and, when every gate is open, post the kill.
    // `ceLive` = a CE mission is live, `otherLive` = an H2 mission is, `invulnerable` = an Invulnerable timer runs, `coopHold` = H2 co-op.
    void DeathLinkTick(PipeClient* pipe, uint64_t nowMs, bool ceLive, bool otherLive, bool invulnerable, bool coopHold);

    // Effects lock held: a mission load restarts the settle clock (same moment as the queue's).
    void DeathLinkOnMissionLoad(uint64_t nowMs);

    // unit_death detour, game thread, BEFORE the original: the unit that is about to die. The CALLER has checked that `unit` is player 0's (NativePlayerUnit).
    // `ekf` = obj+0xF6 & 0x60 (0xFF unreadable). Reports DEATH to the launcher, or consumes the echo of our own kill.
    void DeathLinkOnUnitDeath(PipeClient* pipe, uint32_t unit, uint32_t ekf, bool feign, bool inErase);

    // Bumped on every real player death (lock-free): the effects worker ends a stale Invulnerable timer when it changes.
    uint32_t DeathLinkPlayerDeathSeq();

    // Worker thread, after the halo1 hooks are (re)installed: DEATHLINK_CAPS to the launcher (only when it changed).
    void DeathLinkSendCaps(PipeClient* pipe, bool unitDeathHooked);
}
