// Plain C++ tests for the pure logic of the gen3 HaloScript post channel (hooks/gen3_post_logic.h, ADR-008 DL5a): the per-game anchor table,
// the "HS: <line>" formatter, the fail-closed verdict order and the per-module anchor cache. The anchors themselves (signature unique at the
// stated RVA, vtable[9] pointing at it) are checked against the installed DLLs by tests/test_gen3_post.py.
#include "hooks/gen3_post_logic.h"
#include "hooks/deathlink_logic.h"

#include <cstdio>
#include <cstring>
#include <string>

using namespace haloap::gen3post;

static int g_checks = 0;
static int g_failures = 0;
#define CHECK(cond) do { ++g_checks; if (!(cond)) { ++g_failures; \
    std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)

static Spec g_specs[kGameCount];   // runtime copy: the table is constexpr and CHECK on a constant is a /W4 error
static const Spec& Sp(Game g) { return g_specs[static_cast<int>(g)]; }

static void TestSpecTable() {
    static_assert(kSlot == 9 && kSlotOffset == 0x48, "vtable slot 9 (the string push)");
    for (int i = 0; i < kGameCount; i++) g_specs[i] = kSpecs[i];
    CHECK(std::strcmp(Sp(Game::H3).dll, "halo3.dll") == 0);
    CHECK(std::strcmp(Sp(Game::Odst).dll, "halo3odst.dll") == 0);
    CHECK(std::strcmp(Sp(Game::Reach).dll, "haloreach.dll") == 0);
    CHECK(Sp(Game::H3).anchorRva == 0xbf68 && Sp(Game::Odst).anchorRva == 0xc61c && Sp(Game::Reach).anchorRva == 0x10008);
    CHECK(Sp(Game::H3).vtableRva == 0x761b40 && Sp(Game::Odst).vtableRva == 0x7b5c50 && Sp(Game::Reach).vtableRva == 0x985e70);
    CHECK(&SpecOf(Game::Odst) == &kSpecs[1] && &SpecOf(Game::Reach) == &kSpecs[2]);
    // H3 and ODST share one body (byte-identical), Reach has its own
    CHECK(std::strcmp(Sp(Game::H3).anchor, Sp(Game::Odst).anchor) == 0 && std::strcmp(Sp(Game::H3).anchor, Sp(Game::Reach).anchor) != 0);
    for (int i = 0; i < kGameCount; i++) {
        const std::string sig = g_specs[i].anchor;
        int tokens = 0, fixed = 0;
        size_t pos = 0;
        while (pos < sig.size()) {
            size_t e = sig.find(' ', pos);
            if (e == std::string::npos) e = sig.size();
            const std::string t = sig.substr(pos, e - pos);
            CHECK(t == "?" || t == "??" || (t.size() == 2 && std::strspn(t.c_str(), "0123456789ABCDEF") == 2));
            tokens++;
            if (t[0] != '?') fixed++;
            pos = e + 1;
        }
        CHECK(tokens >= 40 && fixed >= 30);   // long enough to be unique
    }
}

