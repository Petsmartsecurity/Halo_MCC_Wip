# Phase 2 QA review (launcher queue, parsers, ADR-002, tooling)

Reviewer: Opus QA subagent, 2026-11-21. Read-only. No AP server was contacted and the MCC install was not modified.
Scope: the uncommitted `mcc-ap/` diff (feature/killsanity), plus `tools/shared/ghidra/DumpSig.java`, `tools/shared/ghidra_sig.ps1`,
`tools/build-native-tests.ps1` and the `KNOWN_AMBIGUOUS` change in `tools/shared/check_mod_patterns.py`.

**Counts: 1 blocker, 2 major, 7 minor in scope. Separately, 2 pre-existing upstream issues (1 major, 1 minor).**

What I verified myself:
- `sigscan.py` on halo1.dll (build 2025.08.16): the new 42-token `kGameWonPattern` matches only at RVA `0xac3854`.
  The old 31-byte prologue matches at `0xac3854` and `0xd57cb0`.
- `check_mod_patterns.py` on the install: 0 failing signatures. `load_level_solo` has no remaining reference in `mcc-ap/`
  (only `upstream/`, the docs, and a stale `data/pattern_check_2025.08.16.txt`).
- apclientpp behaviour, read from `thirdparty/apclientpp/apclient.hpp`; see B1 and M1.

---

## Blocker

### B1. Each session's checks stay in the pending file and get replayed into the next seed that uses the same server and slot name
- **Where:** `HaloAP_launcher/pending_checks.cpp:12-22` (file key = FNV(uri + "\n" + slot), with no seed), `ap_bridge.cpp:100-108`
  (the file loads in `Start`, before the seed is known), and `ap_bridge.cpp:131` together with `apclient.hpp:850-855` and `:1589`.
- **Evidence:**
  1. `_receiveOwnLocations` defaults to `false` (`apclient.hpp:1849`), and nothing in the launcher calls `set_receive_own_locations`.
     In that mode, `LocationChecks()` inserts the IDs into `_checkedLocations` locally (`:850-855`). When the server's RoomUpdate
     echo arrives, `_checkedLocations.emplace(location).second` is false (`:1589`), so `_hOnLocationChecked` **never fires for our
     own checks**. As a result, `OnLocationChecked` never confirms anything the launcher sent. The only confirmation path is
     `get_checked_locations()` at the next slot connect. In practice the pending file holds every check sent this session until
     the launcher next connects.
     The stage report assumed the echo would arrive. It does not, because of this client-library behaviour.
  2. The file name has no seed in it. The default server is `ws://localhost:38281` (`main.cpp:53`), which every local game uses,
     and archipelago.gg recycles room ports. If the next game the user plays on the same address with the same slot name is a
     new seed, `OnSlotConnected` loads last session's list. `RetainOnly(slotLocs)` keeps them all, because this world's location
     IDs are fixed across seeds. `FlushPending` then sends them as real checks. That releases items in the new multiworld for
     locations the player never reached there.
  3. The Phase 6.2 plan (local MultiServer, throwaway slots) hits this on the second run.
- **Fix:** both parts are needed.
  - (a) Key the file by the seed. `get_seed()` is available after RoomInfo; the seed name also arrives in the `Connected` packet.
    Load the file in `OnRoomInfo` / `OnSlotConnected` instead of `Start`. Checks queued before the first connect can stay in
    memory: `main.cpp` refuses to launch MCC until the slot connects, so none can exist in practice.
  - (b) Call `m_client->set_receive_own_locations(true)` before connecting. `OnLocationChecked` then receives the server echo
    and pending entries clear during the session. In that mode `get_checked_locations()` holds server-confirmed IDs only,
    which is what `OnSlotConnected` already assumes.
  - Also delete or ignore files for other seeds, so they don't accumulate.

## Major

### M1. GOAL does not survive a restart, contrary to the stage report: the "final mission still pending" re-send can never fire
- **Where:** `ap_bridge.cpp:363` (`RetainOnly`) runs before the goal test at `ap_bridge.cpp:370-373`. See also `apworld/halo_mcc/locations.py:28`.
- **Evidence:** the apworld never creates a `"<final mission> Complete"` location (`if level != world.final_mission`). So the final
  mission's `COMPLETION_LOCATIONS[fm]` is never in `missing ∪ checked`. That has two consequences:
  - `RetainOnly` always drops it from the pending set before `IsPending(COMPLETION_LOCATIONS[fm])` is evaluated.
  - `get_checked_locations().count(COMPLETION_LOCATIONS[fm])` can never be true.

  Both goal branches are dead code. The only GOAL path left is `m_goalRequested`, which lives in memory only.

  Failure case: the player beats the final mission, the socket is down or reconnecting at that moment, and then MCC closes.
  The launcher exits about 2 s later (`main.cpp:309-376`). The goal is lost. The next launch cannot recover it, and the player
  has to replay the final mission. The stage report says "It survives a restart because the final mission's location stays
  pending", which is false.
