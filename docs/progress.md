# Progress log

What was built, how it was checked, and what's still open. Newest at the bottom.

## Phase 0 – plan review (2026-12-01)
- SPEC tightened after review (bundle marker safety, size limits after rotation, walls built outward,
  check writes only when changed, plain wall names, overlapping openings, name validation, sample marked estimated).
- Added: optional floor plan (`plan/`), and the "make it an app" step via Claude Artifacts (SPEC §5 step 12).

## Phase 1 – viewer + bundle (2026-12-01)
Built `viewer/template.html` (SPEC §7) and `tools/twin.py bundle`.

Checked with headless Chrome (WebGL through SwiftShader), screenshots compared with `docs/target-look.png`:
- sample room renders; cutaway hides the near walls, checked from the south-east and the north-west;
- click on the bed in 3D → outlined, panel shows size, position ("against the east wall (right of the
  window wall), 0.90 m from the north wall (window wall)") and facing; click in the list → same;
- light and dark theme; at 500 px wide the panels move below the 3D view, no sideways scroll
  (headless Chrome can't go narrower than 500 px);
- `viewer/template.html` opened directly → "This is the empty template…", title "TwinSpace";
- broken scene data → plain message; Three.js unreachable → "The 3D library couldn't load…", panels still work;
- a test room with all 24 types (incl. an unknown type, overlapping door and window) → every builder recognisable.

Needs Ahmed (can't be done headless): double-click `spaces/example-room/twin.html` in Finder, try Safari
and Chrome, drag to orbit, pinch-zoom on a trackpad.

## Phase 2 – check, new, prepare, tests (2026-12-01)
`tools/twin.py` now has `new`, `prepare`, `check`, `bundle` (bundle runs check first). `tests/test_twin.py`: 54 tests, all pass,
none skipped on macOS. Run with `python3 -m unittest`.

Findings while building:
- `sips` does **not** turn phone photos upright: it keeps the pixels as they are and copies the EXIF
  orientation tag. `prepare` reads the tag itself (standard library), turns the pixels with `sips -r`/`-f`,
  and sets the tag to 1. Tested with a synthetic "rotate 90°" JPEG decoded back to pixels.
- SPEC contradiction fixed: a window's bottom could be up to ceiling − 0.3 m, but its top had to be
  ≥ bottom + 0.3 and ≤ ceiling − 0.05. The bottom limit is now ceiling − 0.35 m (SPEC, tool and viewer).
- `prepare` clears old copies in `work/` first, so Claude never looks at photos that were removed, and keeps
  photos with the same base name apart (`IMG_1.jpg`, `IMG_1-2.jpg`).
- Real HEIC (made by sips) → JPEG works.

Manual checks: `check example-room` → OK, no warnings, file untouched; `new test-room` → folders + notes;
`prepare` with no photos → plain error; `git status` never lists `spaces/test-room`.

Needs Ahmed: run `prepare` once on two real iPhone photos (portrait and landscape) and look at `work/`.
