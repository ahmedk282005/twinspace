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

## Phase 3 – skill, AGENTS.md, permissions (2026-12-01)
Wrote `.claude/skills/build-twin/SKILL.md` (SPEC §5, plus a self-check step after bundling, now also in SPEC §5 step 8),
`AGENTS.md` (§8) and `.claude/settings.json` (§6: `python3 tools/twin.py`, `open`/`xdg-open spaces/…`, Read/Edit in `spaces/`).

Viewer adjusted for the Artifact page rules: `color-scheme: dark` in the dark blocks, `height: 100%` instead of `100vh`.
The sample room was published once as a private test artifact: https://claude.ai/artifact/Rjp3xnUFHe9g7w41pB6FzV

Tested with headless Claude Code (`claude -p`, Opus 5.5), where anything not pre-allowed is refused and reported:
1. "make a twin of my room" with no photos → 6 turns, **0 permission denials**; made `spaces/my-room`, opened the
   photos folder in Finder, asked for photos + optional floor plan, then stopped and waited. (`spaces/my-room` kept for Phase 4.)
2. Full run on 8 eye-level renders of the sample room, no measurement → 16 turns, 64 s, **0 denials**. Result vs. the
   hand-written sample: room 3.6 × 4.2 m estimated exactly (ceiling 2.5 vs 2.6); 11/11 objects found, all on the right wall,
   all facing the right way; door and window on the right walls. Biggest error: bed 1.7 × 2.1 × 0.9 m instead of
   1.4 × 2.05 × 0.5 (counted the headboard in the height) → the skill now says a bed's `h` is the mattress top.
   Rendered photos are much easier than real ones; Phase 4 is the real test.

Needs Ahmed: open the test artifact link in the Claude desktop app and find the "install as app" option (what is it
called exactly? does the 3D view load there?). Then the skill's wording in step 12 gets the real steps.