- **Fix:** persist the goal as its own flag (for example a `GOAL` line in the seed-keyed pending file, or a separate bool),
  set it in `HandleDllMessage`, and clear it only after `StatusUpdate(GOAL)` has gone out while connected. A cheaper,
  partial fix is to evaluate the goal test before `RetainOnly`, but because the ID is never a slot location, a separate flag
  is the honest design. Add a unit test for it (see m5).

### M2. The glue that holds both bugs above (APBridge reconciliation) has no test
- **Where:** `mcc-ap/tests/test_pipe_protocol.cpp`. Only the parsers and `PendingChecks` are tested.
- **Evidence:** B1 and M1 are both in `OnSlotConnected` / `OnLocationChecked` logic and in assumptions about apclientpp,
  none of which is exercised. The `RetainOnly` test at `test_pipe_protocol.cpp:92-99` even encodes "the goal mission is
  dropped" as desired behaviour, without checking that the goal is still sent.
- **Fix:** move the reconnect reconciliation into a pure function, for example
  `Reconcile(PendingChecks&, checked, missing, finalIdx, goalFlag) -> {toSend, sendGoal}`, and test it. Cover: goal after a
  restart, a stale seed, a final mission that is not a location, an empty missing list, and a disconnect while in flight.
  Phase 6.2 should include a test where a second seed reuses the same uri and slot.

## Minor

### m1. "Completion only updates on server confirmation" is not what the code does, and that is fine
- **Where:** `ap_bridge.cpp:251-256`.
- **Evidence:** `SendLocation` still inserts into `m_checkedLocations` and calls `SendCompletionState()` as soon as the check is
  queued, even offline. The DLL's final-mission unlock (`item_handler.cpp:65-80`, which needs all 9 other missions
  `m_missionCompleted`) updates immediately, as it did upstream.
- **Offline compared with upstream:** strictly better. Upstream's `SendLocation` returned early when not slot-connected,
  dropping both the check and the completion update.
- **New behaviour:** RoomUpdate checks from other sources (`!collect`, or a second client on the slot) now mark missions
  completed, which can unlock the final mission. That seems correct, but it should be documented.
- **Fix:** none needed. Correct the description in `phase2-launcher.md` and in the orchestrator brief.

### m2. A disconnect during the flush can confirm unsent checks (narrow edge)
- **Where:** `ap_bridge.cpp:358-359` together with `apclient.hpp:847-855` and `:1490-1501`.
- **Evidence:** if `LocationChecks` ever runs while apclient's state is not `SLOT_CONNECTED`, the IDs go into `_checkQueue`
  and are also marked locally checked. On the next `Connected`, apclient sends the queue before calling our handler, and
  `get_checked_locations()` already contains those IDs, so we `Confirm` them without a server acknowledgement. Today
  `m_slotConnected` and apclient's state flip together on the poll thread, so I could not construct a trigger.
  Fix B1(b) removes this case entirely.
- **Fix:** covered by B1(b).

### m3. Pending-file writes are not durable and failures are silent
- **Where:** `pending_checks.cpp:60-77` and `:38-40`.
- **Evidence:** `Add` and `Confirm` ignore `Save()`'s return value. There is no `FlushFileBuffers`, so a power loss can leave an
  empty or partial file; a process crash is fine. A read-only launcher directory (Program Files) loses persistence with no
  warning.
- **Fix:** log once when `Save` fails. Optionally flush before the rename.

### m4. Cosmetic behaviour change for valid CHAPTER messages
- **Where:** `ap_bridge.cpp:205`.
- **Evidence:** upstream used the raw text, so `"CHAPTER: 3"` or `"CHAPTER:03"` produced no match. Now both map to `:3`.
  This is harmless and slightly more permissive. Every other valid message type behaves exactly as upstream.
  `LOCATION_CHECKED: 12abc` used to send 12 (`stoll`) and is now rejected, which is the intended change.
- **Fix:** none.

### m5. Test gate details
- **Where:** `tools/build-native-tests.ps1:8-13` and `test_pipe_protocol.cpp:102`.
- **What is sound:** I found no false-PASS path. The `&&` chain stops on a `cl` failure and returns non-zero; `/WX` is on;
  the runner seeds `$LASTEXITCODE = 1`.
- **Gaps:**
  - The test exe has no timeout, so a hang blocks the gate.
  - The fixed temp file name `%TEMP%\haloap_test_pending.txt` collides if two runs overlap.
  - Untested: a `Save` failure, and a `Load` on a file with CRLF line endings (it works, because `Trim` strips `\r`, but
    nothing tests it).
- **Fix:** use a unique temp name and add a timeout via `Start-Process -Wait` with a timer. The important missing tests are under M2.

