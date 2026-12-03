# Ideas and improvements

The running list from the improvement loop. **Done** items say where they're logged (docs/progress.md).
**Needs Ahmed** items wait for a decision or a test only he can do.

| # | Idea | Why | Status |
|---|---|---|---|
| 1 | Rooms that aren't rectangles (`room.outline`) | L-shapes, niches, chimney breasts | Done (Phase 6) |
| 2 | **From above** view and **Sizes** | Compare the twin with a floor plan or a tape measure | Done |
| 3 | `check`: warn when a thing on top of furniture floats or sinks (monitor on a desk) | Stacked things are often a few cm off | Done |
| 4 | Deep window openings (`depth` on windows) | Ahmed's room: both windows sit in a thick wall with a deep sill | Done |
| 5 | Door swing on the floor | Shows the space a door needs; helps planning furniture | Done |
| 6 | "Stand in the room" eye-level view | Recognising the room is easier from where you'd stand | Done |
| 7 | Claude takes pictures of the twin and compares them with the photos | The biggest quality lever: Claude can't see its own twin today | Done (Ahmed: yes): `twin.py look` |
| 8 | Real tape measurements and a second room for the model tests | Honest accuracy numbers in the README | **Needs Ahmed** |
| 9 | Angled walls and sloped ceilings (attic rooms) | Remaining shape limits | Later |
| 10 | `check`: warn when something faces straight into the wall it touches | Catches the "bookcase turned the wrong way" mistake | Done |
| 11 | Automated viewer test over many unusual rooms (optional, needs Chrome and internet) | Catch viewer crashes the unit tests can't see | Done |
| 12 | `twin.py floorplan`: an SVG floor plan with sizes, made offline | A printable plan to share or check with a tape measure | Done |
| 13 | Ceiling height shown with Sizes | The one size that wasn't visible | Done |
| 14 | `check`: scale warning from doors and beds | Unmeasured rooms drift in size; standard-size things catch it | Done |
| 15 | Free floor area in the room panel | "How much space is left?" is the first question people ask | Done |
| 16 | A link can open a view (`twin.html#plan`, `#inside`) | Send someone straight to the floor plan | Done |
| 17 | `check`: reach warning (floor you can't walk to from the door) | Catches furniture placed across the room | Done |
| 18 | Fresh README pictures (3D view and floor plan) | The README picture predates From above, Sizes and the floor plan | Done |
| 20 | Gaps from the selected object to the walls (with Sizes) | "How much room is beside the bed?" | Done |
| 19 | Headless end-to-end run of the skill on Ahmed's photos with all new warnings | Make sure the new warnings help the model and don't confuse it | Done |
| 21 | Twin works offline: Three.js stored in the repo and put into `twin.html` by `bundle` (about +1 MB) | No internet needed to open a twin | Done (Ahmed: yes) |
| 22 | Escape clears the selection | Keyboard users | Done |

### Phase 7 follow-ups (smart devices)

| # | Idea | Why | Status |
|---|---|---|---|
| 23 | Routines: one-tap "All lights off", "Good night" (lights off, blinds down), "Morning" (blinds up, heating 21 °C) | That's how people really use a smart home | Done |
| 24 | Devices on the floor plan picture (`floorplan.svg`) | The printed plan shows where the devices are | Done |
| 25 | Sensor history: a small chart of the last minutes in the selected sensor | Sensors are about trends, not one number | Done |
| 26 | Light colour: warm/neutral/cool choice for lights (the `color` state already exists) | Common smart-bulb control | Done |
| 27 | Automations (pretend): "When there's motion in the evening, turn the light on" | Shows what a smart room can do | Done (one: lights on with motion in the evening) |
| 28 | More kinds: fan, lock, speaker, window opener | More real setups fit | Done: fan and lock (speaker and window opener later) |
| 29 | Connect real devices (for example Home Assistant through the `twin:device` event) | The goal behind Phase 7 | Needs Ahmed (how and where the connection runs; it needs the network) |
| 30 | Claude suggests devices for the room (placed in 3D, with reasons) | From PROMPTS.md "Later" | Later |

### Phase 9 (phone scans, tap-to-use, customise everything, tour)

| # | Idea | Why | Status |
|---|---|---|---|
| 31 | Tap a device's symbol in 3D to use it, with a quick card | The panel was the only way to switch things | Done |
| 32 | Panel tabs (Room, Devices, Edit, Settings) and a furniture search | The panel had grown into one long scroll | Done |
| 33 | Customise everything in the Playground: colours, type, duplicate, room size and colours, doors and windows, undo/redo, keys | "Find everything they need and make all the edits they want" | Done |
| 34 | Settings: units (m, cm, ft-in), theme, what's shown, shadows | People outside metric countries; slow laptops | Done |
| 35 | Measure tool and Save picture | Check a gap ("does the sofa fit?") and share a view | Done |
| 36 | First-visit tour and Help card | The twin has many features; nobody reads a README | Done |
| 37 | 3D scans from an iPhone Pro (`twin.py scan`) | Exact sizes and door/window positions instead of estimates | Done (needs a real scan to tune: **Ahmed**, if he has an iPhone Pro) |
| 38 | Doors and windows found in the scan as text (gaps in the wall lines), not only in the picture | Even less for Claude to read off a picture | Later, after a real scan |
| 39 | Walk with W/A/S/D in the Inside view | Feels like being in the room | Later |
| 40 | Snap furniture to walls and to each other when dragging | Fewer "20 cm off the wall" placements by hand | Later |
| 41 | Ask Claude from inside the twin (a "Copy question for Claude" button with the selected thing) | Shorter path from "that's wrong" to a fix | Later |
| 42 | Tap a symbol → Devices tab with the row highlighted (no card over the room); a slim bar on phones | Ahmed: the card blocked the view and cut titles | Done |
| 43 | Added, duplicated or retyped furniture brings its device | Ahmed's two new lamps had no switch | Done |
| 44 | The tour lets you try things while it runs ("✓ Nice") | Ahmed: the twin was frozen during the tour | Done |
| 45 | Plant sensors: soil moisture, notice, Watered, yellow leaves, "Water the plants" | Idea from a friend of Ahmed's | Done (pretend) |
| 46 | Plant care hints by kind ("a cactus wants 15%, a fern 45%") when Claude recognises the plant | Better default levels than 30% for everything | Later |

