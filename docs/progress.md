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
