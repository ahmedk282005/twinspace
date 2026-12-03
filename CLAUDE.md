# TwinSpace – project context for Claude

## Who is talking to you? Check this first.

There are two kinds of sessions in this folder:

1. **Someone wants a twin of their room.** They say things like "make a twin of my room", "I have photos of my room", "build my twin". → Use the **`build-twin` skill** (`.claude/skills/build-twin/SKILL.md`) and follow it step by step. **Don't change any code** in `tools/` or `viewer/` in this kind of session. If a tool is broken, tell the person plainly instead of working around it.
2. **Someone is developing TwinSpace.** They talk about code, phases, PROMPTS.md, bugs or features. → Follow the rest of this file and `SPEC.md`.

If it's unclear, ask: "Do you want to make a twin of a room, or work on the TwinSpace code?"

## What we're building

**TwinSpace turns photos of a room into an interactive 3D digital twin, using the person's own Claude.**

The person downloads this folder, opens it in Claude Code (or another coding agent), and says "make a twin of my room". Their Claude asks for photos (and a floor plan if they have one), looks at them, writes a scene file and opens a 3D view of the room in the browser. At the end it offers to publish the twin as a private Claude Artifact that the person can install as an app from the Claude desktop app (SPEC §5 step 12). There's no API key, no sign-up and no server: the person's own Claude does the seeing, so it runs on the Claude plan they already have.

One sentence for the README: *"Drop photos of your room into a folder, ask Claude, and get a 3D twin you can turn, click and share as one file."*

## Definition of done (priority order)

