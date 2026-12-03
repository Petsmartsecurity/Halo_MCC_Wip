# DL1 DeathLink (Halo CE): QA (T2, Opus, 2026-12-03)

Scope: the uncommitted DL1 tree (launcher, pipe, DLL, apworld, gate, probe, docs) against ADR-008 (+ amendments), `docs/research/deathlink.md`, (+ dl0 QA, #29 defaults). Read-only: nothing launched, probe not run.

## Runs
- Full gate (`tools/run-gates.ps1`, SKIP_REQUIREMENTS_UPDATE=1, no -Fast): **13/13 PASS** (unit-tests, build-fingerprint, hook-symbols,
  hardcoded-offsets, effect-commands incl. the DeathLink line, h2-effect-commands, effect-natives, h1-catalog, generated, release-package,
  mod-build, native-tests, apworld-tests). The executor report says "14": the gate prints 13 lines.
- `tools/run-ap-tests.ps1`: 309 tests OK (1 skip). `python -m unittest discover -s tests`: 330 OK.
- Goldens: `ce/h2/h3_golden.json` unmodified in git, and the regression tests compare against them and pass: off is byte-identical.

## What was checked
1. **Detour cost and safety.** Ghidra: `playerHandle` 0xb21e34 = iterate the players array and return the first player whose `+0x64` unit
   is not -1; `datum` 0xbbb8d0 = a bounds- and salt-checked lookup that returns null. Both are pure reads with no assert or alloc path, so
   one or two calls per unit death cost almost nothing. They run under SEH, with a null-array check first, on the game thread. Install
   order (kill hook, then natives with `g_hooked`) and uninstall order (natives first) mean the detour never calls a stale native.
   Reporting: the feign, erase, not-in-mission, cutscene (unreadable = not sent), `ekf & 0x20` and 5 s cooldown filters are on the DLL
   side; the 3 s gap is in the launcher; the research doc (V) shows revert, load and quit do not reach `unit_death`. Exactly-once rests
   on R1 plus the two cooldowns.
2. **`EndGroup("deathless")`.** Invulnerable is `(set cheat_deathless_player true)`, a global that survives death and revert. Before
   DL1 the effect outlived a death (for up to 20 s, or 60 s merged). Now it ends: its undo goes into `m_cleanup` and is posted in the
   next playable tick. That matches #15 ("lost on death/revert"). It is not a state group, so the CE M1 re-assert and the deferred-undo
   paths are untouched. Only CE player deaths bump the counter. Right, and a small behaviour change for non-DeathLink seeds (the ADR
   amendment records it).
3. **Receive.** The self-checking line is posted under the effects lock plus the leaf `g_dlMutex`. There is one pending kill with a 10 s
   TTL and a 5 s cooldown after a post. A mission load is held by the 8 s settle and the menu drops at once (#29 c). Invulnerable holds
   the kill (#29 a). The cutscene read is SEH-guarded, pinned and identity-checked, and holds on -1. Our kill is never re-sent, by three
   independent guards: 0x20 (Scripted), the echo token, and the launcher's `haloap_id`/`time` filter. `DEATHLINK_CAPS recv` = natives
   resolved; the post channel is gated per kill (amendment). OK.
4. **Launcher.** The Bounce is `tags:["DeathLink"]`, data `{time, source, cause, haloap_id}`, matching CommonClient. `ConnectUpdate`
   comes after slot_data and sends the full tag list (Connect has none). In the tag-less window the server simply does not route to us,
   which is harmless. Disconnect clears the option, the pending report and the sent time, so no death is replayed. Offline reports are
   dropped. MultiServer routes a Bounce by the receivers' tags (`MultiServer.py:2244-2248`). The pipe parsers are strict and tested.
5. **apworld.** `death_link: DeathLink` (default off). The slot_data key and the instance `required_client_version = (1,2,11)` exist
   only when on; Main.py:265 reads the instance value, so a 1.2.10 launcher is refused (#29 h). UT passthrough is in place and regen
   keeps 1.2.11.
6. **Probe.** The host guard parses the URL: only ws/wss, and the host must be exactly `localhost`/`127.0.0.1`/`::1`, with no
   user-info, path, query or fragment. The slot guard requires a `DLTest` prefix, at most 16 printable ASCII characters. Both run before
   any socket opens (the test mocks `create_connection`/`WS`). The server-reported name is checked again. An option value cannot smuggle
   in a host, because the positional host is always the one checked. The PLAYTEST section is safe (local room, two throwaway slots) and
   covers R1-R5, including death in a Warthog/Ghost (5) and a kill in a Warthog (6).

## Blocker
None.

## Major
None.

## Minor
- m1 `docs/PLAYTEST.md:236`: the "probe `--no-tag` for B" variant of step 1 is wrong. A still has the tag, and Bounce routing is by the receivers' tags, so A **does** die and the launcher does not print `death_link = 0`. Only the "A generated with death_link false" variant gives "A does not die". Fix before the playtest, or it reads as a failure.
- m2 `deathlink_logic.h:85-100`: `Poll` ignores a player death after receipt. A kill held (invulnerable/engine/retry) across a natural death is posted on the next tick (a no-op while dead), and it can kill a freshly reverted player if the revert came first. Suggest dropping as `dead` when `lastPlayerDeathMs > m_receivedMs`.
- m3 `deathlink.cpp:113-117`: after a no-op post (player already dead), the echo token stays armed 5 s and eats the next real death in that window: not reported, and mislabelled `applied`. Rare; m2's drop removes most of it.
- m4 `deathlink.cpp:136-149` / `dllmain.cpp:86`: `DEATHLINK_CAPS` is sent only at halo1 install. A pipe reconnect (HELLO resets `m_capsKnown`, `ap_bridge.cpp` HELLO branch) never gets it again, so the "unavailable" warning can be lost. Informational only.
- m5 `effects.cpp` g_game / `mission_complete.cpp:70`: the load screen between missions (after mission_complete, before the next mission_load hook) counts as "not in mission" and drops at once. That is within the #29 (c) wording but worth one line in the ADR amendment (PLAYTEST 7a/7c already distinguishes the cases).
- m6 `kill_hook.cpp:278` + `deathlink.cpp:101`: `NativePlayerUnit` runs twice for a player death, and `NativeCutsceneState` takes a `GetModuleHandleEx`/`FreeLibrary` pin (loader lock) on the game thread, although halo1 is necessarily loaded there. Harmless; it could skip the pin on the detour path.
- m7 Ghidra 0xb21e34: `playerHandle` = the first player **with a unit**, not strictly player 0, while the kill line uses `(list_get (players) 0)`. The two are equal in single player; note it for co-op (DL2/#18).
- m8 `ap_deathlink_probe.py:42`: `localhost` is resolved through the hosts file. Accepted (the user's own machine); `127.0.0.1` in the PLAYTEST command would remove the doubt.

## Verdict
**GO-with-fixes**: fix m1 before the DeathLink playtest. m2/m3 are cheap and recommended. The rest can wait for the R1-R5 playtest results.
