# Invader tag definitions (third-party copy)

The `*.json` files in this folder are the Halo Custom Edition tag struct definitions of **Invader**, copied unchanged
(content-identical; only line endings differ) from `src/tag/hek/definition/` of

- source: https://github.com/SnowyMouse/invader (local read-only clone: `upstream/invader`)
- commit: `20a23018f34cecb2fa33f046a6b2c29cd8341f34` (2026-11-04)
- copyright: Snowy (SnowyMouse) and Invader contributors
- license: **GNU General Public License, version 3 only** (see `upstream/invader/LICENSE.md` and `gplv3.txt`).
  Invader's licence file states content made *with* Invader is not subject to it; these definition files are part of
  Invader's source, so the GPLv3 terms apply to them.

Used by `tools/h1/tagdef.py` to compute field offsets; they are read, never edited. The copy exists so a clean clone
works without `upstream/` (which is gitignored). Refresh by recopying from the same folder and updating the commit above.

If this repository is ever published, keep this notice with the folder and check that GPLv3 terms are acceptable for
the combined work (or drop the copy and require `upstream/invader`).