1. `viewer/template.html` draws any valid `scene.json` in 3D, and `tools/twin.py bundle` turns a scene into one self-contained `twin.html` that opens with a double-click. The sample room in `spaces/example-room/` works.
2. `tools/twin.py check` cleans and validates a scene exactly as SPEC §4 says, with tests.
3. The `build-twin` skill takes a person from "make a twin of my room" to an open `twin.html`, asking for whatever is missing (photos, a measurement), as SPEC §5 describes. `AGENTS.md` gives other agents the same steps.
4. A real twin of a real room (Ahmed's) is good enough that a person recognises their room. Lessons go back into the skill, not into hand-fixed scene files.
5. README for users, model recommendations based on real tests, ready to publish.

6. **Smart devices in the twin** (Phase 7): the room's lights, plugs, blinds, thermostat and sensors are in the twin and can be used there. For now they're pretend: changes stay in the twin, and the twin says so.

7. **Every device interactive, and a Playground** (Phase 8): every light, screen, radiator, fan and speaker in the room is usable right away. A Playground (`playground.json`) lets the person try changes in 3D or through Claude, and nothing reaches My room (`scene.json`) until they confirm it.

8. **Easy to use and customise, and phone scans** (Phase 9): tap a device's symbol in 3D to use it; tabs, Settings, Measure, Picture and a first-visit tour; customise everything in the Playground; plant sensors that say when a plant needs water; a 3D scan from an iPhone Pro (`scan/*.obj`) gives measured sizes.

Later, not now: a hosted upload website, smart-home suggestions, connecting the twin to real devices.

Don't start on a numbered item before the one above it works end to end.

## Architecture

Read `SPEC.md`: it's the contract for folders, the scene format, the tool, the viewer and the skill.

```
photos ──► the person's Claude looks at them ──► scene.json ──► tools/twin.py bundle ──► twin.html
           (build-twin skill)                    (the twin as data)  (check + insert scene)    (3D view, one file)
```

- **`scene.json` is the single source of truth.** Everything else is generated from it or draws it.
- **`twin.html` is one file** containing the viewer and the scene. It carries Three.js inside it and needs no server and no internet, so it opens with a double-click and can be sent to a friend. The same file is also a valid Claude Artifact, so it can be installed as an app (SPEC §7).
- **`tools/twin.py` uses only the Python standard library.** People must not need pip, a virtual environment or an API key.

```
twinspace/
  CLAUDE.md  SPEC.md  PROMPTS.md  README.md  AGENTS.md  LICENSE
  .gitignore
  .claude/
    settings.json                 # narrow permission allowlist for the skill (SPEC §6)
    skills/build-twin/SKILL.md    # the steps the person's Claude follows (SPEC §5)
  tools/
    twin.py                       # new, prepare, scan, check, bundle, floorplan, look, playground, changes, accept, edits (SPEC §4)
  viewer/
    template.html                 # the 3D viewer; bundle inserts the scene and the library (SPEC §7)
    vendor/                       # Three.js 0.160.0, unchanged, MIT (put into twin.html by bundle)
  spaces/
    example-room/scene.json       # hand-written sample (committed)
    example-room/twin.html        # generated from it (committed, so the sample works right away)
    <name>/photos/ plan/ scan/ notes.txt scene.json playground.json twin.html app.txt    # a person's own room (never committed)
  tests/
    test_twin.py                  # unittest, standard library only
  docs/
    target-look.png               # the look to aim for (from an earlier prototype)
```

## Tech choices (don't change without asking)

- Python 3.9+ standard library only for `tools/` and `tests/`. Tests run with `python3 -m unittest`.
- Viewer: one HTML file with inline CSS and an inline `<script type="module">`. Three.js **0.160.0**, kept unchanged in `viewer/vendor/` and put into `twin.html` by `bundle` (so twins work offline); the template falls back to jsDelivr through an import map (`three` and `three/addons/`). No npm, no bundler, no framework, no local JS imports (they break when the file is opened with a double-click).
- No database, no server, no API key, no internet calls in `tools/` (building a twin never needs the internet). Starting a local browser to take pictures of the twin (`twin.py look`) is fine: it only opens the local file.
- macOS first (Ahmed's machine), but nothing may be macOS-only without a fallback: see SPEC §4 for `sips`.

## Working rules

- **Small steps, always runnable.** After each change run the tests, and for viewer changes run `python3 tools/twin.py bundle example-room`, open the result, and run the viewer smoke test (`TWIN_VIEWER_TESTS=1 python3 -m unittest tests.test_viewer`, needs Chrome). Say what you checked.
- **Follow SPEC.md.** If a contract must change, edit SPEC.md first and say so clearly.
- **Simple over clever.** No abstractions "for later". If something blocks for more than ~10 minutes, propose a simpler fallback.
- **Privacy:** a person's photos and rooms never go into git (`.gitignore` covers `spaces/*` except the sample). Never commit `spaces/<name>/` for anything but `example-room`, and never paste someone's photos anywhere else.
- **Honesty:** sizes are estimates unless measured, and the twin says so. The sample room is labelled as a sample. Model recommendations in the README only state what was actually tested.
- **Plain language for people making a twin.** They may not be developers: no jargon, short steps, tell them what you're doing.
- **Commit** after each working step with a clear message. Never commit `.env` files or secrets (there shouldn't be any).

## Status (update this list as phases finish)

- [x] Phase 1 – viewer + bundle, sample room opens with a double-click (see docs/progress.md)
- [x] Phase 2 – check/new/prepare + tests (see docs/progress.md)
- [x] Phase 3 – build-twin skill, AGENTS.md, permissions (tested headless, see docs/progress.md)
- [x] Phase 4 – first real twin (Ahmed's room) + skill improvements (see docs/progress.md)
- [x] Phase 5 – README, model tests, public under MIT (open for later: tape measurements and a second room for the model tests)
- [x] Phase 6 – rooms that aren't rectangles (`room.outline`, see docs/progress.md)
- [x] Offline twins and `twin.py look` (see docs/progress.md)
- [x] Phase 7 – smart devices you can use in the twin (pretend for now; see docs/progress.md)
- [x] Phase 8 – every device interactive, and a Playground (see docs/progress.md)
- [x] Phase 9 – tap symbols to use devices, tabs, Settings, Measure, Picture, tour, customise everything, iPhone Pro scans (see docs/progress.md; a real scan still to test)
