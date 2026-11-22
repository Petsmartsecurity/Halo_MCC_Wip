# Phase 8 step 8.H2.1 - read-only Halo 2 MCC cache reader

## Built
- `tools/h2/maplib.py` (stdlib only): `H2Map(path)` opens `rb`, parses `daeh` v13 header, EOF chunk table, inflates zlib/stored
  chunks into `.image`, parses tag index + names. API: `.tags`, `.find(cls, name=None)`, `.scnr()`, `.reflexive(tag, off)`,
  `.elements(tag, off, size)`, `.cstr(abs)`; pure helpers `parse_chunk_table`, `inflate_chunks`; scnr offset constants.
- `tests/test_h2_maplib.py`: 3 synthetic chunk tests (incl. stored/negative chunk, past-EOF, oversize) + 1 golden test over all 15
  campaign maps (image size = hdr+8, tag count = hdr+0x20, one scnr, name = hdr+0xD0, id = index scenario id, squad groups/squads/zones
  per h2-scoping 4.1, 1,807 squads total, `elements()` length). Skips with a message if the maps dir is absent. ~4 s total, one map in memory at a time.
- `tools/shared/build_fingerprint.py` + `data/build_fingerprint.json`: added 15 `h2map:<stem>` entries (campaign maps only, glob
  `[0-9][0-9][ab]_*.map`). Existing entries unchanged (diff = pure addition after the `halo4`/`exe` blocks; file kept LF).
- `run-gates.ps1` needed no change (`unittest discover -s tests` picks up `test_h2_maplib.py`).
- REGISTRY row added; SKILL Verified section, LESSONS (2 entries) and PLAN tick (8.H2.1) done.

## Gates
All PASS (unit-tests, build-fingerprint, hook-patterns, hardcoded-offsets, ce-symbols, h1-catalog, apworld-killdata, launcher-killmap, mod-build, native-tests, apworld-tests).

## Sources cited in code
upstream/Reclaimer `Halo2/Config/CacheFile.config.cs:66-90` (MCC header offsets), `Halo2/CacheFile.cs:137-147,186-192,256-267` (index, names, entries),
`Halo2/MccCompressedCacheStream.cs:42-56`, `Halo2/TagAddressTranslator.cs:14,24`; upstream/Assembly `Plugins/Halo2MCC/scnr.xml:1608,1613,1726`.
No code copied.

## Deviations / open questions
- Test import: both `tools/h1/maplib.py` and `tools/h2/maplib.py` are named `maplib`; the h2 test loads via importlib as `h2_maplib` (first run broke test_h1_enum; lesson logged).
- Stored chunk: Reclaimer adds 2 to a stored chunk's address (`MccCompressedCacheStream.cs:56`); we do not (on 06b the next chunk begins at offset+|size|). The 06b stored chunk
  (image 0x37c0380..+0x40000) is before the tag index and holds no tag data, so tag results are unaffected; its bytes are unverified (U).
- Game-agnostic code: none worth lifting (H1 reflexive is `{count,ptr,0}`, H2 is `{count,offset}`); h1 code not touched.
- Tag offsets: header mask at +0x2D0 is 0, so tag/reflexive offsets are index-relative; if a future map had a nonzero mask the reader would need `index_off - mask`.
