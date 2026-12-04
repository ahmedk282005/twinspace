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
The sample room was published once as a private test artifact (deleted on 2026-12-02 after Ahmed tested it).

Tested with headless Claude Code (`claude -p`, Opus 5.5), where anything not pre-allowed is refused and reported:
1. "make a twin of my room" with no photos → 6 turns, **0 permission denials**; made `spaces/my-room`, opened the
   photos folder in Finder, asked for photos + optional floor plan, then stopped and waited. (`spaces/my-room` kept for Phase 4.)
2. Full run on 8 eye-level renders of the sample room, no measurement → 16 turns, 64 s, **0 denials**. Result vs. the
   hand-written sample: room 3.6 × 4.2 m estimated exactly (ceiling 2.5 vs 2.6); 11/11 objects found, all on the right wall,
   all facing the right way; door and window on the right walls. Biggest error: bed 1.7 × 2.1 × 0.9 m instead of
   1.4 × 2.05 × 0.5 (counted the headboard in the height) → the skill now says a bed's `h` is the mattress top.
   Rendered photos are much easier than real ones; Phase 4 is the real test.

Checked by Ahmed (2026-12-02): the test artifact's 3D room loads in the Claude desktop app, and the option is
**Share → Install as app**. SPEC §5 step 12 and the skill now give those exact steps.

## Phase 4 – first real twin (2026-12-02)

Ahmed made a twin of his room in a separate user session (9 photos, no measurement, Opus 5.5). His feedback:
the wardrobe should stand in the corner against the wall, the pull-up station looked wrong, and the bed and sofa
looked massive and out of proportion (also in the earlier e2e test twin), while the sample room looked fine. His
session moved the wardrobe into the corner and narrowed the room to 2.8 m; it couldn't fix the drawings.

Fixes (in TwinSpace, not in his scene):
- Viewer: bed and sofa redrawn in proportion at any size. Rounded mattress, cushions and pillows (`RoundedBoxGeometry`),
  short legs, a low frame, a lower headboard on single beds, thinner sofa arms and back cushions. `fitness` now
  picks its look from its size: pull-up/dip tower, bench, treadmill or rack. Checked with screenshots of his
  room, the sample room and a test scene with every shape.
- `check`: new wall-gap warning when an object's back is 2–15 cm from a wall, with the `at` that puts it against
  the wall (SPEC §4, plus 1 test, so 55 tests now).
- Skill: corner pieces touch both walls, and if they don't fit, fix the room size; the fitness shapes; don't try to
  screenshot the 3D view.

Second correction from Ahmed: the bookcase next to the window faces west (against the east wall), not south from
the window wall; turning it moves the bed and the pull-up station towards the door. His session fixed the scene.
Lesson in the skill: find a photo of each piece's front before choosing its wall, and treat a guessed overlap as a
sign that something is turned the wrong way.

Needs Ahmed: reload `spaces/my-room/twin.html` and say whether the bed, sofa and pull-up station look right now. Then
a fresh run from scratch would show whether the skill gets the wardrobe corner right first time.

Ahmed confirmed: the bed and sofa look right now.

Fresh run from scratch (headless, Opus 5.5, his 9 photos copied to a temporary space and deleted afterwards, no
measurement): 17 turns, 97 s, 0 prompts. All 13 objects found, all on the right walls and facing the right way:
the wardrobe in the corner, the bookcase against the east wall facing west. Room 2.8 × 4.5 m against his corrected
2.8 × 4.6. So the two lessons now work the first time. The same test with Sonnet and Haiku is in
`docs/model-tests.md`.

## Phase 5 – README, model tests (2026-12-02)

Ahmed confirmed the pull-up station looks right. He's skipping the tape measurements and the second room (kitchen)
for now.

- `docs/model-tests.md`: Opus 5.5, Sonnet 5.5 and Haiku 5.5 on his room, from scratch, compared with his corrected
  twin (not a tape-measured reference, as the file says).
- `README.md` rewritten for people making a twin: what you need, the steps, photo tips, which model (only what was
  tested, one room), privacy, limits, and a short developer section. The screenshot is the sample room
  (`docs/sample-room.png`), not his room. I checked every step in it against the skill.

Open (Ahmed, later): tape measurements and the kitchen for the model tests.

Published (2026-12-02): MIT license added, history checked (no private email, secrets or private rooms), repo made
public on GitHub.

## Phase 6 – rooms that aren't rectangles (2026-12-02)

Ahmed asked why rooms had to be rectangles and agreed to this phase.

1. **SPEC first:** optional `room.outline` (corners, straight north–south/east–west walls, numbered walls),
   doors and windows on wall numbers, "north" = the longest wall facing north. Angled walls and sloped
   ceilings stay out (listed under "Later" in PROMPTS.md).
2. **`check`:** cleans the outline (closing corner removed, crooked walls under 2 cm straightened, dropped
   with a reason for <4 corners, angled walls, walls under 5 cm, crossing or folding walls, not starting at
   0); sets width/length from it; removes an outline that is just the rectangle (mapping wall numbers to
   names); openings by number or name; "sticks out of the room" warning (7 × 7 point grid); wall-gap now
   measures to the nearest wall behind the object. 11 new tests, 66 in total.
