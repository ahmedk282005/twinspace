# Prompts for Claude Code (Opus 5.5)

You build TwinSpace yourself in Claude Code, one phase at a time. Claude reads `CLAUDE.md` automatically when it starts in this folder, and `SPEC.md` is the contract it builds against. Paste each prompt as it is, then do the **check** yourself before moving on.

## Before you start

1. **Get the project** (Terminal):
   ```bash
   cd ~/projects
   git clone https://github.com/ahmedk282005/twinspace.git
   cd twinspace
   ```
2. **Start Claude Code** in that folder: `claude`. If it asks whether you trust the folder, say yes.
3. **Pick the model:** type `/model` and choose **Opus 5.5**. Type `/status` to see which account it uses: with your Claude plan it counts against your plan's limits; with a Console login it spends your API credit.
4. Python 3 is all the project needs. Check with `python3 --version` (3.9 or newer).

## Tips

- **Plan first for bigger steps.** Add "Plan this first, don't write code yet" to a prompt. Read the plan, correct it, then say "go".
- **Show Claude what you see.** Take a screenshot (`Cmd + Shift + 4`, then drag over the area) and drag the file from your Desktop into the Claude Code window. Claude can look at it.
- **After every working phase:** say "Commit and push this phase." Check with `git status` that nothing from your own rooms is listed.
- **Fresh start between phases:** type `/clear`. `CLAUDE.md` and `SPEC.md` give the new conversation everything it needs.
- **Stuck for more than ~10 minutes?** Say "This is taking too long. What's the simplest fallback?"

---

## Phase 0 – Make sure Claude understands the plan

```
Read CLAUDE.md, SPEC.md and PROMPTS.md. Don't write any code yet.
Explain back to me in at most 8 short lines: what TwinSpace is, how a person uses it, what the
five phases are, and what "done" means for Phase 1. Then list anything in the SPEC that is
unclear or that you would do differently, with a reason.
```

**Check:** the summary matches your idea of the project. If Claude suggests changes, decide now. If you accept one, say "Update SPEC.md with that and commit it."

---

## Phase 1 – The 3D viewer and the sample room

```
Phase 1. Build viewer/template.html exactly as SPEC §7 describes: one self-contained file,
Three.js 0.160.0 from jsDelivr through an import map, no local imports, no fetch. Look at
docs/target-look.png for the style to aim for.
Also create tools/twin.py with only the "bundle" command for now (SPEC §4): read
spaces/<name>/scene.json, insert it at the __TWIN_SCENE__ marker with </ escaped, write
spaces/<name>/twin.html. Full cleaning ("check") comes in Phase 2.
Run "python3 tools/twin.py bundle example-room" and open the result with "open".
Plan this first, don't write code yet.
```

**Check:**
- In Finder, go to `spaces/example-room/` and **double-click `twin.html`**. The sample room appears in 3D. Also try it in Chrome if your default browser is Safari.
- Turn the room around: the walls nearest to you disappear so you can always see inside.
- Click the bed: it's highlighted and the panel shows its size, position and which way it faces. Click an item in the list: same.
- The window is in the north wall, the door in the south wall, the desk faces the west wall, the bed's head is at the east wall.
- Make the browser window narrow: the panels move under the 3D view.
- Open `viewer/template.html` itself: it says it's the empty template.

Anything off? Screenshot it, drag it in, and describe what's wrong.

---

## Phase 2 – Check, prepare and tests

```
Phase 2. Finish tools/twin.py as SPEC §4 describes: the commands new, prepare and check, with
every cleaning rule and warning, and make bundle run check first. Standard library only; use
sips on macOS for prepare, with the fallback from the SPEC.
Write tests/test_twin.py as in SPEC §9 and run "python3 -m unittest". Then run check and
bundle on example-room and show me the output.
```

**Check:**
- `python3 -m unittest` ends with `OK`.
- `python3 tools/twin.py check example-room` prints `OK` and no warnings.
- `python3 tools/twin.py new test-room` creates `spaces/test-room/photos/` and `notes.txt`. Put two of your photos in `photos/`, run `python3 tools/twin.py prepare test-room`, and look at `spaces/test-room/work/`: the copies are upright and smaller. Then delete `spaces/test-room`.
- `git status` doesn't list `spaces/test-room`.

---

## Phase 3 – The skill that makes a twin