static void TestFormatLine() {
    char out[kLineMax];
    const char* kill = "(if (and (not (game_is_cooperative)) (> (unit_get_health (unit (list_get (players) 0))) 0)) (unit_kill (unit (list_get (players) 0))))";
    CHECK(FormatLine(kill, out, sizeof(out)));
    CHECK(std::strncmp(out, "HS: (if (and (not", 17) == 0 && std::strcmp(out + 4, kill) == 0);
    // the shipped DeathLink line is accepted as it is
    CHECK(FormatLine(haloap::dl::kGenKillLine, out, sizeof(out)));
    CHECK(!FormatLine(nullptr, out, sizeof(out)) && out[0] == 0);
    CHECK(!FormatLine("", out, sizeof(out)) && out[0] == 0);
    CHECK(!FormatLine("(a);(b)", out, sizeof(out)) && out[0] == 0);           // ';' cuts the console line
    CHECK(!FormatLine("(a)\n(b)", out, sizeof(out)) && out[0] == 0);          // control characters
    CHECK(!FormatLine("caf\xc3\xa9", out, sizeof(out)) && out[0] == 0);       // non-ASCII
    char tiny[10];
    CHECK(!FormatLine("(abcdefgh)", tiny, sizeof(tiny)) && tiny[0] == 0);     // does not fit
    char small[8];
    CHECK(!FormatLine("x", small, 4));                                        // cap too small to be a line at all
    CHECK(!FormatLine("x", nullptr, 100));
    // with the shipped buffer (kLineMax = 0x408, the evaluator takes 0x400 characters) a command of 0x3FF characters is the longest that fits
    std::string longCmd(0x3FF, 'a');
    CHECK(FormatLine(longCmd.c_str(), out, sizeof(out)));
    longCmd += 'a';
    CHECK(!FormatLine(longCmd.c_str(), out, sizeof(out)) && out[0] == 0);
}

static void TestVerdictOrder() {
    const uintptr_t eng = 7, mod = 0x7ff600000000, anchor = mod + 0xbf68, vt = mod + 0x761b40;
    CHECK(Check(eng, mod, mod, anchor, vt, anchor) == Verdict::Ok);
    CHECK(Check(0, mod, mod, anchor, vt, anchor) == Verdict::NoEngine);                // no slot-3 message seen yet
    CHECK(Check(eng, mod, 0, anchor, vt, anchor) == Verdict::ModuleChanged);           // module not loaded now
    CHECK(Check(eng, mod, mod + 0x10000, anchor, vt, anchor) == Verdict::ModuleChanged);   // reloaded elsewhere: the engine pointer is stale
    CHECK(Check(eng, 0, mod, anchor, vt, anchor) == Verdict::ModuleChanged);           // never recorded in a module
    CHECK(Check(eng, mod, mod, 0, vt, anchor) == Verdict::NoAnchor);                   // signature missing / ambiguous
    CHECK(Check(eng, mod, mod, anchor, 0, anchor) == Verdict::NoVtable);               // unreadable engine
    CHECK(Check(eng, mod, mod, anchor, vt, anchor + 0x10) == Verdict::SlotMismatch);   // vtable[9] is not the string push (hooked or other build)
    CHECK(Check(eng, mod, mod, anchor, vt, 0) == Verdict::SlotMismatch);
    // first failing check wins
    CHECK(Check(0, mod, 0, 0, 0, 0) == Verdict::NoEngine);
    CHECK(std::string(VerdictName(Verdict::Ok)) == "ok" && std::string(VerdictName(Verdict::SlotMismatch)) == "slot_mismatch");
    CHECK(std::string(VerdictName(Verdict::NoEngine)) == "no_engine" && std::string(VerdictName(Verdict::ModuleChanged)) == "module_changed");
    CHECK(std::string(VerdictName(Verdict::NoAnchor)) == "no_anchor" && std::string(VerdictName(Verdict::NoVtable)) == "no_vtable");
}

static void TestAnchorCache() {
    AnchorCache c;
    CHECK(c.Need(0x1000));
    c.Set(0x1000, 0x1bf68);
    CHECK(!c.Need(0x1000) && c.Addr(0x1000) == 0x1bf68);
    CHECK(c.Need(0x2000) && c.Addr(0x2000) == 0);       // another module instance: asks again, never answers with the old address
    c.Set(0x2000, 0);                                   // a failed lookup is remembered (no rescan on every tick)
    CHECK(!c.Need(0x2000) && c.Addr(0x2000) == 0);
    CHECK(c.Need(0x1000));
    c.Reset();
    CHECK(c.Need(0x2000));
}

int main() {
    TestSpecTable();
    TestFormatLine();
    TestVerdictOrder();
    TestAnchorCache();
    std::printf("test_gen3_post: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
