# halo2-expert lessons

## 2026-11-21 - zlib wrapper vs raw deflate
- Symptom: decompressing the chunk at 0x380 failed with "invalid stored block lengths" using wbits=-15.
- Root cause: chunks are zlib-wrapped (header bytes 28 15), not raw deflate; a quick probe with wbits 15 had already succeeded and I misread its label.
- Fix: use wbits=15 (scratch h2img.py; to be productised in tools/h2/maplib.py).
- Rule: probe all of raw/zlib/gzip and print which one matched before building on it.

## 2026-11-21 - sequential chunk parse silently misses stored chunks
- Symptom: 07a, 06b, 08a stopped after ~500 chunks at an "incorrect header check".
- Root cause: the file mixes zlib chunks with stored chunks (negative size in the EOF chunk table); walking the stream sequentially cannot tell them apart.
- Fix: read the EOF chunk table and treat size<0 as stored.
- Rule: reconstruct from the index table and assert the result length equals the header's size field for every map.

## 2026-11-21 - hand-computed hex-to-decimal in a report was wrong twice
- Symptom: two decompressed sizes in the draft report did not match their hex.
- Fix: corrected in docs/research/h2-scoping.md. Rule: generate numbers in tables by script, don't convert by hand.