```
Phase 3. Write .claude/skills/build-twin/SKILL.md so a person's Claude follows SPEC §5 exactly,
in plain language for non-developers. The description must make Claude pick this skill
whenever someone wants a 3D twin or model of a room from photos. Also create AGENTS.md
(SPEC §8) and .claude/settings.json with only the permissions from SPEC §6.
When done, walk me through what a person would see, message by message, if they start a new
session and say "make a twin of my room" with no photos yet.
```

**Check (this is the user test):**
1. Open a **new Terminal tab**, `cd ~/projects/twinspace`, start `claude`, pick Opus 5.5.
2. Say: `make a twin of my room`
3. It should explain in one sentence what happens, create `spaces/my-room/`, open the empty `photos` folder in Finder and ask for photos, with the tips on which photos to take. It should **not** ask you to approve every step, and it should **not** start without photos.
4. Stop there (`Esc`, then close the tab). Keep `spaces/my-room/` for Phase 4.

If something felt clumsy, go back to the developer session and describe it: "When I tried it as a user, … Improve the skill."

---

## Phase 4 – Your room, for real

**As a user** (new Terminal tab, `claude`, Opus 5.5):

1. Say `make a twin of my room`.
2. When Finder opens, drag in your photos from `~/Pictures/Room Pics`, then say `done`.
3. If it asks for a measurement, give one you really know, or measure one now (tape measure or your phone's measuring app). The room's width is the most useful.
4. Wait for the twin to open. Compare it with your room. Tell Claude what's wrong in normal words ("the wardrobe is next to the door, not by the window") and let it fix it.

**Then as the developer** (back in the developer session):

```
Phase 4. I just made a twin of my room in a separate session (spaces/my-room). These things
were wrong before I corrected them:
- <list what you had to correct>
Improve .claude/skills/build-twin/SKILL.md (and SPEC §5 if the workflow itself must change) so a
fresh session gets these right the first time. Don't edit spaces/my-room/scene.json by hand:
the fix has to be in the instructions. Explain what you changed and why it should help.
```

Then test the improvement: delete `spaces/my-room/scene.json` and `twin.html` (keep the photos), start a fresh user session, and make the twin again. Repeat once or twice.

**Check:** a fresh session gets your room right enough that you'd recognise it without corrections. `git status` never shows `spaces/my-room`.

---

## Phase 5 – Model test, README, ready to share

**Model test.** Measure your room's real width, length and height first. Then, for each model you want to compare (at least Opus 5.5 and Sonnet 5.5; Haiku 5.5 too if you're curious):

1. Copy your photos into a new space for that model (for example `spaces/room-sonnet/photos/`). Use **no** measurement, so you see how well each model estimates on its own.
2. Fresh user session, `/model` → that model, `make a twin of room-sonnet`.
3. Note: room size it guessed, objects it missed, objects on the wrong wall, how long it took.

Then in the developer session:

```
Phase 5. Here are the results of my model test, with my room's real size (W × L × H):
<paste your notes>
Write docs/model-tests.md as a small table with these results. Then write README.md for people
who want to make a twin: what TwinSpace is (one sentence), what they need (Claude Code or
another coding agent with a model that can see images, Python 3), the steps (download, open
in Claude, say "make a twin of my room"), photo tips, which models to use based only on my
test results, privacy (photos stay in their folder and only go to their own Claude
conversation), limits (rectangular rooms, estimated
sizes, needs internet for the 3D library). Use a screenshot of the sample room, not my room.
Update the Status list in CLAUDE.md.
```

**Check:** read the README as if you'd never seen the project. Could a friend follow it without asking you anything? Then decide: make the repo public, and pick a license (MIT, like TwinFloor?).

---

## Phase 6 – Rooms that aren't rectangles

**Goal:** L-shaped rooms, recesses (a window niche), chimney breasts and pillars against a wall are drawn as they are, not as their bounding rectangle. The contract is in SPEC §2, §3 (`room.outline`), §4, §5 and §7. Walls stay straight and run north–south or east–west; angled walls and sloped ceilings stay out.

Steps, each working end to end before the next:
1. **SPEC** (done first, since the scene format changes).
2. **`check`:** clean and validate `outline`, openings on outline walls (by number or name), the "sticks out of the room" warning, wall-gap against the nearest wall behind. Tests for each rule. Old rectangle scenes don't change.
3. **Viewer:** floor, plinth and walls from the outline, closed corners, cutaway per wall, labels, positions in words. Check with screenshots of an L-shaped room, a room with a window recess, and the sample room (which must look the same).
4. **Skill:** when to use an outline and how to write one; ask for a floor plan when the room isn't a rectangle. Headless test on Ahmed's photos (his desk window sits in a recess).
5. **README** limits, progress log, Status.

