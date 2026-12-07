# mcc-ap-expert lessons

## 2026-11-21 — Checks are dropped while disconnected
- Symptom: (code read, not yet observed) `APBridge::SendLocation` returns early when `!m_slotConnected`.
- Root cause: no outbound queue; skulls were rare so it rarely mattered. Kill checks fire constantly.
- Fix: open — queue unsent IDs (persist to a file keyed by seed+slot) and flush on `OnSlotConnected`.
- Rule: any check source that can fire often must survive disconnects.

## 2026-11-21 — Ambiguous hook patterns in halo1.dll (build 2025.08.16.178512.1)
- Symptom: `check_mod_patterns.py` reports `mission_complete` 2 matches (RVA 0xac3854 = intended, 0xd57cb0),
  `load_level_solo` 81 matches (first reported as 3 because the checker capped counts; fixed).
- Root cause: generic function prologues used as signatures; first match happens to be right today.
- Fix: open — lengthen signatures with function-body bytes; consider upstream PR (needs user OK).
- Rule: a signature must be unique in its module; the gate enforces it for new hooks.

## 2026-11-21 — Build prerequisites the repo doesn't state
- Symptom: 12 of 16 configs use toolset v145 (VS 2026); the launcher fails with `openssl/conf.h` not found.
- Root cause: author's machine has VS 2026 + Shining Light OpenSSL-Win64 at a hard-coded path.
- Fix: build with `/p:PlatformToolset=v143`; OpenSSL pending user approval. Proxy output is `Bink2w64.dll`
  even though its folder is `proxy_xinput1_3_DLL`.
- Rule: record every build prerequisite in docs/TOOLCHAIN.md the moment a build fails on it.

## 2026-11-21 — Launcher needed undeclared zlib sources; binaries embed the builder's user path
- Symptom: `zlib.h` not found. The vcxproj compiles `thirdparty/zlib/*.c`, which were never committed.
- Fix: vendored zlib 1.3.2 (matches the release launcher), with VENDORED.txt provenance.
- Also: every binary embeds its PDB path, e.g. the release shows `C:/Users/Owner/Documents/MCCAP/...` and ours
  shows the local user's profile path. **Before any release, set a neutral PDB path** (`/PDBALTPATH:%_PDB%`
  linker option, or strip) so a username doesn't ship. Tracked in PLAN Phase 7.
- Rule: diff every build's strings against the release before claiming "same as upstream".

## 2026-11-21 — Phase 2 QA: pending checks replayed into the next seed (blocker, caught before commit)
- Symptom (QA, code read): pending file keyed by server+slot, and in-session confirmation never fired.
- Root cause: apclientpp's `_receiveOwnLocations` defaults to false, so our own checks are marked done locally and
  the server echo never reaches `set_location_checked_handler`. Same address + slot name is common (localhost:38281),
  so seed N+1 would have received seed N's checks.
- Fix: `set_receive_own_locations(true)`; pending file keyed by seed (bound at slot connect); reconcile logic moved
  into `PendingChecks::Reconcile` with 7 scenario tests. A mutation check proved the tests catch a broken goal path.
- Rule: any persisted per-game state is keyed by seed, and every assumption about a client library is checked in its source.

## 2026-11-21 — Goal mission has no location
- Symptom (QA M1): goal resend on reconnect could never fire; `RetainOnly` dropped the final mission's ID first.
- Root cause: the apworld creates no "Complete" location for the goal mission (locations.py).
- Fix: goal persisted as its own `GOAL` flag and resent on every connect (StatusUpdate GOAL is idempotent).
- Rule: the goal is a status, not a location. Never model it as a check.

## 2026-11-21 — Pre-existing upstream bugs fixed in the fork
- `HaloAP_DLL/pipe_client.cpp` `bool completed[9]` was written/read at index 9: stack overwrite inside MCC whenever The
  Maw's completion is checked. Now [10] (header matched). Upstream PR candidate.
- `PipeServer::Send` was called from 3 threads without a lock (interleaved frames drop the pipe). Added `m_sendMutex`.
## 2026-11-22 — KillTracker counts by variant (ADR-003 amendment 2)
- `MissionKillTable` has a 5th field `hostileVariants` (generated); `OnEvent` counts only death/erase whose
  `var & 0xFFFF` is in it; the `squads` list is kept but unused for counting. Unknown variant = not counted.
- Why: migrated actors die in empty destination squads or enc/sq = -1; squad gating dropped ~half of a30/a50 kills.
- Native tests cover: migration-destination squad, enc/sq = -1, friendly variant inside a hostile squad, flood_infection,
  erase, scripted unit_kill. Rebuild the playtest package after any table change (`tools/package-playtest.ps1`).