### m6. DumpSig.java can under-wildcard bytes that move between builds
- **Where:** `tools/shared/ghidra/DumpSig.java:34-55`.
- **Evidence:** the script wildcards an operand when it is an address, relative, has a reference (there are none under
  `-noanalysis`), has `getAddress(op) != null`, has a RIP register object, or renders as `[0x<in-image>]`. Missed or
  uncertain forms:
  - **(a)** `MOV r64, imm64` holding an absolute address (`48 B8+r imm64`, which carries a base relocation). The operand is a
    scalar with no brackets and no references. It is only caught if Ghidra's `getAddress(op)` treats the scalar as an
    address, which I did not confirm.
  - **(b)** Image-relative disp32 in SIB forms, as used by MSVC switch jump tables
    (`mov ecx,[rdx+rax*4+0x00ABCDEF]` with `rdx=__ImageBase`). The displacement is an RVA. It is not RIP-relative, and
    `[0x...]` does not match because a register is present. Even an absolute check would fail, because the value is below
    the image base.
  - **(c)** Immediates such as `sub rsp,0x140` and struct offsets stay fixed. That is inherent and acceptable.
- **Risk:** a missed form fails closed. The gate then reports MISSING after an update; it does not produce a wrong match.
- **Over-wildcarding (harmless):** rel8 `Jcc` and `JMP` are wildcarded by `isRelative`. Only the ModRM byte would be at risk,
  and in the dumped signature `05` stayed fixed.
- **Other issues:**
  - The script stops silently if disassembly runs out before `count` instructions.
  - An RVA that fails to disassemble prints an empty signature.
- **Fix:** also wildcard every byte covered by an entry in the PE `.reloc` table (parse `IMAGE_DIRECTORY_ENTRY_BASERELOC`),
  which reliably covers (a). For (b), wildcard the displacement of any `[reg+reg*s+disp32]` whose disp falls inside
  `[0, SizeOfImage)`. Print a WARN when fewer than `count` instructions were decoded.

### m7. Stale text left after ADR-002
- **Where:** `tools/shared/check_mod_patterns.py:3-4`, `data/pattern_check_2025.08.16.txt:2`.
- **Evidence:** the docstring still says known-ambiguous patterns "are reported as WARN until PLAN 2.3". The old pattern report
  still lists `load_level_solo` as AMBIGUOUS.
- **Fix:** update the docstring and regenerate (or label) the data file.

## Pre-existing upstream issues (outside Phase 2, flagged because they touch the same paths)

### P1 (major). DLL stack write past the end of an array on `COMPLETED:` containing index 9
- **Where:** `HaloAP_DLL/pipe_client.cpp:240-256`.
- **Evidence:** `bool completed[9] = {};` is followed by `if (idx >= 0 && idx < 10) completed[idx] = true;`. Then
  `setMissionCompletions` reads `completed[0..9]` (`item_handler.cpp:60-63`). The launcher sends index 9 whenever The Maw's
  completion (110000) is checked, which happens on every seed where The Maw is not the goal. That is undefined behaviour
  inside MCC.
- **Fix:** `bool completed[10]`, and match the declaration `item_handler.h:22`. This is a one-line upstream PR candidate.

### P2 (minor). `PipeServer::Send` is called from three threads with no lock
- **Where:** `pipe_server.cpp:70-117` (`PIPE_TYPE_BYTE`), callers at `ap_bridge.cpp:63,66,80,86,406`.
- **Evidence:** the pipe thread (`SendLocation` → `SendCompletionState`), the poll thread (`OnItemsReceived`, `OnSlotConnected`)
  and the main thread (`ReplayBufferedItems`) can write length+body frames at the same time. Interleaved frames make the DLL
  log "bad message length" and drop the pipe.
- **Also:**
  - `SendCompletionState` holds `m_checkedMutex` across a blocking `Send`.
  - `SetSendToDll` writes a `std::function` while the poll thread may read it (`main.cpp:158`).
- **Lock order:** checked. There are no nested acquisitions except item→checked in `ReplayBufferedItems`, and no reverse
  path exists, so there is no deadlock.
- **Fix:** add a send mutex inside `PipeServer::Send`. Set the DLL sender before starting the poll thread, or guard it.

## Thread map (for the record)
- **Pipe server thread:** `HandleDllMessage` → `SendLocation`. It takes `m_pendingMutex`, then `m_checkedMutex` (each
  released before the next is taken), sets the atomic flags, and calls `SendCompletionState` → `pipe.Send`. It never
  touches `m_client`, which is correct.
- **Poll thread:** `Poll` → `apclient.poll()`, which fires `OnSocket*`, `OnRoomInfo`, `OnSlotConnected`, `OnItemsReceived`
  and `OnLocationChecked`. After that it calls `FlushPending`. `m_inFlight` is touched only here. The order of the flush
  flag and the `Add` call cannot lose a check.
- **Main thread:** `ReplayBufferedItems` and `SetSendToDll`.
- **apclientpp timing:** `_checkedLocations` and `_missingLocations` are filled from the `Connected` packet before
  `_hOnSlotConnected` runs (`apclient.hpp:1492-1517`). `_hOnLocationChecked` fires after the slot-connected handler with
  the full server `checked_locations`, and on RoomUpdate only for IDs not already known locally (see B1).