---

## Phase 7 – Smart devices you can use in the twin

**Goal:** the twin becomes a space you use, not only look at. The room's smart devices (lights, plugs, blinds, a thermostat, sensors) are in the twin: you see their state in 3D and change it there. Switch a light off and the lamp goes dark; close the blinds and they come down; open the door and the door sensor says so. **For now everything is pretend:** changes stay in the twin and nothing reaches the real devices. The twin says so plainly. The design leaves one clear seam (an event the page sends for every change) where a real connection can be added later. The contract is in SPEC §3 (`devices`), §4 (cleaning devices), §5 (the skill asks about devices) and §7 (devices in the viewer).

Design, in short:
- `scene.json` gets an optional `devices` list. Each device has an `id`, a `kind` (`light`, `plug`, `blinds`, `thermostat`, `sensor`), a label, where it is (on a piece of furniture via `object`, on a window or door via `opening`, or at a point via `at` and `elevation`), and its starting `state`. A sensor also says what it `measures` (`temperature`, `humidity`, `motion`, `contact`, `air`).
- `check` cleans devices as strictly as furniture: unknown kinds left out, references to missing furniture or openings dropped with a warning, states clamped to sensible ranges, and defaults filled in.
- The viewer adds:
  - a **Devices** panel with a switch or slider for each device;
  - a small badge on each device in 3D;
  - real light from lamps that are on;
  - an **Evening** button, so lights matter;
  - blinds that move, a door that opens with its contact sensor, a thermostat that slowly heats the room, and sensors whose readings drift;
  - a short **Activity** list.
  State is remembered in the browser (`localStorage`, best effort), and **Reset devices** goes back to the scene.
- The skill asks once, in plain words, which smart devices the room has, and adds the ones it can also see or that the person names.

Steps, each working end to end before the next:
1. **Plan and SPEC** (done first, since the scene format changes).
2. **`check`:** clean `devices`, with tests for every rule. Old scenes without devices don't change.
3. **Viewer:** devices panel and controls, badges, lights and Evening, blinds, door contact, thermostat and sensor simulation, activity, remembering, reset, the change event. Smoke test presses every control.
4. **Sample room:** a few devices, so the sample shows it off.
5. **Skill and README:** the device question, how to write devices, honest wording ("pretend for now").
6. **End to end:** a headless run on Ahmed's photos that names some devices; then `look`.

Then keep improving (ideas in `docs/ideas.md`): routines ("Good night": lights off, blinds down), devices on the floor plan, sensor history, more kinds (speaker, TV, fan, lock), and a real connection (for example Home Assistant) once Ahmed decides how.

---

## Phase 8 – Every device interactive, and a Playground

**Goal:** every twin is interactive from the start, and the person can try changes safely.
- **Devices from what Claude sees:** Claude recognises everything in the room that could be a smart device and makes it usable right away, whether or not it is smart today. There's no "smart" mark: they're all devices. The person can still name devices Claude missed.
- **Two versions of the room:**
  - **My room** (`scene.json`): the room as it really is.
  - **Playground** (`playground.json`): a copy the person can change freely, in 3D themselves or by asking Claude.
- **Moving changes across:** changes go from the Playground to My room only when the person confirms them, one at a time.

Decisions (Ahmed, 2026-12-02):
1. **No "smart" mark:** a recognised lamp is simply a device, the same as one the person names.
2. **What counts as a change:** using devices (switching, sliding) works in both views and is not a change. Only adding, removing, moving, turning or resizing furniture and devices is.
3. **Getting browser edits back:** the twin can't write files, so the Playground has a **Copy changes** button. The person pastes the result to Claude, and Claude updates the files.
4. **Accepting changes:** one at a time, with checkboxes.
5. **Claude's edits go into the Playground first**, corrections included. Claude then waits for the person to confirm before anything goes into My room.

Design, in short:
- **Recognising devices** (skill step 7, rule changed from "only devices the person names"):
  - a light for every ceiling light, floor lamp and desk lamp;
  - a plug for every TV and monitor;
  - a thermostat on every radiator;
  - a fan for every fan;
  - blinds on windows where the photos show blinds or curtains;
  - a speaker for every speaker.
  - New object types: `lamp` (table or desk lamp), `fan`, `speaker`. New device kind: `speaker` (playing, volume).
  - The device question becomes "Did I miss any devices?" in the summary.
  - **Backup:** `check` adds the obvious devices from furniture when a scene has no `devices` key at all, so older twins come alive too. An explicitly empty list stays empty.