3. **Viewer:** one code path for every room. Floor and plinth extruded from the outline (plinth grown
   outward wall by wall), one wall per outline wall, corners closed (east–west walls lengthened at outside
   corners, shortened at inside ones), labels on the main wall facing each way, positions described by the
   nearest wall, "at its widest, not a rectangle" in the room panel. Short walls (<1 m) are hidden with both
   neighbours so a niche side never stands alone. Checked with screenshots of an L-shaped room and a room
   with a window niche from the south-east and north-west, with selections, and the sample room (unchanged).
4. **Skill:** step 6 inventory now includes the room's shape (and asks for a floor plan if it isn't a
   rectangle); step 7 explains `outline` with two examples. Headless Opus run on Ahmed's photos: 116 s,
   0 prompts. It noticed that both windows sit in deep wall openings and, correctly, kept the walls flat
   (those are thick walls, not floor-level niches) and said so in the notes. Room 2.5 × 4.5 m this time
   (2.8 × 4.6 before): the width varies between runs without a measurement.
5. README limits updated.

## Improvement loop (2026-12-02, overnight)

Ahmed asked me to keep improving TwinSpace on my own. The list of ideas and their status is in
`docs/ideas.md`.

- **From above and Sizes** (SPEC §7): two toggle buttons in the top bar. From above: camera straight down
  (narrow 12° view so walls barely lean), window wall at the top, no turning, no cutaway, ceiling lights
  hidden, sizes on. Sizes: each wall's length on the floor just inside it. Reset view leaves the view
  from above. Checked with screenshots: sample room and L-shaped room from above, sizes in 3D, phone width
  (500 px). README and skill step 10 mention both.
- **Resting warning** (SPEC §4): `check` warns when something above the floor floats 1–15 cm above or sinks
  into the furniture under it, giving the right `elevation`, and when a monitor, box or plant hangs in the
  air with nothing under it. Wall-mounted things (TV, shelf) aren't flagged. 1 new test (66). The sample
  and Ahmed's room pass without warnings.
- **Deep windows** (SPEC §3/§4/§7): optional `depth` on windows (0.06–0.8 m; removed from doors with a
  warning). The viewer sets the glass back by that much and draws the opening's sides, head and the part
  under it as thick wall, with a deep sill. Skill step 7 explains when to use it (a thick wall with a deep
  sill, as in Ahmed's room) and that it isn't a niche. 1 new test (67). Checked with a screenshot of a test
  room shaped like Ahmed's.
- **Door swing** (SPEC §3/§4/§7): optional `hinge` on doors (`left`/`right`, seen from inside). The viewer
  draws the swing as a thin quarter circle and the open door's line on the floor; `check` samples the
  quarter circle and warns when furniture is in the way. Skill step 7 tells Claude to set the hinge only
  when a photo shows it (handle on the other side). 3 new tests (70), including doors on the south and west
  walls where "left" runs in opposite directions. Checked from above and in 3D with a cabinet blocking the
  door.
- **From above fixes:** long rooms were cropped (the zoom-out limit stopped the camera), now lifted while
  looking from above; wall labels move just outside the room so they don't cover the sizes. Reset view
  returns to the 3D view with labels back in place.
- **Inside view** (SPEC §7): a third view button. The camera stands 35 cm into the room in the first door at
  1.6 m, looking at the room's centre, 62° lens, with a ceiling shown only in this view (lit softly so it
  isn't a dark band). Views are one setting now (3D, from above, inside), so only one button is pressed.
  The header wraps on phones. Checked: the sample room, Ahmed's room (it looks very much like his photos
  from the door) and the L-shaped room, at desktop and phone width.
- **Facing-the-wall warning** (SPEC §4): `check` warns when something with a front (a bookcase, wardrobe,
  bed, sofa, TV, …) faces straight into the wall it's touching, and names the `rot` that faces away from
  it. This catches exactly the bookcase mistake from Phase 4. The nearest-wall search is now shared by the
  wall-gap and facing warnings. 1 new test (71); the sample, Ahmed's room and the test rooms pass.
- **Viewer smoke test** (`tests/test_viewer.py`, SPEC §9): opt-in (`TWIN_VIEWER_TESTS=1`, needs Chrome and
  internet). 11 unusual rooms, every button and every object clicked, fails on any JS error or if the view
  never loads. All pass (about 20 s). Checked that it really fails: a page with an injected error was
  reported. CLAUDE.md's working rules now say to run it after viewer changes.
- **Floor plan picture** (`twin.py floorplan`, SPEC §4): an SVG floor plan made offline from the scene:
  walls as a thick band, windows (deep ones as notches), doors with their swing, furniture footprints with
  a thicker front edge, rugs dashed, things above the floor lighter, wall lengths and wall names outside the
  walls, a 1 m scale bar and a numbered list. `bundle` writes it too, so it always matches the twin.
  Numbers that would sit on each other (boxes on a wardrobe) move apart; side walls under 0.5 m get no length.
  5 new tests (77). Checked by rendering the sample, Ahmed's room, the L, the niche and the deep-window rooms.
- **Ceiling height with Sizes** (SPEC §7): a floor-to-ceiling line with "2.60 m high" in the room corner
  farthest from the camera, moving as you turn the room, hidden From above. Checked in 3D, From above and
  Inside on the sample and the L room; the viewer smoke test passes.