## 2026-11-22 — Per-game goal flags (8.H2.7b)
- Symptom: QA 8.H2.6 M1: `MISSION_NAME_TO_INDEX[""]` inserted 0, so an H2-only seed sent GOAL for The Pillar of Autumn.
- Root cause: unchecked `operator[]` on slot_data names plus one global goal flag.
- Fix: `game_progress.{h,cpp}` (config by `.find`, per-game finals), `PendingChecks` `GOAL:<game>` flags, GOAL decided in `FlushPending`.
- Rule: never `operator[]` an unordered_map with a name from slot_data; a goal is "every enabled game's final", evaluated where the slot config is known.

## 2026-11-24 - Neutral release builds (PLAN 6.R)
- Symptom: a normal Release build embeds the builder's PDB path (user folder) and, in the launcher, wide strings holding
  `<profile>\...\thirdparty\...` (from __FILE__ in vendored headers).
- Fix: `mcc-ap/Directory.Build.props`, active only with `/p:HaloApNeutral=true`: linker `/PDBALTPATH:%_PDB%`, compiler `/d1trimfile:<solution dir>`.
  `tools/package-release.ps1` builds a copy of mcc-ap in %TEMP% (so other builds are never disturbed), then `tools/release_pack.py check`
  scans the binaries (any `<drive>:\Users\<name>`, ASCII and UTF-16, the current user name, "claude root") and fails the package.
- Rule: a release is only built through package-release.ps1; never ship binaries from mcc-ap/x64/Release.

## 2026-11-24 - Infection forms are counted by the launcher from SWARM messages
- `KillTracker::OnSwarm` (unique unit handle per run, ekf & 0x20 skipped, mission table swarmMax > 0), ID block `(200 + mission_no)`.
  Tables carry two trailing ints (killBasis, swarmMax) generated from data/h1/kill_basis.json.

## 2026-11-24 - Effect items: AP replays everything, and the "in mission" flag is not trustworthy
- Symptom (design, code read): non-idempotent items would repeat on every reconnect; the skull hook's in-mission flag is cleared by shell message 0x1, which may also be a plain unpause.
- Fix: per seed+slot cursor + in-flight file (effect_cursor), effects keep their own in-mission flag (load true; teardown 0xD / complete / quit false). ADR-005.
- Rule: any item with a side effect needs a persisted cursor keyed by seed+slot; never reuse a state flag whose clearing events are not all understood.

## 2026-11-25 - Native effect gateway (effects phase B)
- A hook whose purpose is to carry our code (the `cheat_spawn_warthog` evaluate) may skip the original; record it as an ADR exception, and make sure the engine's own epilogue still runs (here `0xacbfac(thread, 0)`, reached by the evaluate's tail `jmp`), or the HS loop never ends.
- Resolve such a target from the table that names it (HS function table: name string -> entry -> evaluate), then verify the body (bytes + call/jmp targets equal to unique signatures). A body signature alone is not unique: sibling cheats have the same 27 bytes with other rel32.
- Two threads, one request: a four-state slot (Idle/Requested/Running/Done) gives "at most one execution" and a safe timeout (cancel only from Requested). The detour takes no mutex that the teardown detour takes.
- Natives the engine exposes as `(handle, mask)` lookups return null for the wrong class: validate player -> unit -> biped -> alive -> not seated before every write, and read tag magazine counts before any ammo native (count 0 reads through a null pointer).

## 2026-12-02 - Every halo1.dll hook installs through obs::CreateHalo1Hook
- Symptom (user session): after a visit to Halo 3, MCC unloaded halo1.dll and mapped it again at the same base; the old Remove/Disable could not restore the unmapped image, MinHook kept the entries, and every CE hook failed with MH_ERROR_ALREADY_CREATED (checks, kills, effects dead for the session).
- Rule: any MH_CreateHook on a game-module target goes through the shared helper (same build, by PE stamp+size: remove stale entry and recreate; other build: refuse loudly); never a raw MH_CreateHook, and a new hook site is not done until it uses it.

## 2026-12-05 - Detours must not clobber registers a caller keeps live (Reach R10 crash)
- Symptom: Reach crashed after Nightfall and on an ONI Sword Base restart, in the HS cast table and later in the NVIDIA heap; no HaloAP frame on either stack.
- Cause: whole-program-optimised callers keep live values in volatile registers (R10) across a call to a small impl; our C++ detour clobbered them.
- Rule: hook HS-table evaluates or other indirect entries; the `hook-callers` gate (check_hook_callers.py + x64_liveness.py) must pass for every hook.

## 2026-12-05 - A joinable std::thread at exit = crash on quit
- Symptom: launcher crashed when MCC/the launcher exited. Cause: `apPollThread` never joined (std::terminate).
- Rule: threads are `haloap::ScopedThread`; every early-return path signals the thread to stop (SignalOnExit) or it hangs forever.

## 2026-12-06 - Logs, packaging, rooms
- The DLL console is teed to `%LOCALAPPDATA%\HaloAP\haloap_dll_<stamp>.log`; never ask the user to paste the console.
- The release-package gate checks, it does not rebuild the package: run `tools/package-release.ps1` after C++ changes.
- Start MultiServer rooms one at a time (host.yaml.tmp race).
