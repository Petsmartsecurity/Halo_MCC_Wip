// Plain C++ tests for hooks/gen3_live_logic.h (QA m7): the DeathLink live-state machine of the gen3 observers.
#include "hooks/gen3_live_logic.h"

#include <cstdio>

using haloap::dl::Gen3Live;

static int g_checks = 0;
static int g_failures = 0;
#define CHECK(cond) do { ++g_checks; if (!(cond)) { ++g_failures; \
    std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)

static int V(int x) { return x; }   // keeps CHECK conditions non-constant (/W4 C4127)

int main() {
    {   // a campaign Load is live; a Reset (revert / restart) keeps it
        Gen3Live l;
        CHECK(l.OnStart(true, true));
        CHECK(l.OnStart(false, false));                 // a Reset's own gate is never consulted: the Load's decision stands
        CHECK(l.OnStart(false, true));
    }
    {   // not a campaign run (Firefight, multiplayer, unknown map, locked): never live, a Reset does not change that
        Gen3Live l;
        CHECK(!l.OnStart(true, false));
        CHECK(!l.OnStart(false, true));
    }
    {   // a won / level end: not live; the revert that follows (Reset) does not revive it; the next Load does
        Gen3Live l;
        l.OnStart(true, true);
        CHECK(!l.OnWon() && l.Won());
        CHECK(!l.OnStart(false, true));
        CHECK(l.OnStart(true, true) && !l.Won());
    }
    {   // every load request and the host's mission-over / quit messages end it
        Gen3Live l;
        l.OnStart(true, true);
        CHECK(!l.OnChange());
        CHECK(l.OnStart(true, true));
        CHECK(Gen3Live::EndsMission(V(2)) && Gen3Live::EndsMission(V(0xD)));
        CHECK(!Gen3Live::EndsMission(V(0)) && !Gen3Live::EndsMission(V(1)) && !Gen3Live::EndsMission(V(3)) && !Gen3Live::EndsMission(V(0x10)));
        CHECK(!l.OnShell(0xD));
    }
    {   // attach / detach
        Gen3Live l;
        CHECK(l.OnAttachLate(true));                    // attached mid-mission with the campaign gate true: live
        CHECK(!l.OnAttachLate(false));                  // Firefight / no gate: not live
        l.OnStart(true, true);
        CHECK(!l.Reset() && !l.Campaign() && !l.Won());
        CHECK(!l.OnStart(false, true));                 // a Reset with no Load behind it (after a detach) is not live
    }
    std::printf("test_gen3_live: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
