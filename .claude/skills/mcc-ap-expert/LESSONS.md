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
