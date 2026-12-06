#pragma once
#include "gen3_post_logic.h"

// The gen3 HaloScript post channel (ADR-008 DL5a; pure rules and the per-game anchors: gen3_post_logic.h). Halo 3, ODST and Reach: the
// engine object's vtable slot 9 pushes a string to the engine's frame pump; "HS: <line>" is evaluated on the game thread. Nothing here
// writes game memory or hooks anything; DL5a builds the channel, the first caller is the DeathLink kill (DL5c / DL5d).
namespace haloap {
    // The observers' slot-3 detours (MCC's shell thread): remember the engine object and the module it was seen in. A compare unless it
    // changed. Lock-free.
    void Gen3NoteEngine(gen3post::Game game, void* engine);
    // The observer attaches or detaches (ClearAnchors): forget the engine and the cached anchor.
    void Gen3ClearEngine(gen3post::Game game);

    // Worker thread (the effects lock held by the caller, as for every post): can a line be posted now? Runs every check of a post
    // (engine seen, module unchanged, anchor unique, vtable[9] == anchor) without calling the game. Prints a console line when the
    // answer changes.
    bool Gen3CanPost(gen3post::Game game);
    // Posts "HS: <command>" through the engine's slot-9 function. The module is pinned for the check and the call; the call is under SEH.
    // False (nothing posted) when any check fails.
    bool Gen3PostHaloScript(gen3post::Game game, const char* command);
}