- **Files:**
  - `spaces/<name>/playground.json` uses the same format as `scene.json`, cleaned by the same rules. It's created as a copy of the scene when missing.
  - `bundle` puts both into `twin.html`.
  - New commands:
    - `twin.py changes <name>`: lists the differences, one per object or device id: added, removed, or changed (moved, turned, resized, renamed, recoloured).
    - `twin.py accept <name> <id…|all>`: copies those changes into `scene.json`. An accepted device brings along the new furniture it sits on. Removing furniture also removes its devices.
    - `twin.py edits <name> <file>`: applies the edits pasted from the twin to `playground.json`.
    - `twin.py playground <name> --reset`: starts the Playground over from My room.
- **Day and Night** (Ahmed, 2026-12-02): the **Evening** button becomes a **Day · Evening · Night** choice in the top bar, always shown:
  - **Day:** today's daylight; the blinds dim it.
  - **Evening:** warm, low light outside and dark-blue windows.
  - **Night:** no sun, a black window and only a faint moonlight.
  - At night the room is lit only by its own lamps, so a lamp that is off makes a real difference. Shadows come from lamps that are on.
  - The choice is remembered in the browser. Routines follow it: "Good night" also switches to Night, "Morning" to Day.
- **Viewer:**
  - A **My room / Playground** switch in the top bar. My room looks and works like today: you can't edit it, but you can use its devices.
  - In the Playground, a selected object or device can be:
    - dragged across the floor;
    - turned 90°;
    - resized with number fields;
    - deleted.
  - An **Add** list of furniture types and device kinds; a new item appears in the middle of the free floor.
  - A **Changes** panel lists every difference from My room, each with a checkbox, plus:
    - **Copy changes** copies a short text: a plain summary and a block for Claude with the edits and the ticked ids;
    - **Reset playground**.
  - **Browser edits:** saved in the browser as a list of edits per id. They're replayed on top of a newer `playground.json` when Claude changes it; edits whose item no longer exists are dropped, with a note.
  - The installed app works the same: Copy changes works there too.
- **Skill:**
  - **Fix loop:** Claude edits `playground.json`, runs `bundle`, says "It's in the Playground: have a look", then waits for a yes before running `accept`.
  - **Pasted changes:** when the person pastes changes from the twin, Claude runs `edits`, then accepts the ticked ids. The person ticked them, so that is the confirmation. Then it runs `bundle`.

Steps, each working end to end before the next:
1. **SPEC first:** new object types and device kind, the devices-from-furniture backup, `playground.json`, the new commands, and the viewer's Playground and Changes panel.
2. **Recognising devices:** `check` (new types and kind, the backup, tests), viewer drawing for lamp, fan and speaker, and the skill rule. A headless run on Ahmed's photos with "no smart devices" must still give an interactive twin.
3. **Playground files:** `changes`, `accept`, `edits`, `playground --reset`, and bundling both scenes, with tests for every rule (dependencies, removals, stale edits).
4. **Viewer Playground:** the switch, select and drag, turn, resize, delete, Add, the Changes panel with checkboxes, Copy changes, and replaying browser edits. The smoke test drives all of it.
5. **Day and Night:** Day · Evening · Night replaces Evening (with lamp shadows at night) and routines follow it. Screenshots of each, with lamps on and off. The smoke test presses all three.
6. **Skill fix loop and README:** the Playground-first flow, pasted changes, and confirmation before `accept`.
7. **End to end:** headless runs for "add a sofa by the window" (Playground only, nothing accepted) and for pasted changes with some ticked; then `look`.

---

## Later (not now)

- **Angled walls and sloped ceilings** (attic rooms).

- **Upload website:** people upload photos on your site, and the server builds the twin with your API key (never with your Claude subscription: Anthropic's terms don't allow serving other people through a personal plan). Needs invite codes, limits, deleting photos after the build, and a tunnel or a small server.
- **Smart-home suggestions:** Claude reads the twin and suggests sensors, lights and devices for this room, placed in 3D, with reasons (builds on Phase 7).
- **Real devices:** connect the twin's devices to the real ones (for example through Home Assistant), so a switch in the twin switches the real light. Needs a decision on how and where the connection runs.