- **Scale warning** (SPEC §4): for estimated rooms, `check` compares doors (width, height) and beds (length)
  with their standard sizes. An unusual one means the whole room is probably drawn too big or too small, and
  the warning says by about how much. Skill step 8 says to scale the room and everything in it together.
  This targets the 2.5 vs 2.8 m width drift seen in Phase 4. 1 new test (78); no false alarms on the sample,
  Ahmed's room or the test rooms.
- **Floor area and free floor** (SPEC §7 room panel, §4 floorplan title): "Floor 15.1 m², about 9.7 m² free".
  Free = grid points not under furniture standing on the floor (rugs and ceiling lights don't count). The grid
  is 5 cm, coarser for big rooms (≤ ~40 000 points; a 40 × 50 m hall takes 0.3 s in Python). The viewer
  and twin.py compute it the same way, and the viewer smoke test now checks that they agree for all 11
  test rooms. 1 new test (79). Sample 15.1/9.7 m², Ahmed's room 12.9/6.5 m².
- **Links to a view** (SPEC §7): `twin.html#plan` / `#inside` opens in that view; the buttons keep the
  address in step (replaceState, skipped silently where not allowed). Checked in headless Chrome
  (open with #plan → From above pressed; Inside → #inside; Reset → no hash), plus a new smoke-test case.
- **Reach warning** (SPEC §4): `check` walks the floor from every door (40 cm passages, chairs and rugs
  ignored, wall shelves above 0.5 m ignored) and warns when 1 m² or more of walkable floor can't be
  reached, or when something stands right inside the door. This catches furniture placed across the room.
  No false alarms on the sample, Ahmed's room or the test rooms; 0.3 s for a 40 × 50 m hall with 200 objects.
  1 new test (80).
- **README pictures**: new 3D picture (Sizes on, bed selected, ceiling height, free floor) and the floor
  plan picture. The sample door now has a hinge, so both show a door swing. The floor plan's subtitle is now
  two lines and the plan is at least 560 px wide (the subtitle ran off narrow rooms).
- **Gaps to the walls** (SPEC §7): with Sizes on, the selected object shows orange lines with distances
  to the nearest wall on every side it doesn't touch, which answers "how much room is beside the bed?". The
  nearest-wall search is now one function shared with the selection text. Checked in 3D and From above.
  The smoke test caught a startup-order bug when opening with `#plan`; it's fixed and the test passes.
- AGENTS.md and SPEC §9 list the viewer smoke test and the new checks.
- **Escape clears the selection** (SPEC §7); the smoke test presses it.
- **End-to-end check with all new warnings** (headless `claude -p`, Opus 5.5, Ahmed's 9 photos, no
  measurement, local test space deleted afterwards): the twin came out with the same layout as Ahmed's
  room, 2.8 × 4.3 m (his earlier runs: 2.8 × 4.6 m). The model used `depth` for both deep windows and
  set a door `hinge`. It fixed the one warning (pull-up tower in the door's swing) by itself, with a
  sensible reason, and mentioned the floor plan. No false alarms from the facing, scale, reach or
  resting warnings.

## Offline twins and `look` (2026-12-02, Ahmed's decisions)

- **Twins work without internet** (SPEC §4 bundle, §7): Three.js 0.160.0 is in `viewer/vendor/` exactly as
  published (MIT licence included). `bundle` puts each file into `twin.html` as an inline module that hands
  its exports to `window.__twinLib`. It uses no `data:` or `blob:` URLs, so the file is still a valid Artifact. The
  template falls back to jsDelivr when the library isn't in the file. `twin.html` is now about 780 KB.
  Checked with Chrome's DNS blocked: the sample opens fully. This surfaced a real bug: the viewer's start
  had relied on the library loading slowly, so start-up now runs at the end of the script.
- **`twin.py look <name>`** (SPEC §4): bundles, then takes `3d.png`, `above.png` and `inside.png` in a
  headless Chrome/Chromium/Edge into `spaces/<name>/look/` (gitignored). About 7 s. With no browser it says
  so plainly, and the skill falls back to reading the scene. Skill step 9 now looks at the pictures next to
  the photos (at most three rounds of fixes). CLAUDE.md: "no internet calls in tools/"; a local browser is fine.
- Tests: library inlining (import/export rewrite, damaged vendor files, missing vendor), `look` with no
  browser (85 unit tests), and the viewer smoke test now also runs `look` on the sample (needs Chrome, no
  internet).

## Phase 7 – Smart devices you can use in the twin (2026-12-02)

Plan in PROMPTS.md Phase 7; contract in SPEC §3 `devices`, §4, §5 step 7b, §7 Devices.

- **Step 1, plan and SPEC:** five kinds (light, plug, blinds, thermostat, sensor with temperature, humidity,
  motion, contact or air). Each device sits on furniture (`object`), on a window or door (`opening`) or at a
  point. Pretend for now. The `twin:device` event is the seam for real devices later.
- **Step 2, `check`:** `clean_devices` with every SPEC rule: unknown kinds and measures, missing or wrong
  openings (one warning per dropped device), unknown objects, positions, default heights, states clamped and
  filled, at most 50, unique ids. Old scenes are untouched (`devices` is written only when there are some).
  The OK line counts devices. 7 new tests (93).
- **Step 3, viewer** (SPEC §7 Devices):
  - **Devices panel:** a switch or slider per device, state in words, and a line saying it's pretend. Badges in
    3D (lit when on, red when something happens) select the device.
  - **What the controls do:** lamps glow and light the room. **Evening** darkens the sky so lamps matter.
    Plugs switch TV and monitor screens on and off. Blinds come down inside the window and dim the sun.
    A door contact sensor swings the door open on its hinge.
  - **Pretend world:** the thermostat heats (its radiator glows warm), temperature follows it, humidity and
    air drift, motion comes and goes.
  - **Activity and memory:** an Activity list. States are remembered in the browser; **Reset devices** goes
    back to the scene.
  - **The seam for real devices:** every change is announced as a `twin:device` event.
  - The panel works without the 3D view (3D hooks in). Doors now hang on a pivot. The selection highlight
    keeps the lamps' glow right.
- **Step 4, sample room:** 7 example devices (ceiling light, desk plug, blinds, door sensor, radiator
  thermostat, temperature and motion sensors), with a note that they're examples and pretend.
- **Checked:** screenshots of the sample in daylight, Evening with blinds at 40%, the light switched off while
  selected, the door opened (From above: it swings along its drawn arc), and a room with every device kind.
  The smoke test now presses every switch and slider, picks every device by name and badge, toggles Evening
  and Reset devices, and checks that changes are announced; a room with all kinds was added (12 rooms pass).
- **Step 5, skill and README:** the device question goes into the same message as the measurement question
  (one wait for the person), and answers go into `notes.txt`. Step 7 explains `devices` with an example and
  where each kind attaches; never invent devices, and ask before adding one seen in a photo. The summary says
  once that it's pretend, and devices can be changed in the fix loop. README steps and limits updated
  (SPEC §5 step 7b updated to match).
- **Step 6, end-to-end run** (headless, Opus 5.5, on Ahmed's 9 photos; answers given up front: no measurement,
  a smart bulb in the ceiling light, the monitor on a smart plug, a temperature sensor above the bed):
  21 turns, $1.40. Every device was attached the way the skill says (bulb → `ceiling-light`, plug → `monitor`,
  sensor with `at` above the bed at 1.5 m), no invented devices, no check warnings. It ran `look`, compared
  the pictures with the photos (one round was enough) and said once that the devices are pretend. The test
  space was deleted afterwards.
- **Phase 7 done.** Next: the follow-ups in docs/ideas.md (#23 onwards).

### Phase 7 follow-ups

- **Routines** (ideas #23): All lights off, Good night (lights and plugs off, blinds closed, heating 18 °C),
  Morning (blinds open, heating 21 °C). A button only appears when the room has a device it changes. It logs
  one Activity line and announces each device change.
- **Light colour** (#26): Warm / Neutral / Cool on a selected light. The smoke test presses every routine
  and colour. Screenshot checked: Good night in Evening, with the light set to Cool.
- **Devices on the floor plan** (#24): lettered yellow markers at each device's place (moved aside instead of
  covering a number) and a "Devices (pretend for now)" list under the objects. Test added (95). Checked by
  rendering the sample's plan.
- **Sensor history** (#25): a selected thermostat or temperature/humidity/air sensor shows a small line chart of
  its readings since the twin opened (every 3 s, the last 60), with low and high. Checked: the thermostat set to
  24 °C shows its climb from 20.5 °C.
- **Automation** (#27): "Lights on when there's motion in the evening" (a switch, off at first, only when
  there's a motion sensor and a light; remembered; Reset devices turns it off). Checked with Chrome's sped-up
  clock: Evening on, automation on, All lights off → the next motion turned the light back on and Activity
  shows "Motion: lights on". The smoke test presses the switch.
- **README pictures** now show the devices (the sample in Evening with the blinds half down; the floor plan with
  device markers). Checked the viewer at a true phone width (390 px frame; headless Chrome lays a 400 px window
  out at 500 px): header buttons wrap, the device rows and routines fit, nothing sticks out.
- **More kinds** (#28): `fan` (on, speed 1–3; turning blades under the ceiling or standing on its object) and
  `lock` (on a door; locking closes the door, opening the door with its contact sensor unlocks it; red badge
  while unlocked). Good night also turns fans off and locks doors. SPEC §3/§4/§7, check rules and a test, the
  skill and README updated. 3D badges are now buttons (keyboard and screen readers). Checked: the every-device
  room shows both fans, and opening its door unlocked the lock.
- SPEC §9 lists the new tests. **Left for Ahmed:** #29 connecting real devices (which system, for example Home
  Assistant, and where the connection runs; it needs the network, which `tools/` doesn't use) and #30 Claude
  suggesting devices (it would put devices the person doesn't own into their twin, so it needs a design
  decision first).

## Phase 8 – every device interactive, and a Playground

Ahmed's decisions (2026-12-02): no "smart" mark (everything that could be smart is a device); using devices isn't
a change; Copy changes for browser edits; accept one at a time with checkboxes; Claude's edits go into the
Playground first and wait for a yes.

- **Step 1, SPEC:**
  - §1 `playground.json`.
  - §3: new types `lamp`, `fan`, `speaker`, and the `speaker` device kind. Devices are "everything that could be
    smart", and `devices` is always written.
  - §4: devices from the furniture when a scene has none. `check` also cleans the Playground. The second bundle
    tag. The Playground commands (`playground`, `changes`, `accept`, `edits`), with the change rules and the
    pasted edits format.
  - §5: devices recognised without asking, and the fix loop through the Playground.
  - §7: the My room / Playground switch, editing, Add, the Changes panel, Copy changes, and replaying browser
    edits.
  - §9: tests.
- **Step 2, recognising devices:**
  - `check`:
    - new types `lamp`, `fan` and `speaker`, and the `speaker` device;
    - devices from the furniture when a scene has no `devices` key;
    - `devices` is always written.
    - Tests updated and added (94).
  - Viewer:
    - a desk lamp with a glowing shade and its own light;
    - a standing fan (round head, its blades turn with its fan device) and a ceiling fan (rod, motor, four
      blades);
    - a speaker (box with two cones);
    - the speaker device (play and volume; Good night stops it).
    - The smoke test has a room with all three.
  - Skill: no device question any more. Step 7 makes everything that could be smart usable, without asking.
    The summary names the devices and asks "Did I miss any devices?". README updated.
  - Ahmed's room got its ceiling light as a device automatically (devices from the furniture).
- **Step 2 checked end to end:** a headless run on Ahmed's 9 photos, where the person says "I have no smart
  devices" (Opus 5.5, 21 turns, $0.93). The twin still came out interactive:
  - devices: ceiling light, screen on the desk (plug), radiator (thermostat) and a desk fan Claude spotted in
    the photos (new type `fan`, drawn as a small standing fan on the desk);
  - no check warnings, and one round of `look`.
  - It explained what it left out: curtain rails without curtains, a smoke alarm (no device kind for it), and
    an unclear box on the shelf.
  - The test space was deleted.
- **Step 3, Playground files:**
  - `playground [--reset]`, `changes`, `accept <ids|all>` and `edits <file>` (SPEC §4).
  - `check` and `bundle` clean `playground.json` too, with "playground: " warnings, and `twin.html` now carries
    it (or `null`).
  - Changes are compared per thing:
    - the room, `opening:<id>`, `<object id>`, `device:<id>`;
    - they name what changed (moved, turned, resized…);
    - a device's state never counts.
  - `accept` brings along new furniture a kept device sits on, and removes devices together with their
    furniture.
  - `edits` replays pasted edits (stale ones skipped with a line) and keeps the ticked ones.
  - 12 tests (105).
- **Step 4, viewer Playground:**
  - **Switch:** My room | Playground in the top bar (`#playground` opens it). My room says how many Playground
    changes haven't been kept.
  - **Editing in the Playground:**
    - drag the selected furniture across the floor (snapped to 5 cm, kept in the room);
    - Turn left/right, size, height above the floor, position and name fields, Remove (its devices go too);
    - devices get name, Remove and position fields.
  - **Add:** furniture on the free spot nearest the middle; devices attached to the selected object when they
    fit, blinds/lock/contact on a free window or door.
  - **Changes panel:** a checkbox per change, Copy changes (text plus the `<twinspace-edits>` block; a box to copy
    by hand where the clipboard isn't allowed), and Reset playground with an in-page confirmation.
  - **Browser edits:** saved in the browser and replayed on the bundled Playground. Edits that no longer change
    anything are pruned, and stale ones are dropped with a note. Devices keep separate states per view.
  - **3D rebuild:** the 3D view can now be stopped and rebuilt (listeners, timers, the WebGL context), keeping the
    camera, view, Sizes and Evening. The rebuild reports errors instead of swallowing them. The device panel can
    be refilled without doubling its listeners or timers.
  - **Fixed along the way:** CSS `display` beat the `hidden` attribute (the motion automation switch showed in
    rooms without a motion sensor), now `[hidden] { display: none !important; }`.
  - **New viewer test `test_playground`:**
    - it turns and resizes the desk, removes the plant, adds a sofa and a speaker, and drags the bed (it finds the
      bed by scanning for the "move" cursor);
    - it checks the Changes list, ticks two changes and copies them;
    - it switches back to My room (unchanged, with the hint) and resets;
    - it feeds the copied text to `twin.py edits` and checks that only the ticked changes reached My room.
  - Checked by screenshots.
- **Step 5, skill and README:**
  - The skill's fix loop goes through the Playground: `playground` → edit `playground.json` → `check` →
    `changes` → `bundle` → show it and ask → `accept` only on a yes.
  - Pasted Copy changes go through `edits`, where ticking counts as the yes.
  - The summary mentions the Playground once.
  - README: Playground step, and asking Claude (Playground first, then a yes).
  - SPEC §5 already said this (step 1).
- **Step 6, end to end** (headless Opus 5.5 on a copy of Ahmed's twin; the copy was deleted afterwards):
  1. "Add a floor lamp next to the bed and make the radiator usable" ($0.37): the lamp object, its light and a
     radiator thermostat went into the Playground only. Claude said so and asked "Shall I put them into your
     room?". It also explained why the lamp couldn't go in the exact corner (a 10 cm gap).
  2. Same conversation, "Yes, keep the lamp; leave the radiator in the Playground" ($0.40): `accept` with only
     the lamp's changes, so the radiator stayed a Playground change.
  3. A pasted Copy changes text (desk chair moved, moving box removed; the box removal and the radiator ticked,
     $0.30): Claude saved it to `work/edits.txt` and ran `edits`. My room lost the box and got the radiator;
     the chair move stayed in the Playground.
  - `look` showed My room with the lamp and the radiator, and the hint "The Playground has 1 change you
    haven't kept."
- **Phase 8 done.**

## Phase 9 – phone scans, tap-to-use, customise everything, tutorial

Ahmed's brief (2026-12-03): use iPhone LiDAR scans (name a few apps, recommend one; say what Android can do), switch
devices by tapping their symbol in 3D, more customisation, a tutorial, and a critical pass over everything for gaps.

- **Step 1, tap a symbol to use the device** (SPEC §7 Symbols in 3D):
  - a tap switches the main thing (light/plug/fan on-off, speaker play-stop, blinds open-closed, lock, door
    sensor opens the door); thermostat and sensors only show their control;
  - a quick-control card next to the symbol (switch, slider, Details), closing on a click elsewhere, Escape,
    a view change or 6 s untouched; it follows the symbol while the room turns;
  - hover text says what a tap does ("Ceiling light: On · 80%. Tap to switch off"); bigger symbols on touch screens;
  - a tap doesn't change the selection (less jumpy than selecting; Details selects);
  - new viewer test `test_tap_symbols`; checked by screenshot.
- **Step 2, panel tabs** (SPEC §7 Panels): Room · Devices · Edit (Settings comes in step 4), sticky at the top, arrow
  keys between them. Selected stays above the tabs. Room has a "Find furniture" search; Edit shows the Playground
  tools, or in My room one line and "Open the Playground"; its name counts the changes ("Edit · 3"). Switching to
  the Playground opens Edit. Smoke test clicks every tab and checks the search. (Phone screenshots: headless Chrome
  can't go below 500 px wide, so "cut off" pictures at 390 px are only cropped, checked with `scrollWidth`.)
- **Step 3, customise everything in the Playground** (SPEC §3 `room.wall`, §4 edits, §7):
  - **Scene:** optional `room.wall` colour (cleaned like `floor`; a change word "wall colour").
  - **Edits:** `item` can now be `opening` (set/remove; removing one removes its devices) and `room` (the whole
    room), in the viewer's replay and in `twin.py edits`.
  - **Furniture:** colour (picker, eight ready-made colours, Default), type, Duplicate (devices on it come along with
    new ids, the copy goes on the free spot nearest the original).
  - **Room** (Edit tab): width/length (rectangles only), ceiling height, floor and wall colour with ready-made
    colours. Shrinking the room moves furniture, doors, windows and devices back inside in the same step.
  - **Doors and windows:** clickable in 3D (orange box) and listed in the Room tab; card with wall, width, height,
    hinge, devices; editor for wall, position, width, sill/height, hinge, Remove. Add door / window on the largest
    free stretch of wall (main walls first).
  - **Devices:** "Attached to" (any furniture or standing alone; blinds/locks/contact sensors to fitting
    openings); lights get a Custom… colour picker next to Warm/Neutral/Cool.
  - **Undo/Redo:** snapshots of the person's edits, one step per click, drag or arrow-key run; Cmd/Ctrl+Z,
    Shift+Cmd/Ctrl+Z, Ctrl+Y; Reset playground is undoable too; steps that changed nothing are dropped.
  - **Keys:** arrows move the selected furniture relative to the camera (snapped to the walls; Shift = 1 cm),
    R / Shift+R turn, Delete/Backspace remove, Cmd/Ctrl+D duplicate.
  - Tests: `twin.py` (wall colour; room and opening edits; removing an opening by edit) and a new viewer test
    `test_customise` that does all of the above and feeds Copy changes to `twin.py edits`.
- **Step 4, Settings, toolbar, Measure, Picture** (SPEC §7 Toolbar on the 3D view, Settings):
  - **Settings tab**, remembered for every twin (`twinspace:settings`): units (metres, centimetres, feet and inches,
    everywhere incl. the edit fields and square feet), theme (Automatic/Light/Dark), show device symbols, wall
    labels, furniture names (new; labels in the middle of each object, so they don't cover the symbols on top),
    soft shadows (off for slow computers), Reset settings.
  - **Toolbar** on the 3D view: Undo/Redo (Playground), **Measure** (click two points on anything: dots, line,
    distance in the chosen units; Escape stops), **Picture** (PNG of the view in a card with Download, plus
    "right-click to save" for places that block downloads), **Full screen** (where allowed). Icons only on phones.
  - Tests: the viewer tests now use a fresh browser profile per page (saved settings and edits can't leak
    between tests); new `test_settings_and_tools`.
- **Step 5, tour and Help** (SPEC §7 Help and tour):
  - **Tour** on first open (after the 3D view is ready): spotlight + card, 7 steps (3D view, a device symbol,
    the three views, the tabs, the Playground, the toolbar, "tell Claude in plain words"); Back/Next/Skip, arrow
    keys, Escape. Steps without a target (no devices) are left out. Remembered for all twins; never starts by itself
    in headless Chrome (so `look` pictures and tests stay clean); `#tour` starts it.
  - **Help** (toolbar or `?`): how to use the twin in six lines, the keys, "tell Claude", Take the tour.
  - **Fixed along the way:** the 3D labels (CSS2D sets its own z-index per label) drew over the toolbar, the quick
    card and Help; `#labels` now has `z-index: 1`, so they stay one layer below.
  - Test `test_tour_and_help` (all steps, positions on screen, Back, remembered, `?`, tour again from Help,
    no symbol step without devices) and the smoke test checks the tour never starts by itself headless.
    Headless Chrome with `--dump-dom` draws no frames, so CSS transitions never run there: the test reads the
    placed position from the style instead of the animated one.
- **Steps 6–7, 3D scans from a phone** (SPEC §1 `scan/`, §4 `scan`, §5 steps 3–6):
  - **Research** (Dec 2026): LiDAR is in iPhone 12 Pro and newer Pros and iPad Pros from 2020 (Apple's own list is
    linked rather than copied). No current Android phone has LiDAR (a few old Galaxy S10/S20 had ToF sensors);
    Android apps build meshes from photos, often not to scale. Apps: **3d Scanner App** (recommended: free, no
    account, processed on the phone, OBJ export), Scaniverse (free, on the phone, OBJ, also Android), Polycam
    (free plan exports only GLTF, so no use here). RoomPlan JSON was in the first spec draft and was dropped:
    no common app exports it, and OBJ covers the recommended ones.
  - **`twin.py scan`** (and part of `prepare`): reads the OBJ's vertices (a random 400 000 at most: every n-th one
    lost a whole ceiling and a wall on a file that lists points in a pattern, caught by a test), finds up (Y,
    or Z when the floor is clearly at Z's lowest level), floor and ceiling (a big flat level, so a wardrobe top
    isn't taken for it), turns the walls straight (the turn that lines up the points at 1.2–1.9 m best on a 2 cm
    grid), measures between the strongest wall lines, and draws `work/scan/top.png`: up to 1.95 m only, so a
    door is a gap in the wall line and a window a lighter part (the wall under the sill); 1 m grid with metre
    numbers; red frame just outside the measured walls (on them it hid the doors). Works in any units; warns
    when the sizes don't look like metres. 525 000 points in 1.4 s. Pure stdlib (own PNG writer, 3×5 digits).
  - Tests: synthetic scans turned 0/20/37°, Z up, no ceiling, 1:10 scale, thinning, other formats, prepare.
  - **Skill/SPEC §5/AGENTS/README:** the photo message mentions the scan in one paragraph with Apple's list;
    "if they ask" answers (which app, how to scan, Android, the Measure app); how to read the picture; a scan in
    metres counts as measured; privacy (Claude only sees the grey picture). The skill's show/summary lines now
    describe the tour and tapping symbols. README: "How to use your twin" and "Got an iPhone Pro? Scan the room".
- **Step 8, review and docs:**
  - **Fixed:** the Escape listeners all sit on `window` (capture), where `stopPropagation` doesn't stop the others,
    so one Escape could close the picture card and the quick card together: now `stopImmediatePropagation`, one
    Escape closes one thing. The tour now stops Measure and closes the picture card when it starts. Disabled
    toolbar buttons were see-through in the light theme (wall labels showed through): now solid.
  - Phone (500 px) and light theme checked with screenshots: tour card, highlighted tabs, toolbar as icons.
  - Docs: README (new pictures: evening with a tapped lamp; the Playground in the light theme), SPEC §9 (new
    tests), CLAUDE.md (Phase 9, `scan/`, all commands), docs/ideas.md (Phase 9 table with follow-ups).
  - All tests: 127 unit tests, 8 viewer tests (headless Chrome).
  - **Open:** a real iPhone Pro scan to tune `scan` against (Ahmed, if he has one); Ahmed's own twin predates
    Phase 8–9 and gets the new viewer with `bundle` (or "improve my twin" in a twin session).

### Phase 9, round 2 (Ahmed's feedback, 2026-12-03)

- **Added furniture didn't get its device** (Ahmed added two lamps: no symbol, no row). Cause: Add made only the
  object; only `check` makes devices from furniture, and only for scenes without `devices`. Now adding a lamp,
  ceiling light, TV, monitor, radiator, fan, speaker or plant adds its device (one undo step, in Copy changes),
  Duplicate copies it, and a type change adds the new type's device and removes ones that no longer fit (plugs
  stay). The skill also tells Claude to add the device whenever it adds such furniture in the fix loop. My earlier
  tests only added devices through "Add → Light", never lamp furniture: now `test_plants_and_furniture_devices`.
- **Tap a symbol: no card over the room.** The quick card covered the view and cut long titles (the monitor).
  Ahmed chose option 2: a tap switches the device, opens the Devices tab and highlights its row (ring + soft
  background, fades after ~3 s), scrolled into view inside the panel. On a narrow screen, where the panel is below,
  a slim bar at the bottom of the 3D view says "Desk plug: Off · Controls" for 5 s. Test: no row text wider than
  the panel, also with 60-character names.
- **The tour no longer freezes the twin:** the dimming lets clicks through, the spotlight follows what moves, arrow
  keys step the tour only while its card has focus, and trying a step's thing shows "✓ Nice, that's it." (never
  needed for Next).
- **Plant sensors** (idea from a friend of Ahmed's, "Pflanzenstatus"): a new sensor `soil` (soil moisture, not
  air humidity: that's what real plant sensors measure), on every plant by default (furniture, skill, Add).
  "Soil 58% · Fine / Water soon / Needs water", Watered button, "Water below" slider (5–80%), sped-up drying,
  red symbol, yellowish drooping leaves in 3D, a notice bar "Plant in the corner needs water" with Watered/Show,
  a "Needs water: …" line in Devices, the routine "Water the plants", history chart. The sensor takes the plant's
  name, so the notice reads naturally. The sample's plant has one.
- Tests: 129 unit tests, 9 viewer tests.

## Phase 9, round 3: floating view buttons, Settings gear, Edit only in the Playground

Ahmed's feedback: the Edit tab makes no sense in My room, the view buttons should be grouped, and the Settings tab felt out of place. Agreed design, built:
- **View buttons float at the top left of the 3D view**, under each other, in the toolbar's style (icon and word; icons only on phones, name as tooltip). A joined pick-one group **3D · From above · Inside** ("3D" replaces "Reset view": pressing it again starts over), then **Sizes** and **Evening** as separate toggles.
- **Top bar:** logo · **My room | Playground** (centred) · **Settings gear**. The gear opens a card with the same settings; Escape, the gear or a click outside closes it. The Settings tab is gone.
- **Tabs:** Room · Devices in My room; switching to the Playground adds Edit and opens it, switching back removes it and goes to Room. The "Open the Playground" note in My room's Edit tab is gone with it.
- The 3D picture moves 60 px right (wide screens) and 24 px down with a camera view offset, so the buttons and the toolbar don't cover the room or the "N · window wall" label; clicks still hit.
- Tour: "Ways to look" spotlights the whole button group (mentions Evening only when there's a light); the tabs step no longer mentions Settings; "Tools and settings" spotlights the toolbar and the gear. Help, README and the README pictures updated.
- Tests: the settings test opens the gear, checks Escape and outside-click close it, Edit hidden in My room / shown and opened in the Playground / gone again with Room open, and the 3D / From above / Inside pressed states. Checked by screenshots at 1280×800 and 500×860, the gear card open, and the Playground.

## Phase 9, round 4: a calm panel

Ahmed: "The panel is overwhelming. Too much text." Plan agreed, then built. Rule in SPEC §7 "A calm panel": the short version first, details when asked.
- **Selected card** only while something is selected; header with name, type and size on one line ("Desk · 1.4 × 0.7 × 0.75 m") and a × to clear.
- **Room tab:** the room in three short lines; furniture, doors and windows in one list with a filter (All · Furniture · Doors & windows) and one search; "How sure is this?" folded (it now also says how the twin was made).
- **Devices tab:** "Pretend" is a badge with a tooltip, the tip line is gone (tour and Help say it). Rows are one line; a row's slider, light colours (now round dots) and the last-hour chart show only when it's open (click the name, or tap the symbol in 3D); one open at a time. Activity is folded with its count and hidden until something happens (Ahmed: "keep it closed originally").
- **Editing (Playground):** Turn left/right, Duplicate, Remove are icon buttons with names and keys on hover; Name and Type side by side; Colour stays open; Size and Position fold. The panel's Undo/Redo row is gone (the toolbar and keys have them). "+ Add" is one row; Room size and colours fold. The Playground line is shorter and only shows while there are no changes.
- **Folds remember** whether they're open (`twinspace:open-sections`).
- **Word budget test** (new `test_calm_panel`): visible words on the sample went from 128 → 75 (Room), 110 → 65 (Devices), 61 → 32 (Edit); the test fails above 90 / 80 / 40. It also checks one-row-open, Activity folding, ×, the filter, the folded Size/Position and that an opened fold is remembered.
- Checked by screenshots (wide, phone, Devices with a row open, Playground editing, light theme). All 10 browser tests and the tool tests pass.

## Files in the right folders

Ahmed: "make sure the user put the photos and scans in the right folders. If not, you move them."
- `prepare` now tidies the room's folder first (SPEC §4 prepare, step 0), in the tool rather than by hand so it's the same every time and tested: pictures lying in the room folder or any subfolder → `photos/` (or `plan/` when the name says plan/Grundriss/floor/layout/blueprint), PDFs → `plan/`, `.obj`/`.mtl`/other 3D files and scan zips → `scan/`, a photo put in `scan/` → `photos/`, nested subfolders flattened. A scan's textures (named in its `.mtl`) stay with the scan so they never end up as "photos". A scan zip (3d Scanner App exports one) gets its `.obj` unpacked. Same name: identical files are left, different ones get " (2)". Videos are reported, not moved. Nothing is deleted or changed, only moved, and only inside `spaces/<name>/`.
- Skill step 4: pass the "Moved …" lines on in one sentence; if there are still no photos, ask where they were saved and **copy** them in from outside (the originals stay). That copy needs a permission prompt on purpose: it reads outside the TwinSpace folder.
- 6 new tests (`TidyTests`).
