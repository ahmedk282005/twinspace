# TwinSpace – specification

The contract for everything in this repo. If something here has to change, change this file first.

---

## §1 Folders and files

Each room is a **space**: a folder under `spaces/`.

```
spaces/<name>/
  photos/        the person's photos (any names; .jpg .jpeg .png .webp .heic .heif)
  plan/          optional floor plan of the room or home: images as above, or .pdf (at most 5 files)
  scan/          optional 3D scan of the room from a phone app, exported as .obj (at most 1 is used)
  notes.txt      optional measurements and hints, plain text; lines starting with # are help text and are ignored
  work/          prepared copies of the photos (and plan images, in work/plan/) that Claude looks at (generated, never edited by hand)
  scene.json     the twin as data (§3): "My room", the room as it really is
  playground.json  optional: the Playground, a copy of the scene to try changes in (same format, §3; made by `twin.py playground`)
  twin.html      the 3D view: viewer + scene + Playground in one file (§7)
  floorplan.svg  optional floor plan picture made from the scene (§4 `floorplan`)
```

- `<name>`: lowercase letters, digits and hyphens, 1–40 characters, starting with a letter or digit (`my-room`, `office-2`). Every `twin.py` command checks the name first and exits 1 with a plain explanation if it doesn't match, so nothing can be read or written outside `spaces/`.
- Only `spaces/example-room/scene.json`, `twin.html` and `floorplan.svg` are committed. Everything else under `spaces/` is ignored by git.

`notes.txt` template, written by `twin.py new`:

```
# Notes for Claude. Lines starting with # are ignored.
# One real measurement makes every size in your twin more accurate. Examples:
# The room is 3.6 m wide and 4.2 m long.
# My desk is 1.4 m long.
# The ceiling is about 2.5 m high.
```

---

## §2 Coordinates

All lengths in metres.

```
            north wall (main window), z = 0
   (0,0) ┌──────────────────────────────┐ x = width
         │                              │
  west   │            room              │   east
  wall   │                              │   wall
  x = 0  │                              │
         └──────────────────────────────┘ z = length
                    south wall
```

- **North** is the wall with the main window. If there is no window: the wall opposite the door. If neither helps: the wall in the first photo.
- `x` runs along the north wall from west (0) to east (`room.width`). Standing in the room and facing north, west is on your left.
- `z` runs from the north wall (0) to the south wall (`room.length`).
- Heights are measured from the floor.
- `width` and `length` are the **inside** sizes of the room. Walls are drawn outward from these edges, so an object whose back touches x = 0 really touches the inside of the west wall.
- These names are internal. "North" is the window wall, not the compass direction. Anything shown to the person says which wall it means (for example "window wall", "door wall"), never just "north" or "west" on its own.
- **Room shapes.** Most rooms are rectangles: `width` × `length`, nothing else. A room with corners that aren't all on the four outer sides (an L-shape, a recess or alcove, a chimney breast or pillar against a wall, a cut-off corner) gets an `outline` (§3): its floor's corners in order, with every wall running north–south or east–west. Then `width` and `length` are the outline's bounding box. Every wall faces one of the four directions (the way its outside points), and **the north wall** means the longest wall facing north, and so on; the other walls are known by their number. Angled walls, round walls and sloped ceilings aren't supported: such a room is simplified to the nearest outline with straight walls, and `confidence.notes` says so.

---

## §3 Scene format (version 1)

### Example

```json
{
  "version": 1,
  "name": "Student room",
  "units": "m",
  "room": { "width": 2.8, "length": 5.1, "height": 2.6, "floor": "#5b4636" },
  "openings": [
    { "id": "window-1", "kind": "window", "wall": "north", "from": 0.95, "to": 2.25, "bottom": 0.9, "top": 2.3 },
    { "id": "door-1", "kind": "door", "wall": "south", "from": 1.65, "to": 2.55, "bottom": 0, "top": 2.05 }
  ],
  "objects": [
    { "id": "desk", "type": "desk", "label": "Desk under the small window",
      "at": [0.4, 0.85], "size": [1.6, 0.8, 0.75], "rot": 90, "elevation": 0, "color": "#d9b98f" }
  ],
  "confidence": { "room_size": "estimated", "notes": ["Ceiling height guessed from the door."] },
  "source": { "photos": ["IMG_0412.jpg", "IMG_0413.jpg"], "measurements": "none", "made_by": "Claude Opus 5.5",
              "made_at": "2026-12-01T21:00:00+01:00" }
}
```

### `room`

| Field | Meaning |
|---|---|
| `width` | length of the north wall (x) |
| `length` | length of the west wall (z) |
| `height` | ceiling height |
| `floor` | optional floor colour `#rrggbb` |
| `wall` | optional wall colour `#rrggbb` (left out: a light warm white) |
| `outline` | optional: the floor's corners `[[x, z], …]` in order, for rooms that aren't rectangles (see below) |

**`outline`** (optional). At least 4 corners, in order around the room (either direction), without repeating the first corner at the end. Each wall, from one corner to the next and from the last back to the first, runs either along x or along z: no angled walls. The smallest x and the smallest z are both 0. **Wall numbers:** wall `i` runs from corner `i` to corner `i + 1` (the last wall back to corner 0). An L-shaped room whose south-east part is missing:

```json
"room": { "width": 4.0, "length": 5.0, "height": 2.5,
          "outline": [[0, 0], [4.0, 0], [4.0, 3.0], [2.5, 3.0], [2.5, 5.0], [0, 5.0]] }
```

Wall 0 is the north wall, wall 1 the upper part of the east side, wall 2 the step running east–west at z = 3, wall 3 the lower east side at x = 2.5, wall 4 the south wall, wall 5 the west wall. A small recess (a window niche 0.3 m deep) is four extra corners. Without `outline`, the room is the rectangle `[[0,0],[width,0],[width,length],[0,length]]`, so walls 0–3 are north, east, south and west.

### `openings[]`: doors and windows

| Field | Meaning |
|---|---|
| `id` | unique, e.g. `door-1` |
| `kind` | `door` or `window` |
| `wall` | `north`, `south`, `west` or `east`; in a room with an `outline`, the wall number (0, 1, 2, …) |
| `from`, `to` | position along the wall: x for walls running east–west (north/south), z for walls running north–south (west/east). Always room coordinates, never measured from the wall's own start |
| `bottom`, `top` | heights; doors always start at 0 |
| `hinge` | optional, doors only: `left` or `right`, the side the hinges are on, seen from inside the room looking at the door (the handle is on the other side). The door opens into the room. Left out: the swing isn't drawn |
| `depth` | optional, windows only: how far the glass sits back from the room side of the wall, for a window in a thick wall with a deep sill (0.25–0.5 m is common in older buildings). Left out: an ordinary window in the middle of the 12 cm wall |

### `objects[]`

| Field | Meaning |
|---|---|
| `id` | unique, stable, lowercase with hyphens |
| `type` | one of the types below; anything else becomes `other` |
| `label` | short, specific name shown in the viewer ("Wardrobe by the door") |
| `at` | `[x, z]`: centre of the footprint on the floor |
| `size` | `[w, d, h]` in the object's own frame: width across its front, depth front to back, height |
| `rot` | the direction its **front** faces: `0` south (+z), `90` east (+x), `180` north (−z), `270` west (−x) |
| `elevation` | height of its bottom above the floor (a TV on the wall, a monitor on a desk, a shelf on a wall) |
| `color` | optional main colour `#rrggbb` |
| `notes` | optional, one short sentence ("partly hidden behind the door in all photos") |

**The front** of a wardrobe is its doors, of a bed its foot end, of a chair or sofa the side you sit facing, of a desk the side you sit at, of a shelf its open side, of a TV or monitor its screen. A wardrobe standing against the north wall has `rot: 0`. A desk against the west wall that you sit at facing the wall has `rot: 90`.

**Types and default sizes** `[w, d, h]` in metres (used when a size is missing):

| type | default | | type | default |
|---|---|---|---|---|
| bed | 1.0, 2.05, 0.5 | | tv | 1.2, 0.1, 0.7 |
| sofa | 2.0, 0.9, 0.85 | | monitor | 0.6, 0.2, 0.45 |
| armchair | 0.8, 0.8, 0.85 | | floor-lamp | 0.35, 0.35, 1.6 |
| chair | 0.5, 0.5, 0.9 | | ceiling-light | 0.4, 0.4, 0.08 |
| desk | 1.4, 0.7, 0.75 | | radiator | 1.2, 0.1, 0.6 |
| table | 1.4, 0.8, 0.75 | | plant | 0.4, 0.4, 1.0 |
| coffee-table | 1.0, 0.55, 0.42 | | rug | 1.6, 1.0, 0.01 |
| wardrobe | 1.2, 0.6, 2.0 | | box | 0.5, 0.4, 0.4 |
| shelf | 0.8, 0.3, 1.9 | | appliance | 0.6, 0.6, 0.85 |
| cabinet | 0.8, 0.45, 0.9 | | sink | 0.6, 0.45, 0.85 |
| nightstand | 0.45, 0.4, 0.5 | | kitchen-counter | 1.8, 0.6, 0.9 |
| fitness | 0.8, 1.0, 2.0 | | lamp | 0.3, 0.3, 0.5 |
| fan | 0.4, 0.35, 1.1 | | speaker | 0.2, 0.2, 0.3 |
| | | | other | 0.5, 0.5, 0.5 |

`lamp` is a table or desk lamp (usually standing on furniture, with `elevation`). A `fan` standing on the floor or on furniture is drawn as a standing fan; a fan whose top is within 5 cm of the ceiling as a ceiling fan.

### `devices[]`: devices you can use in the twin

Everything in the room that could be a smart device, so the twin can be used, not only looked at: every light, screen, radiator, fan and speaker, blinds the photos show, and anything the person names. It doesn't matter whether the real thing is smart today; there is no "smart" mark. **For now they are pretend:** changing a device in the twin changes only the twin (§7). A scene without a `devices` key gets devices from its furniture (§4); `"devices": []` means none.

```json
"devices": [
  { "id": "ceiling-light", "kind": "light", "label": "Ceiling light", "object": "light",
    "state": { "on": true, "brightness": 80, "color": "#ffd9a0" } },
  { "id": "blinds", "kind": "blinds", "label": "Window blinds", "opening": "window-1", "state": { "open": 100 } },
  { "id": "door-sensor", "kind": "sensor", "measures": "contact", "label": "Door sensor", "opening": "door-1",
    "state": { "open": false } },
  { "id": "climate", "kind": "sensor", "measures": "temperature", "label": "Temperature sensor",
    "at": [3.5, 1.2], "elevation": 1.5, "state": { "value": 21.5 } }
]
```

| Field | Meaning |
|---|---|
| `id` | unique among devices, lowercase with hyphens (a device may share its id with an object: the lamp object `light` and its device `light`) |
| `kind` | `light`, `plug`, `blinds`, `thermostat`, `fan`, `lock`, `speaker` or `sensor` |
| `measures` | sensors only: `temperature`, `humidity`, `motion`, `contact`, `air` or `soil` (a plant sensor in a pot: soil moisture) |
| `label` | short name shown in the viewer ("Desk lamp") |
| `object` | optional: the id of the piece of furniture the device is, or sits on (a lamp, the TV a plug powers, the radiator a thermostat valve sits on) |
| `opening` | `blinds`, `lock` and `contact` sensors: the id of the window (blinds), door (lock) or door/window (contact) |
| `at`, `elevation` | where it is when it has no `object` or `opening`: `[x, z]` and the device's height above the floor |
| `state` | its state when the twin opens (below) |
| `notes` | optional, one short sentence |

**Where it is:** with `opening` → in the middle of that opening; else with `object` → on top of that object (under it for a ceiling light); else `at` and `elevation` (default heights: light and fan 0.3 m below the ceiling, thermostat 1.5, sensor 1.5 (motion 2.2, plant sensor 0.3), plug 0.3, speaker 1.0).

**States** (each value has a default, used when it is missing):

| kind | state | default |
|---|---|---|
| `light` | `on` (true/false), `brightness` 1–100, `color` `#rrggbb` | true, 100, `#ffd9a0` (warm white) |
| `plug` | `on` | true |
| `blinds` | `open`: 0 (closed) – 100 (fully open) | 100 |
| `thermostat` | `target` 5–30 °C, `current` 5–35 °C | 21, 20 |
| `sensor` temperature / humidity / air | `value`: °C 5–35 / % 0–100 / ppm CO₂ 350–5000 | 21 / 45 / 600 |
| `sensor` motion | `detected` (true/false) | false |
| `sensor` contact | `open` (true/false) | false |
| `sensor` soil (plant sensor) | `value`: soil moisture % 0–100; `water_below`: % 5–80, below it the plant needs water | 60, 30 |
| `fan` | `on`, `speed` 1–3 | false, 2 |
| `lock` | `locked` (true/false) | true |
| `speaker` | `playing` (true/false), `volume` 0–100 | false, 30 |

### `confidence`

- `room_size`: `measured` when the person gave at least one real measurement that the sizes were scaled from, otherwise `estimated`.
- `notes`: up to 12 short sentences on what is certain and what was guessed or simplified.

### `source`

Written by the skill (§5): which photos were used, which floor plan files were used (`plan`, a list; left out if none), which measurements were given (`"none"` if none), which model made the twin if known, and when. The sample room has no `source`; the viewer then labels the twin as a sample.

---

## §4 `tools/twin.py`

Python 3.9+ standard library only. Run from the repo root: `python3 tools/twin.py <command> <name>`. Output is plain, short English lines for a non-developer to read. Exit code 0 when it worked (warnings are fine), 1 when it didn't.

### `new <name>`

Creates `spaces/<name>/photos/`, `spaces/<name>/plan/` and the `notes.txt` template (§1). If the space exists already, says so and changes nothing. Prints the photos folder path and the next step.

### `prepare <name>`

Makes the copies Claude looks at:
0. **Tidies the room's folder first**, so files that landed in the wrong place are still found (people drop everything in one folder, into a subfolder, or a photo into `scan/`). It only moves files **inside `spaces/<name>/`**, never deletes or changes one, and prints what it moved, one line per folder ("Moved 2 photos into photos: IMG_1.jpg, IMG_2.jpg"):
   - It looks at files lying in `spaces/<name>/` itself, in any subfolder of it except `photos/`, `plan/`, `scan/` and the ones TwinSpace makes (`work/`, `look/`), and in subfolders of `photos/`, `plan/` and `scan/`. Hidden files and links are left alone.
   - `.obj`, `.mtl` and other 3D formats (§4 `scan`) → `scan/`. A `.zip` → `scan/` if it holds an `.obj` or `.usdz` (a scanning app's export), and the largest `.obj` inside is unpacked next to it (`scan/<zip name>.obj`, only that file, by its name alone, at most 300 MB); other zips stay where they are.
   - `.pdf` → `plan/`. A picture whose name has "plan", "grundriss", "floor", "layout" or "blueprint" in it → `plan/`.
   - Other pictures (§1 extensions) → `photos/`. In `photos/` and `plan/` themselves nothing is moved, except an `.obj`, `.mtl`, other 3D file or scan zip → `scan/`, and a `.pdf` in `photos/` → `plan/`. In `scan/` a picture stays when an `.mtl` there names it (a scan's texture) or its name has "texture", "material" or "atlas" in it; any other picture there → `photos/`.
   - A file with the same name already in the target folder: if the two are the same bytes the copy is left where it is; otherwise the moved file gets " (2)", " (3)" … before its extension.
   - Videos (`.mov`, `.mp4`, `.m4v`) are not moved; prepare prints "note: videos can't be used, only photos: <names>".
1. Finds photos in `photos/` (extensions from §1, case-insensitive, sorted by name). None → exit 1 with "No photos in …".
2. More than 20 → exit 1, asking to keep the 20 clearest.
3. Writes upright JPEG copies to `work/`, long side at most 1568 px, same base names (`IMG_0412.HEIC` → `work/IMG_0412.jpg`). Originals are never changed.
   - macOS: use the built-in `sips` (convert HEIC/HEIF, resize, and make sure the copy is upright: phone photos often store rotation as metadata).
   - Without `sips`: copy JPEG/PNG/WebP files unchanged and list HEIC/HEIF files as "please export as JPG". If none can be used, exit 1.
4. Prints one line per prepared file (`work/…` path) so Claude knows exactly which files to look at.
5. **Floor plan:** if `plan/` has files, images get the same treatment into `work/plan/`, but with the long side at most 2576 px so printed measurements stay readable; `.pdf` files are not converted and are listed by their `plan/…` path (Claude reads PDFs directly). Plan files don't count towards the 20-photo limit; more than 5 → exit 1. An empty `plan/` is fine. Plan files are printed under a separate heading, "Floor plan:".

### `check <name>`

Reads `scene.json`, cleans it, and reports. Missing file or invalid JSON → exit 1 with the reason.

**Writing back:** the cleaned scene is written as JSON with 2-space indentation, keys in the order of §3, UTF-8, ending in a newline. The file is written **only if the cleaned scene differs** from what was read (compared as data, not as text), so a clean scene's file stays untouched. The committed sample is stored in exactly this format.

**Cleaning order:** `room` first (with its `outline`), then `openings`, then `objects`, then `devices` (within each object: `type`, `size` defaults, `rot`, then size limits, then position), then the overlap warnings, then `confidence` and the top-level fields.

**Cleaning rules** (each change that moves or drops something adds a warning):

- `room`: width and length clamped to 1–50 (default 4 and 5), height to 2–8 (default 2.6). `floor` and `wall` kept only if they are `#rrggbb` (lower-cased), otherwise left out with a warning.
- `room.outline`: corners rounded to millimetres; a last corner equal to the first is removed. A wall that is less than 2 cm off straight is made straight (the second corner moves). The outline is **dropped with a warning** (the room becomes the bounding rectangle) when: fewer than 4 corners; a corner isn't two numbers; a wall runs at an angle; a wall is shorter than 5 cm; walls cross each other; the smallest x or z isn't 0. When it's kept, `width` and `length` are set to its bounding box (no warning if they already matched within 1 cm). An outline that is just the bounding rectangle is removed without a warning.
- `openings`: `wall` not one of the four → dropped (warning). **In a room with an `outline`:** `wall` must be a wall number; a name is turned into the number of the longest wall facing that way (for example `west` → the longest wall whose outside faces west), and dropped (warning) if there is none or two are equally long (within 1 cm). The wall's own extent replaces "wall length" below: `from` is clamped to [wall start, wall end − 0.3] and `to` to [from + 0.3, wall end], along the wall's axis, and a wall shorter than 0.3 m can't hold an opening (dropped, warning). `kind` not door/window → window. If `from` > `to`, the two are swapped (warning). `from` clamped to [0, wall length − 0.3], `to` to [from + 0.3, wall length]; wall length is `width` for north/south, `length` for west/east. Doors: `bottom` = 0, `top` default 2.05. Windows: `bottom` default 0.9, clamped to [0, height − 0.35] (so the window is at least 0.3 m tall and still ends 5 cm below the ceiling); `top` default 2.2. `top` clamped to [bottom + 0.3, height − 0.05]. `depth` (windows only) clamped to [0.06, 0.8]; on a door it's removed (warning). `hinge` (doors only) must be `left` or `right`, otherwise, or on a window, it's removed (warning). Key order: `id, kind, wall, from, to, bottom, top, hinge, depth`. Missing `id` → `door-1`, `window-2`, …. **Overlapping openings:** two openings on the same wall whose `from`–`to` ranges overlap → warning naming both; the scene is not changed (the viewer copes, see §7), Claude decides which is wrong.
- `objects`: unknown `type` → `other`, label kept (warning). Missing or malformed `size` → type default. `rot` snapped to the nearest multiple of 90, then into 0–270. **Then** `size` is clamped along the room axes it actually covers: for rot 0/180, w to [0.05, width] and d to [0.01, length]; for rot 90/270, w to [0.05, length] and d to [0.01, width]. h to [0.01, height]. Missing `at` → room centre. `elevation` clamped to [0, height]; a `ceiling-light` always hangs at height − its h. The footprint (w × d, swapped for rot 90/270) must lie inside the room: the centre is clamped, with a warning when it moves more than 5 cm. In a room with an `outline` that clamp uses the bounding box, and then a footprint (any object but a ceiling light) that still reaches outside the outline by more than 5 cm (tested on a grid of points) gets a warning ("sticks out of the room"); it isn't moved, Claude decides. `id` becomes a slug of `id` or `label` and is made unique (`chair`, `chair-2`). `label` defaults to the type name, max 60 characters. `color` kept only if `#rrggbb`. `notes` max 200 characters.
- **Wall-gap warning:** a floor-standing object (not `rug`, `chair`, `ceiling-light`, `plant`, `floor-lamp`, `table`, `coffee-table`, `armchair`, `box`) whose **back** (the side opposite `rot`) is 2–15 cm from the nearest wall behind it (a wall parallel to its back that overlaps it sideways; in a rectangle, simply the wall on that side) → warning with the gap and the `at` that would put it against the wall. The scene is not changed.
- **Facing-the-wall warning:** an object with a front (not `rug`, `plant`, `ceiling-light`, `box`, `floor-lamp`, `table`, `coffee-table`, `other`, `fitness`) whose front is less than 5 cm from the nearest wall in front of it → warning naming that wall and the `rot` that would face away from it. The scene is not changed.
- **Scale warning** (only when `confidence.room_size` is `estimated`): some things have a standard size, so an unusual one suggests the whole room is drawn too big or too small. A door less than 0.6 or more than 1.05 m wide, or less than 1.9 or more than 2.25 m high, and a bed whose long side is under 1.85 or over 2.3 m → warning with its size, the usual range, and how far off the room may be compared with the middle of the range (door 0.85 m wide, 2.05 m high; bed 2 m): `"door-1" is 1.3 m wide; most doors are 0.6–1.05 m. If it is an ordinary door, everything may be drawn about 53% too big; check against the photos`. The scene is not changed.
- **Reach warning:** in a real room you can walk in from the door, so floor that can't be reached means furniture was placed across the room. Only when the room has a door. On the floor-area grid (see **Floor area**), a point is walkable when a 40 × 40 cm square around it lies inside the room and away from furniture standing below 0.5 m (except `rug`, `ceiling-light` and `chair`, which you walk on or push aside), each footprint grown by 20 cm. Walking starts just inside every door and moves between neighbouring points. If no point can be reached → warning "you can't walk in from any door: something stands right inside it". If 1 m² or more of walkable floor can't be reached → warning "about 6.5 m² of walkable floor can't be reached from the door (passages narrower than 40 cm); check that no furniture stands across the room". The scene is not changed.
- **Resting warning:** an object above the floor (elevation > 0, not a `ceiling-light`) whose footprint centre lies over another object is resting on the highest one whose top (elevation + h) is at most 15 cm above the object's bottom. If its bottom is 1–15 cm above or below that top → warning with the gap and the `elevation` that makes it sit on top ("floats 4 cm above the Desk", "sinks 3 cm into the Desk"). A `monitor`, `box` or `plant` above the floor with nothing under it → warning "nothing under it". The scene is not changed.
- **Door swing warning:** for a door with a `hinge`, a quarter circle on the floor inside the room, centred on the hinge side with the door's width as radius, is the space it needs to open. An object (not a `rug` or `ceiling-light`, bottom below the door's top) whose footprint covers part of it → warning ("Wardrobe is in the way of door-1 opening"). The scene is not changed.
- **Overlap warning:** two floor-standing objects (elevation 0, not `rug`, `chair` or `ceiling-light`) whose footprints overlap by more than 0.05 m² → warning naming both. The scene is not changed; Claude decides what's wrong.
- `devices`: **no `devices` key → devices from the furniture** (below). Not a list → dropped (warning), and the scene has none. Each device must be an object with a known `kind` (else dropped, warning); a sensor needs a known `measures` (else dropped, warning). At most 50 devices (the rest dropped, one warning). `id` cleaned like object ids (lowercase, hyphens, made unique among devices, default `<kind>-<n>`); `label` like object labels (default the kind in words: "Light", "Temperature sensor"). `object` that isn't an object's id → removed (warning). `opening` that isn't an opening's id → removed (warning); `blinds` need a window, a `lock` a door and a `contact` sensor a door or window (wrong kind → removed, warning); `opening` on other kinds → removed silently. A `blinds`, `lock` or `contact` device with no `opening` left → dropped (warning). A device with no `object` and no `opening` needs `at`: missing or malformed → the middle of the room (warning); `at` moved inside the room's rectangle; `elevation` clamped to 0–room height (default as in §3). `at`/`elevation` are removed when `object` or `opening` is set. `state`: unknown keys dropped silently, values clamped into the §3 ranges (temperatures and humidity rounded to one decimal, brightness, open and ppm to whole numbers), wrong types → default; missing values filled with the defaults, so every written device has its full state. `measures` only on sensors. Key order: id, kind, measures, label, object, opening, at, elevation, state, notes.
- **Devices from the furniture** (only when the scene has no `devices` key at all, so older scenes come alive; no warning): one device per object, in object order, with the object's id as its id and the object's label as its label, attached with `object` and default state: `ceiling-light`, `floor-lamp`, `lamp` → `light`; `tv`, `monitor` → `plug`; `radiator` → `thermostat`; `fan` → `fan`; `speaker` → `speaker`; `plant` → a `sensor` measuring `soil` (id "<plant id>-sensor", label the plant's). Then cleaned like any devices. The written scene then has a `devices` key, so this happens once.
- `confidence.room_size` not measured/estimated → estimated. `notes`: at most 12, each at most 300 characters.
- `version` = 1, `units` = "m", `name` default "My space", max 80 characters. `source` kept as it is. Top-level key order: version, name, units, room, openings, objects, devices (always written, `[]` when none), confidence, source.
- **Errors (exit 1):** no objects and no openings; `version` present but not 1.

Output example:

```
OK  Student room · 2.8 × 5.1 m · 9 objects · 2 doors/windows · room size estimated
warning: "Lava lamp": unknown type 'lava-lamp', drawn as a box
warning: "Bed" and "Wardrobe" overlap by 0.31 m²
```

With devices, the OK line adds ` · 4 devices` after the doors/windows.

**`check` also cleans `playground.json`** when it exists, by the same rules, writing it back the same way. Its warnings are printed after the scene's, each starting with `playground: `, and its errors stop the command like the scene's (`playground.json: …`).

### `bundle <name>`

Runs `check` (stops on errors), then writes `spaces/<name>/twin.html`: `viewer/template.html` with the marker replaced by the scene JSON, and `spaces/<name>/floorplan.svg` (see `floorplan`), so the two always match. Prints both paths.

- Marker in the template: the text `__TWIN_SCENE__` inside `<script id="twin-scene" type="application/json">…</script>`.
- **The Playground:** a second tag, `<script id="twin-playground" type="application/json">__TWIN_PLAYGROUND__</script>`, gets the cleaned `playground.json`, or `null` when there is none (the viewer then starts the Playground as a copy of the scene). Same rules: found by its tag exactly once, `<` written as `\u003c`, the viewer builds the marker in pieces.
- `bundle` replaces **only that one occurrence**: the marker inside the `twin-scene` tag, found by the tag, not a global text replace. If the tag or marker isn't found exactly once, exit 1 ("The viewer template is damaged").
- The viewer's own code must never contain the full marker text; it builds it in pieces (`'__TWIN_' + 'SCENE__'`) to detect the empty template.
- The `<title>` contains the placeholder `__TWIN_TITLE__`; `bundle` replaces it with the scene's `name` + " Twin", HTML-escaped (§7).
- In the inserted JSON, every `<` is written as `\u003c` (still valid JSON), so the scene can't end the script tag early or open an HTML comment. In particular no `</` appears.
- **The 3D library goes into the file**, so `twin.html` works without internet. `viewer/vendor/` holds Three.js 0.160.0 exactly as published (`three.module.min.js`, `OrbitControls.js`, `RoundedBoxGeometry.js`, `CSS2DRenderer.js`, and Three.js's MIT `LICENSE`). `bundle` replaces the template's one `<!-- __TWIN_LIBRARY__ -->` comment with one inline `<script type="module">` per file, in that order, before the viewer's own script. Each file is changed in exactly two mechanical ways: its `import {A, B as C} from 'three';` becomes `const {A, B: C} = window.__twinLib.three;`, and its one final `export {X as Y, …};` becomes `Object.assign(window.__twinLib.<three|addons>, {Y: X, …});` (with `window.__twinLib ||= {three: {}, addons: {}}` first). No `data:` or `blob:` URLs, so the file stays a valid Artifact. If a vendor file is missing, has no single final export list, or contains `</script` or `<!--`, exit 1 ("The 3D library in viewer/vendor/ is missing or damaged. Get a fresh copy of TwinSpace."). The library's licence comment stays in the file.

### `look <name>`

Takes pictures of the twin so the agent can check its own work against the photos. Runs `bundle` first (stops on errors), then opens `spaces/<name>/twin.html` in a hidden (headless) browser on this computer and writes PNGs to `spaces/<name>/look/`: `3d.png` (the normal 3D view), `above.png` (From above, which shows the sizes) and `inside.png` (Inside), each 1280 × 800. Prints each path. The browser only opens the local file; nothing goes to the internet (the library is in the file).

- Browser: the first that exists of Google Chrome, Chromium and Microsoft Edge (the usual install paths on macOS, Windows and Linux, and `google-chrome`, `chromium`, `chromium-browser`, `microsoft-edge` on the PATH). None → exit 1: "To take pictures I need Google Chrome (or Chromium or Edge). Without it, check the scene by reading it."
- Command: `--headless=new --use-angle=swiftshader --enable-unsafe-swiftshader --hide-scrollbars --window-size=1280,800 --virtual-time-budget=8000 --screenshot=<png> <file URL>`, a fresh temporary `--user-data-dir`, 90 s timeout per picture. The views are chosen by the file URL's `#plan` / `#inside` (§7 links).
- A picture that isn't written, or is under 5 KB (a blank page) → exit 1: "The pictures came out empty. Check the scene by reading it instead."
- `look/` is regenerated each time (old PNGs in it are deleted first; nothing else there is touched).

**Floor area** (viewer room panel and `floorplan` title, computed the same way): the area of the outline (or rectangle), rounded to 0.1 m². The free part is estimated on a grid with step `max(0.05, ceil(√(width × length / 40 000) × 100) / 100)` m (5 cm, coarser for rooms over 100 m², so at most about 40 000 points), points at the middle of each cell: a grid point inside the room is taken when it lies inside the footprint of an object standing on the floor (elevation ≤ 1 cm), except a `rug` or `ceiling-light`. Free area = free points × step², rounded to 0.1 m².

### The Playground: `playground`, `changes`, `accept`, `edits`

**My room** is `scene.json`, the room as it really is. **The Playground** is `playground.json`: a copy to try changes in, by the person in the twin (§7) or by Claude when asked. Nothing moves from the Playground into My room until the person confirms it. Each of these commands checks both files first (stops on errors), and `accept`, `edits` and `playground` finish by bundling (`twin.html` and `floorplan.svg`), so the twin always matches the files.

**Changes** are the differences between the two, one per thing, compared by id after cleaning:
- `room`: the room's size, height, floor colour, wall colour or outline differ → "Changed: the room (size)" (words: size, height, floor colour, wall colour, shape).
- `opening:<id>`: a door or window added, removed, or changed (position, height, hinge, depth).
- `<id>`: a piece of furniture added, removed, or changed. What changed is named: moved (`at`), turned (`rot`), resized (`size`), raised or lowered (`elevation`), renamed (`label`), recoloured (`color`), type.
- `device:<id>`: a device added, removed, or changed (kind, label, where it is). **A device's state is never a change**: using a device isn't editing the room.
- `name`, `confidence`, `source` and `notes` are not changes; they come along with any accepted change (from the Playground).

#### `playground <name> [--reset]`

Makes `playground.json` as a copy of the cleaned `scene.json` when it doesn't exist ("Playground made from My room."), otherwise says it exists and changes nothing. With `--reset`, overwrites it with a fresh copy ("Playground reset to My room."). Then bundles.

#### `changes <name>`

Lists the changes, one per line, in the order room, openings, objects, devices: `<change id>  <Added|Removed|Changed>: <label> (<what>)`, for example `sofa  Added: Sofa by the window` or `desk  Changed: Desk on the west wall (moved, turned)`. No Playground or no differences → "The Playground is the same as My room." Exit 0.

#### `accept <name> <change id…|all>`

Copies the named changes from the Playground into `scene.json` (added or changed things take the Playground's version, removed things are removed), then cleans and writes the scene and bundles. Prints one line per accepted change and how many changes are left.
- **Things that belong together come along**, with a line saying so: a device whose `object` or `opening` exists only in the Playground brings that object or opening; removing furniture or an opening also removes the devices on it from My room.
- An unknown change id → that id is listed as "not a change" and nothing is written (exit 1). `all` makes My room equal to the Playground.
- `name`, `confidence` and `source` are taken from the Playground.

#### `edits <name> <file>`

Applies edits the person made in the twin's Playground (§7 **Copy changes**), so they reach the files. `<file>` holds the pasted text; the edits are the JSON between `<twinspace-edits>` and `</twinspace-edits>`:

```json
{ "twinspace": "edits", "version": 1, "scene": "Bedroom",
  "edits": [ { "op": "set", "item": "object", "added": true, "value": { "id": "sofa", "type": "sofa", "...": "..." } },
             { "op": "remove", "item": "device", "id": "desk" } ],
  "keep": ["sofa", "device:desk"] }
```
- Makes the Playground first when there is none. Applies the edits in order: `set` replaces the object, device or opening with that id (or adds it when `added` is true); `remove` removes it. A `set` without `added` for an id the Playground no longer has → skipped, with a line saying so (Claude changed the Playground meanwhile). `item` is `object`, `device`, `opening` (a door or window) or `room`; a `room` edit is `{ "op": "set", "item": "room", "value": { …the whole room… } }` and replaces the Playground's room. Removing an opening also removes the devices on it.
- Then cleans `playground.json` and **accepts the `keep` ids** (as `accept`): the person ticked them in the twin, so they are confirmed. Ids in `keep` that are no longer changes are skipped with a line.
- No `<twinspace-edits>` block or broken JSON → exit 1 ("I couldn't find the changes in that text. In the twin's Playground, press Copy changes and paste everything.").

### `scan <name>`

Reads a 3D scan of the room (§1 `scan/`) and turns it into what Claude can use: measured sizes as text, and a picture from above. Standard library only; nothing leaves the computer. `prepare` runs it too when `scan/` has a file, under its own heading "3D scan:" after the floor plan.

- **Which file:** the largest `.obj`. Other 3D files (`.usdz`, `.ply`, `.glb`, `.gltf`, `.fbx`, `.stl`, `.dae`, `.zip`) → a line asking to export as OBJ instead (exit 1 for `scan`; for `prepare` only a warning line, because photos still work). No scan file → `scan` says so (exit 1); `prepare` says nothing. Files over 300 MB → exit 1 ("too big: export a smaller scan, or only the room").
- **An OBJ** (a mesh from a LiDAR scan, in metres, usually Y up; Z is taken as up when the lowest 1 % of the scan's size along Z holds over 1.3 times as many points as along Y, because the floor is a big flat area at the lowest level): only the vertices are read (above 400 000 of them, a random 400 000: not every n-th one, because files often list points in a pattern). The floor is the lowest well-filled 5 cm level, the ceiling the highest level at least 1.8 m above it with at least a quarter as many points as the fullest level (so the top of a wardrobe is not taken for it), or "not in the scan". The walls are turned to run straight across the picture: the turn (0–90°, 0.5° steps) that makes the points between 1.2 and 1.9 m above the floor line up best on a 2 cm grid. The walls are the strongest lines of those points in the outer third on each side; width and length are measured between them.
- **Writes** `work/scan/top.png`: the room seen from above at 1 px per cm (at most 2000 px), on a 1 m grid with metre numbers along the top and left. Only points up to 1.95 m above the floor are drawn, each as a 3 cm block coloured by its height (floor light grey, darker the higher, the highest on top), then the grid, then a thin red frame just outside the measured walls (outside, so it doesn't cover doors and windows). So furniture shows as grey shapes with its height readable from the shade, the walls as dark lines, a door as a gap in a wall line and a window as a lighter part of it (only the wall under the sill is left); tall cupboards show as dark outlines.
- **Prints** the file used, the picture's path, the room's width × length (top side × left side of the picture) and the ceiling height, each in metres with two decimals, and how to read the picture ("darker = higher", gaps are doors, lighter parts of a wall windows), and that the top of the picture is not necessarily the window wall: Claude matches the sides with the photos.
- **Not in metres:** a room under 1.2 m or over 30 m on a side, or a ceiling under 1.8 m or over 6 m → a warning that the scan may not be in metres (photo-based scans often aren't): use it for the shape and proportions, and ask for one measurement.
- `.mtl` and texture files next to an OBJ are ignored.

### `floorplan <name>`

Runs `check` (stops on errors), then writes `spaces/<name>/floorplan.svg`: a floor plan of the room seen from above, window wall at the top, that opens in any browser and needs no internet. Prints its path.

- Scale 100 px per metre, with a margin of 0.8 m around the room. Plain SVG, standard library only (built as text, all labels XML-escaped), light background, dark ink.
- Walls: the room outline (or rectangle) drawn as a 12 cm thick band outside the room edges, like the viewer. Windows: a gap in the band with two thin lines (and the window's `depth` as an outward notch). Doors: a gap; with a `hinge`, the door line and its quarter-circle swing.
- Furniture: every object's footprint as a rectangle with a thin outline, rugs dashed, things above the floor (elevation > 0) drawn lighter, ceiling lights left out. Each label in the middle of its rectangle when it fits, otherwise left out (the list below the plan names them all).
- Sizes: each wall's length (walls of 0.5 m or more) written just outside it, beyond any deep window, the room's name and size as a title ("Bedroom · 3.6 × 4.2 m · estimated") with the floor area and free area, the main walls' names ("North · window wall") beyond the lengths, and a 1 m scale bar.
- A short list under the plan: each object's number and label, matching small numbers in the rectangles.
- Smart devices (when the scene has any): a small yellow circle with a letter (A, B, C…) at each device's place seen from above (on a door or window: just inside its middle, several on one opening side by side; on an object: its centre; otherwise `at`), moved aside when it would sit on another marker or number, and a second list "Devices" under the objects: letter, label and kind in words ("Temperature sensor").

---

## §5 The `build-twin` skill

File: `.claude/skills/build-twin/SKILL.md`. Its description must make Claude use it whenever someone wants a 3D twin or 3D model of a room from photos. It is written for **the person's Claude**, and the person may not be a developer. The skill must make Claude do this:

**Tone:** plain language, short messages, say what you're about to do. Never mention JSON, coordinates or Python to the person unless they ask. Don't change files outside `spaces/`.

1. **Start.** One sentence: what will happen and that it takes a few minutes. If the person named the room ("my bedroom"), use a matching space name (`bedroom`); otherwise use `my-room`. If that space already has a `scene.json`, ask whether to improve the existing twin or start again from the photos.
2. **Space.** `python3 tools/twin.py new <name>`.
3. **Photos.** If `photos/` is empty, ask for them in one short message:
   - 4–12 photos. Stand in each corner and photograph the opposite corner, then one photo of each wall. Daylight or lights on, the door visible.
   - Where to put them: give the full folder path. On macOS, also open the folder in Finder (`open spaces/<name>/photos`) so they can drag the photos in.
   - **Floor plan:** in the same message, say: "If you have a floor plan of the room or your home (a drawing, a PDF, or a photo of one, for example from your rental contract or estate agent), put it in the `plan` folder too. It gives me the exact measurements." Give the full `plan/` path.
   - **3D scan:** in the same message, one short paragraph: an iPhone Pro (12 Pro or newer Pro) or an iPad Pro (2020 or newer) has a LiDAR scanner; link Apple's list of models (https://support.apple.com/guide/iphone/aside/iphc07537a89/ios). With the free **3d Scanner App** they walk around the room once, export the scan as **OBJ** and put the file in `scan/` (give the full path). It gives the exact room size and where the doors and windows are. Optional, like the plan.
   - Say "Tell me when they're in."
   Then wait. Don't continue without photos. A plan and a scan are optional; don't wait for them.

   **Ask for a plan any time it would help**, not only here: when sizes are uncertain, when the room isn't a simple rectangle, or when the person says sizes look wrong in the fix loop. Ask at most once per reason, and never insist.
4. **Prepare.** `python3 tools/twin.py prepare <name>` (it first moves misplaced photos, plans and scans into the right folders and says so; Claude tells the person in one line). If the person put the files somewhere outside the room's folder (the Desktop, Downloads), Claude asks where and **copies** them into the right folder (the originals stay), then runs prepare again. If it asks for JPG exports or fewer photos, pass that on in plain words and wait. If `scan/` has a file it also measures the scan (§4 `scan`); a warning about the scan's format is passed on ("Could you export the scan as OBJ?") but doesn't stop the twin.
5. **One measurement (optional).** Skip this step if a floor plan gives the room's size, or a scan was measured without a "may not be in metres" warning. Suggest the iPhone's **Measure** app if they have no tape measure. Otherwise, if `notes.txt` has no real lines, ask once: "Do you know one measurement? For example the room's width, or how long your bed or desk is. 'Skip' is fine." Write the answer into `notes.txt`. (There's no question about devices: step 7b.)
6. **Look.** View every file that `prepare` listed. Before writing the scene, write a short inventory for yourself (not shown to the person unless useful):
   - which wall is north and why; which photo shows which wall;
   - the room's shape: a rectangle, or does it need an `outline` (an L-shape, a recess at least 20 cm deep such as a window niche, a chimney breast or pillar against a wall)? Smaller bumps aren't drawn; say so in `confidence.notes`. A floor plan shows the shape best;
   - doors and windows per wall, with rough positions;
   - furniture per wall, **deduplicated across photos** (one wardrobe seen in three photos is one wardrobe);
   - sizes: start from the measurement if there is one, otherwise from known sizes (door about 0.9 × 2.05 m, single bed about 0.9 × 2.0 m, desk height 0.75 m, ceiling about 2.5 m, light switch about 1.05 m high, radiator under a window); make sizes agree with each other across photos;
   - what you couldn't see and had to guess.
   - **If there is a 3D scan:** view `work/scan/top.png`. Its sizes are measured: take the room's width and length and the ceiling from it, and the positions of doors (gaps in the wall lines) and windows (lighter parts of a wall line) along each wall, read off the 1 m grid. Match the picture's sides with the photos (where the window and door are) to know which side is north; turn or mirror your reading, not the facts. Furniture shapes in the picture give positions and footprints; the photos say what each one is. If `scan` warned that the scan may not be in metres, use it only for the shape and proportions and ask for one measurement. A scan beats estimates from photos; a readable floor plan and a scan should agree, and if they don't, trust the scan for this room.
   - **If there is a floor plan:** find this room on it (a plan of a whole home shows many rooms; ask if it's unclear which one). Take the room's width and length, and the positions of doors and windows, from the plan; they beat any estimate from photos. Scale furniture from those walls. Furniture still comes from the photos (plans often show none, or old furniture). If the plan disagrees with the photos (a wall moved, a door missing), trust the photos for what exists and say so in `confidence.notes`. A north arrow on the plan doesn't change §2: north is still the window wall.
7. **Write** `spaces/<name>/scene.json` as in §3. Only include what is visible in the photos. Furniture that stands against a wall goes against that wall. Fill `confidence` honestly and fill `source`. Sizes taken from a readable floor plan or a scan in metres count as `measured`; `source.measurements` then says so (for example `"floor plan: 3.62 × 4.18 m"` or `"3D scan: 3.50 × 4.20 m, ceiling 2.50 m"`) and `source.plan` lists the plan files used.
7b. **Devices.** Make every device that could be smart usable, whether or not it is smart today, and without asking: a `light` for every ceiling light, floor lamp and desk lamp (add the lamp as an object; a table or desk lamp is type `lamp`), a `plug` for every TV and monitor, a `thermostat` on every radiator, a `fan` for every fan, a `speaker` for every speaker, a plant sensor (`sensor` measuring `soil`, with the plant's label) on every plant, `blinds` on every window where the photos show blinds or curtains, and any other device the photos clearly show (a thermostat or sensor on the wall). Attach each to its object or opening. Never invent things the photos don't show. In the summary, list them in one line, say once that switching them is pretend for now, and ask "Did I miss any devices?" (they go into the Playground like any change).
8. **Bundle.** `python3 tools/twin.py bundle <name>`. Fix every error. Read the warnings: fix real mistakes (overlaps, things pushed back into the room), and leave the ones that are fine. Then **look**: `python3 tools/twin.py look <name>` and view the three pictures next to the photos: windows, door and each piece of furniture where the photos show them, facing the right way, sizes in proportion. Fix and look again (at most three rounds). If `look` can't take pictures (no browser), re-read `scene.json` against the photos once instead. The skill numbers this self-check as its own step, so its step numbers after 8 are one higher than here.
9. **Show.** Open `twin.html` (`open` on macOS, `xdg-open` on Linux, `start ""` on Windows). If opening fails, give the full path to double-click. One line on how to use it: the tour starts by itself the first time (Help brings it back); drag to turn, click furniture, tap a round symbol to use a device.
10. **Summary.** Three to five lines: room size (measured or estimated), what's in the twin, the devices you made usable, what was uncertain. Then: "Does anything look wrong? Tell me like 'the bed is against the other wall' and I'll fix it." Also say, once, that the twin has a **Playground** where they can try changes themselves (move, add or remove furniture and devices) without changing their room.
11. **Fix loop, through the Playground.** The first `scene.json` is My room. **From then on every change goes into the Playground first**, corrections included:
    - `python3 tools/twin.py playground <name>` (makes it if missing), change `playground.json` as the person says, check it (`python3 tools/twin.py check <name>`), then `python3 tools/twin.py changes <name>`. Tell them: "It's in the Playground: reload the twin and switch to Playground to see it. Shall I put it into your room?" Then **wait**.
    - Only on a clear yes: `python3 tools/twin.py accept <name> <ids>` (only the changes they agreed to), and tell them to reload.
    - **Pasted changes:** when the person pastes text from the twin's **Copy changes** (it contains `<twinspace-edits>`), save it to `spaces/<name>/work/edits.txt` and run `python3 tools/twin.py edits <name> spaces/<name>/work/edits.txt`. The ticked changes go into their room right away (ticking was their confirmation); tell them which, and which stay in the Playground.
    - If they correct sizes and there's no floor plan yet, ask once whether they have one (step 3).
    - Furniture that is a device (lamp, TV, monitor, radiator, fan, speaker, plant) always comes with its device (step 7b), also when it's added or its type changes in the fix loop.
12. **Make it an app.** When the person is happy, offer to turn the twin into an app they can open like any other app on their computer (for example "Bedroom Twin" in the Dock), using Claude's Artifacts:
    - **Ask first**, in plain words: "I can put your twin into your Claude account as a private page, and you can then install it as an app from the Claude desktop app. Only the 3D model goes there (room size and furniture), never your photos or floor plan. It stays private unless you share it. Shall I?" Publish only on a clear yes.
    - On yes: publish `spaces/<name>/twin.html` with Claude's Artifact tool as a new, private artifact (title: the room name plus "Twin", 2–4 words; icon: `home`). Save the returned link in `spaces/<name>/app.txt` so later fixes update the same app instead of making a new one.
    - Give them the link and tell them to open it in the Claude desktop app, click **Share**, then **Install as app**. Then it opens from the Dock or Launchpad without Terminal or Claude Code.
    - After changes later (accepted into My room, or tried in the Playground): republish `twin.html` to the link in `app.txt`; the installed app shows the new version.
    - If the Artifact tool isn't available in this session (another agent, an older Claude Code, or Artifacts turned off for the account), say that the app step isn't possible here, and that `twin.html` works just as well with a double-click. Never upload the twin anywhere else instead.
13. **End.** Tell them: `twin.html` is one file they can keep or send to a friend, and it works without internet. Their photos, floor plan and scan stay in their folder (Claude only looks at the picture from above, without colours): apart from this Claude conversation looking at them, TwinSpace sends them nowhere. If they made the app: only the 3D model is in their Claude account, as a private page.

If `python3` isn't available: say so plainly and suggest installing Python 3 (on macOS, running `python3` once offers to install it). Don't hand-build `twin.html` instead.

---

## §6 Permissions: `.claude/settings.json`

So the person isn't asked to approve every step, the project settings pre-allow only:
- running `python3 tools/twin.py` with any arguments;
- opening files and folders inside `spaces/` with `open` / `xdg-open`;
- reading, writing and editing files inside `spaces/`.

Nothing else is pre-allowed. Everything else asks as usual. In particular, publishing an Artifact (§5 step 12) is **never** pre-allowed: it puts the twin into the person's Claude account, so they approve it each time.

---

## §7 Viewer: `viewer/template.html`

One file: HTML, inline CSS, one inline `<script type="module">`. Three.js 0.160.0: in a bundled `twin.html` it is inside the file (see §4 `bundle`) and the viewer takes it from `window.__twinLib`, so the twin needs no internet. The unbundled template (and any file without `window.__twinLib`) falls back to jsDelivr through an import map (`three` → `https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js`, `three/addons/` → `…/examples/jsm/`). OrbitControls, RoundedBoxGeometry and CSS2DRenderer from the addons. No local imports and no `fetch`, so it works from `file://`.

**Also a valid Claude Artifact** (§5 step 12), so the same `twin.html` can be published and installed as an app without changes:
- a `<title>` of 2–4 words: the scene's `name` plus "Twin" ("Bedroom Twin"); the template holds a placeholder title that `bundle` fills in (HTML-escaped). The empty template's title is "TwinSpace";
- inline scripts only (the library inside the file, §4), plus the jsDelivr fallback at the exact version 0.160.0; no other external resources;
- colours defined as CSS variables on `:root`, with a dark version under `@media (prefers-color-scheme: dark)` (guarded by `:root:not([data-theme="light"])`) and under `:root[data-theme="dark"]`; `body` has an explicit background. The 3D room itself keeps its own lighting in both modes; only the page and panels follow the theme;
- works at phone width: 16 px side margins, no sideways scrolling, panels below the 3D view;
- no `localStorage` needed for anything that matters; if used at all (for example to remember the camera), wrapped in try/catch.

**Reads the scene** from `<script id="twin-scene" type="application/json">` and the Playground from `<script id="twin-playground" type="application/json">` (`null` or missing or broken → a copy of the scene, cleaned the same way). If it still contains `__TWIN_SCENE__` → show "This is the empty template. Run `python3 tools/twin.py bundle <name>`." If the JSON is broken → show that, in words. If Three.js can't load (only possible for a file without the library inside) → "The 3D library couldn't load. Check your internet connection."

**3D**
- The room is drawn from its outline (a rectangle's four corners when there is none), so one code path draws every room. Floor (`room.floor` or a light oak `#c4a27c`) in the outline's shape on a dark plinth that follows the outline; walls 12 cm thick, one per outline wall, **built outward** from the room edges (§2) and lengthened at outside corners so corners close, light warm white, split into segments around openings (overlapping openings on one wall are merged into one hole for drawing); windows with a white frame, a sill and transparent glass (a window with `depth` sits that far back, with the opening's sides and head drawn as thick wall and a deep sill); doors as wooden panels; a door with a `hinge` also gets its swing drawn on the floor as a thin quarter circle, as on a floor plan.
- **Cutaway:** walls between the camera and the room are hidden, so you always look inside. A wall is hidden when the camera is on its outer side; this works the same for the walls of an L or a recess. A short wall (under 1 m, such as the side of a niche) is also hidden when both its neighbours are, so it never stands alone like a pillar.
- Furniture: one builder per type, made of simple boxes, rounded boxes (`RoundedBoxGeometry` from `three/addons/`), cylinders and spheres, recognisable at a glance and in proportion at any size: soft parts (mattress, cushions, pillows) are rounded, beds and sofas stand on short legs, headboards and sofa arms don't grow with the object (bed: low frame, mattress, pillow and blanket; sofa: low arms, seat and back cushions; `fitness` by shape: pull-up/dip tower when h ≥ 1.5 and w, d ≤ 1.3, bench when h < 0.8, treadmill when d ≥ 1.3 and h < 1.6, otherwise a rack with a barbell; wardrobe with door line and handles; shelf with boards and a few books; chair on a star base; monitor with a glowing screen; plant with pot and leaves; radiator ribs; etc.). Unknown types: a plain box. `color` overrides the main colour.
- Each object is built around its own centre, standing on y = 0, front facing +z. Then `position = (x, elevation, z)` relative to the room's north-west corner, and `rotation.y = rot · π / 180`.
- **Wall labels:** each wall gets a small, readable label in 3D (for example "N · window wall", "S · door wall", "W", "E"), so "1.20 m from the west wall" in the panel can be matched to the room. In a room with an `outline`, only the longest wall facing each way gets that side's label; the walls of steps and recesses stay unlabelled.
- Look: see `docs/target-look.png`. Copy the 3D style and the panel layout. The screenshot's top bar (space picker, "Rebuild twin") is from the old prototype and is **not** built: a static file can't rebuild itself. The top bar has the name "TwinSpace" on the left, the **My room | Playground** switch in the middle and the **Settings** gear on the right. The view buttons float on the 3D view (below). Correct colour management, ACES filmic tone mapping (exposure ≈ 0.95), soft shadows, a hemisphere light plus a warm directional "sun" coming through the north side; a ceiling light adds a soft point light.
- Orbit with the mouse or touch, zoom, no panning, the camera can't go under the floor.
- **View buttons** (floating at the top left of the 3D view, under each other, in the same style as the toolbar on the right: an icon and a word, icons only on screens up to 760 px, the name as a tooltip): first a joined group of three where one is pressed, **3D** (the turnable view; pressing it when it's already on puts the camera back where it started, as "Reset view" did; element id `reset`), **From above** and **Inside**; then, after a small gap, two toggles, **Sizes** and **Evening**. The 3D picture is shifted about 24 px down, and on wide screens 60 px to the right (a camera view offset, so clicking still hits the right thing), so the buttons and the toolbar don't cover the room or its wall labels.
- **From above** (a toggle, `aria-pressed`): the camera looks straight down with the window wall at the top, like a floor plan; turning is off, zoom still works, every wall is shown (no cutaway), ceiling lights are hidden, and wall sizes are shown. Pressing it again returns to the 3D view.
- **Inside** (a toggle, `aria-pressed`): the camera stands in the first door, 35 cm into the room at eye height (1.6 m), looking at the room's centre, with a wider lens (62°) and a ceiling (shown only in this view). Turning and zoom work; the camera may look a little down. With no door it stands in the middle of the wall opposite the window wall. Pressing it again, or **3D**, returns to the 3D view. Only one of From above and Inside is on at a time.
- **Escape** clears the selection.
- **Links to a view:** opening `twin.html#plan` or `twin.html#inside` starts in that view, and changing the address's `#…` switches to it. Pressing 3D, From above or Inside changes the address to match (`#plan`, `#inside`, or none) with `history.replaceState`, so a copied link opens the same view; where the address can't be changed this is skipped silently.
- **Sizes** (a toggle): each wall's length ("3.60 m") is written on the floor just inside it, so the twin can be checked against a tape measure or a floor plan. It also shows the ceiling height: a thin vertical line from floor to ceiling with "2.60 m high", standing in the room corner farthest from the camera (so it's always a corner you look into); hidden From above. With Sizes on, a selected object also shows its gap to the nearest wall on each side where it doesn't touch (5 cm or more): an orange line at floor level (at its bottom if it's above the floor) from its edge to the wall, with the distance; not in the Inside view, not for ceiling lights.

**Devices** (only when the scene has `devices`; §3). **Pretend for now:** changing a device changes only the twin, never a real device, and the Devices heading carries a small **Pretend** badge whose tooltip says "Pretend for now: switching things here doesn't change your real devices." (Help says it too).
- **Panel "Devices"** (after Selected): one row per device: an icon, the label, its state in words ("On · 80%", "Open 60%", "21.5 °C", "Motion", "Closed") and a control: a switch (`role="switch"`, `aria-checked`) for `on` (light, plug, fan), for `locked` (lock) and for `open` (contact sensor: opens and closes the door or window in the twin, as you would by hand), and a range slider for `brightness` (light), `open` (blinds) `target` (thermostat, 5–30 °C in 0.5 steps) and `speed` (fan, 1–3). Motion and value sensors have no control: they report. Clicking a row's name selects the device. A line above the list says "Tip: tap a device's symbol in the 3D view to switch it."
- **Symbols in 3D (tap to use):** each device has a small round symbol (CSS2D, a `<button>` named after the device and what a tap does, so it works with the keyboard) at its place with its icon, dimmed when off and highlighted when active (motion, heating, open). Shown in every view. **Tapping a symbol uses the device**, like a light switch on the wall:
  - light, plug, fan → on/off; speaker → play/stop; blinds → fully open, or fully closed when they are open at all; lock → lock/unlock; contact sensor → open/close the door or window. It counts like a switch in the panel (saved, listed in Activity, announced).
  - Thermostat and the other sensors (and plant sensors) have nothing to switch: a tap only shows their control.
  - **Shown in the panel, nothing over the room:** after a tap the Devices tab opens and the device's row is highlighted (an accent ring and a soft background that fades after about 3 seconds) and scrolled into view inside the panel, with its switch and slider. A tap doesn't change what is selected. Nothing is drawn over the 3D view, except:
  - **On a narrow screen** (the panel is below the 3D view, so the row is off screen): a slim bar at the bottom of the 3D view for 5 seconds: the device's icon, "Monitor: On" and **Controls** (scrolls the page to the row). Tapping another symbol replaces it; Escape closes it.
  - Hovering a symbol shows its name, state and what a tap does ("Ceiling light: On · 80%. Tap to switch off").
- **Lights:** a light that is on makes its lamp object glow (emissive in the light's `color`, scaled by brightness) and adds a warm point light (no shadows) at its place, intensity by brightness; off → no glow, no light. The ceiling-light object's own built-in point light follows its device when it has one.
- **Evening** (a view button toggle, `aria-pressed`, shown only when the scene has at least one `light`): the sun and sky light drop to about a fifth and the window glass turns dark blue, so the room is lit by its own lights. Off again → daylight.
- **Plugs:** a plug on a `tv` or `monitor` turns its screen on (glowing) or off (dark); on other objects only the badge changes.
- **Blinds:** a light-grey panel with horizontal lines inside the window opening, coming down from the top: its height is `(100 − open)%` of the window. Blinds also dim the daylight: the sun's strength scales with how open the blinds are (average over windows with blinds, at least 30%).
- **Fan:** on its object (any type) or at its place: four thin blades that turn while it is on, faster with each speed step; a fan with no object hangs from the ceiling when its elevation is within 0.5 m of it.
- **Lock:** locking a door closes it in the twin (a contact sensor on that door then reads Closed); opening a locked door with its contact sensor unlocks it. The badge is red while unlocked.
- **Contact sensor:** on a door, `open` swings the door leaf about 75° into the room (around its `hinge` side; when it has none, the end nearer `from`); on a window it shows only in the badge.
- **Pretend sensors:** the thermostat moves the room's `current` temperature 0.1 °C toward `target` every 3 seconds and says "Heating" while it is more than 0.2 °C below (a radiator in the room glows faintly warm meanwhile). Temperature sensors follow the thermostat's current temperature when there is one, otherwise they drift by up to ±0.3 °C around their start value. Humidity and air drift a little. Motion sensors report "Motion" for 8 seconds at random every 20–60 seconds.
- **Routines** (a row of buttons at the top of the Devices panel; each shown only when the room has a device it changes): **All lights off** (every light off); **Good night** (lights, plugs and fans off, blinds closed, thermostats set to 18 °C, doors locked); **Morning** (blinds open, thermostats set to 21 °C); **Water the plants**. A routine changes its devices like the person would (saved, announced), and the Activity list gets one line with the routine's name instead of one per device.
- **Plant sensors** (`soil`): the state reads "Soil 58% · Fine", "· Water soon" (less than 10 points above `water_below`) or "· Needs water" (below it). The row has a **Watered** button (soil back to 100%, listed in Activity) and a "Water below" slider (5–80%). Pretend world: the soil dries by 0.5% every 3 seconds (sped up, so it can be seen), and the badge turns red while the plant needs water. A plant object with a thirsty sensor turns its leaves yellowish and droops them a little; watering brings them back. **Notice:** when a plant crosses below its level, the slim bar at the bottom of the 3D view says "<label> needs water" with **Watered** and **Show** (opens its row), for 8 seconds, and Activity lists it. A line at the top of the Devices panel names every plant that needs water. The routine **Water the plants** (shown when the room has a plant sensor) sets every plant sensor to 100%. Remembered like other states.
- **Sensor history:** the selected-device card of a temperature, humidity, air or plant sensor or a thermostat shows a small line chart of its readings since the twin opened (one point every 3 seconds, the last 60), with the lowest and highest value. Not remembered between visits.
- **Automation** (only when the room has a motion sensor and a light): a switch under the routines, "Lights on when there's motion in the evening", off at first. When it is on, Evening is on and a motion sensor detects motion, every light that is off goes on (like a routine: saved and announced) and Activity says "Motion: lights on". Remembered in the browser like the devices (key `twinspace:<scene name>:automation`); Reset devices turns it off.
- **Light colour:** a light's selected-device card has three colour choices, Warm (`#ffd9a0`), Neutral (`#fff1dc`) and Cool (`#dce8ff`), as buttons with `aria-pressed`; the chosen colour tints its glow and its light.
- **Activity** (a folding section after Devices, closed at first, titled "Activity (N)", hidden while nothing has happened): the last 20 changes, newest first, with the time ("14:02 Ceiling light: off", "14:03 Door sensor: open", "14:05 Motion sensor: motion"). Drift isn't listed.
- **Remembered:** states are saved in the browser (`localStorage`, key `twinspace:<scene name>:devices`; wrapped in try/catch, so where that isn't allowed it simply doesn't remember) and restored when the twin opens again, for devices whose id and kind still match. **Reset devices** (button in the Devices panel) goes back to the scene's states and clears the activity.
- **The seam for real devices later:** every change made in the twin (not drift) is announced as `window.dispatchEvent(new CustomEvent('twin:device', { detail: { id, kind, state } }))`. Nothing listens yet; a future connection to real devices hooks in here.
- **Selected device:** label, kind (and what it measures), where it is in words (on which object or opening, or its nearest walls), its state and the same control as in the list.

**My room and Playground** (§4 The Playground). The middle of the top bar is a two-part switch, **My room** | **Playground** (buttons with `aria-pressed`); the link `#playground` opens the Playground. Switching rebuilds the 3D room from the other scene and keeps the camera and view (From above, Inside). Devices work in both, each with its own remembered states (`twinspace:<scene name>:devices` and `…:playground-devices`).
- **My room** is today's twin: nothing can be edited. When the Playground differs, the room panel says "The Playground has N changes you haven't kept." with a link that switches to it.
- **Playground**: while there are no changes yet, one short line at the top of the Edit tab says "Try anything here: My room stays as it is." Everything can be edited:
  - **Move:** drag a selected piece of furniture across the floor (turning is paused while dragging), snapped to 5 cm, kept inside the room.
  - **The Selected card** gets: **Turn left** / **Turn right** (90°), **Duplicate** (a copy with the label plus " (copy)", on the free spot nearest the original), **Remove**, a label field, a **type** list (the size stays), a **colour** (a colour picker, eight ready-made colours and **Default**, which removes `color`), number fields for width, depth, height and height above the floor and the position (x, z).
  - A **device**'s card has a label field, **Remove**, **Attached to** (light, plug, thermostat, fan, speaker and the sensors except contact: "Nothing, it stands on its own" or any piece of furniture; blinds: any window; lock: any door; contact: any door or window), and for a device placed by `at` the position and height fields. A light's card (both modes) also has **Custom…**, a colour picker next to Warm, Neutral and Cool.
  - **Doors and windows** can be selected (click one in 3D, or in the Room tab's list) and edited: wall (a list of the room's walls in words), position along the wall, width, for windows the sill height and the window's height, for doors the height and the hinge side (not shown, left, right), and **Remove** (its devices go too). The card in My room describes it: kind, wall, width, height, its devices.
  - **The room** (Edit tab, "Room" section): width and length (a room with an `outline` says "Not a rectangle: ask Claude to change its shape." instead), ceiling height, floor colour and wall colour (picker, ready-made colours, Default). When the room gets smaller, furniture, doors, windows and devices that would end up outside are moved in, in the same step.
  - **Undo** / **Redo** (Edit tab and the 3D view's toolbar; Cmd/Ctrl+Z, Shift+Cmd/Ctrl+Z or Ctrl+Y): every step the person takes (an edit, a drag, an add, Reset playground) can be undone, up to 100 steps, until the page closes.
  - **Keys** (Playground, not while typing): arrow keys move the selected furniture 5 cm (with Shift 1 cm), R / Shift+R turn it right / left, Delete or Backspace removes it (or the selected device or opening), Cmd/Ctrl+D duplicates it.
  - **Add** (panel): a list of furniture types, device kinds, and door and window, and an **Add** button. A new door (0.9 × 2.05 m) or window (1.2 m wide, 0.9–2.2 m high) goes in the middle of the largest free stretch of wall, preferring the main walls; it is disabled when no wall has room. New furniture gets its default size (§3) and stands on the free spot nearest the room's middle (floor-area grid, not overlapping anything on the floor; the middle if there's none), facing south. A new device is attached to the selected object when one is selected and the kind fits (light → a lamp or ceiling light, plug → anything, thermostat → a radiator, fan → a fan, speaker → a speaker; otherwise at the object's place), blinds to the first window without blinds, a lock or contact sensor to the first door without one; otherwise it stands in the room's middle at its default height. **Furniture that is a device brings its device** (the same list as Devices from the furniture, §4: lamps and ceiling lights → light, TV and monitor → plug, radiator → thermostat, fan, speaker, plant → plant sensor): adding one adds its device attached to it (label as the object's), **Duplicate** copies the devices attached to the original onto the copy (a device named like the original takes the copy's name), and changing the **type** adds the device for the new type and removes devices that no longer fit (a light, thermostat, fan, speaker or plant sensor whose object stops being that kind of thing; plugs stay). All of this is one undo step and goes into Copy changes like any edit. Kinds that need a window or door are disabled when there is none left. New things get unique ids and the type or kind in words as label, and are selected.
  - **Changes** (panel, Playground only): every change between My room and the Playground (§4 rules, state never counts), one line each ("Added: Sofa", "Changed: Desk (moved, turned)", "Removed: Box"), each with a checkbox (unticked at first) and a click on the name selecting it. Buttons:
    - **Copy changes** (disabled with no changes) copies a text for Claude: a first line "Here are changes from my twin's Playground.", one line listing the ticked ones under "Please put these into my room:" (or "Nothing ticked: keep them in the Playground for now."), the others under "Keep these in the Playground:", then the edits block of §4 `edits` between `<twinspace-edits>` and `</twinspace-edits>` (the person's own edits, and `keep` = the ticked change ids). Afterwards: "Copied. Paste it into your chat with Claude." If the clipboard isn't allowed, the text is shown selected in a box to copy by hand.
    - **Reset playground** (asks in the page first: "Undo your Playground changes in this browser? Changes Claude made stay.") clears the browser edits.
  - **The person's edits** are saved in the browser (`twinspace:<scene name>:playground-edits`) as the `edits` list of §4 and replayed on the Playground each time the twin opens. Edits that no longer change anything (Claude has put them in) are removed; a `set` for an id that no longer exists (and isn't `added`) is dropped, and the panel says "N of your edits were for things that are no longer in the Playground, so they were dropped." Without browser storage, edits last until the page closes.

**Toolbar on the 3D view** (top right of the 3D view, small buttons with an icon and a word): **Undo** and **Redo** (Playground only), **Measure**, **Picture**, **Full screen** (only where the browser allows it) and **Help** (§7 Help and tour).
- **Measure** (a toggle, `aria-pressed`): click two points on anything in the room (floor, wall, furniture) and a line with the distance between them appears, in the chosen units; a third click starts a new measurement. A line at the bottom of the view says "Click two points to measure. Press Escape to stop." While measuring, clicking doesn't select and dragging turns the room as usual. Escape or the button again stops; the line goes when measuring stops or the view is rebuilt.
- **Picture**: saves the 3D view as it is now as a PNG ("<room name> twin.png"). A card shows the picture with a **Download** link and "Or right-click the picture (on a phone: press and hold) to save it.", because some places don't allow downloads. Labels and symbols drawn over the view are not in the picture.
- **Full screen**: the whole twin fills the screen; again (or Escape) leaves.

**Help and tour**
- **Tour:** the first time a twin opens in a browser, a short tour starts after the 3D view is ready: each step dims the page except the thing it explains, with a card beside it ("2 of 7", **Back**, **Next**, **Skip tour**; Escape ends it, and the arrow keys move between steps while the card has focus). **The twin keeps working during the tour:** the dimming doesn't catch clicks, so the person can try what a step explains (turn the room, tap a symbol, switch tabs, open the Playground), and the spotlight and card follow when things move. Trying is never needed: Next always works. When they do try the step's thing, the card shows "✓ Nice, that's it."  Steps: the 3D view (turn, zoom, click furniture); a device symbol (tap to use; skipped without devices); the view buttons (3D, From above, Inside, Sizes, Evening); the tabs; the Playground switch; the toolbar (Measure, Picture, Help) and the Settings gear; and a last card: "Want a change in your real twin? Tell Claude in plain words, like 'the bed is against the other wall'." Finishing or skipping marks it done for every twin in this browser (`twinspace:tour-done`). It never starts on its own in a headless browser (`twin.py look`, the tests); `twin.html#tour` starts it any time.
- **Help** (toolbar, or the `?` key): a card with **Take the tour**, how to use the twin in six short lines, the keyboard shortcuts (Escape; in the Playground: arrows, Shift+arrows, R, Shift+R, Delete, Cmd/Ctrl+D, Cmd/Ctrl+Z, Shift+Cmd/Ctrl+Z) and "To change your real twin, tell Claude in plain words." Escape or **Close** closes it.

**Settings** (the gear at the right end of the top bar, `aria-expanded`, opens a small card under it; Escape, the gear again or a click outside closes it; remembered in the browser for every twin, key `twinspace:settings`, wrapped in try/catch):
- **Units:** metres (default), centimetres, or feet and inches. Every length the twin shows follows: panels, wall sizes, gaps, the ceiling height, measurements and the edit fields (metres, centimetres, or inches). Areas are m², or square feet with feet and inches.
- **Theme:** Automatic (the computer's setting, default), Light, Dark (sets `data-theme` on `<html>`).
- **Show in 3D:** device symbols (on), wall labels (on), furniture names (off: each object's label floats above it), soft shadows (on; turning them off helps on slow computers).
- **Reset settings** puts them all back.

**A calm panel** (rules for everything in the panels): the short version first, details when asked.
- Explanations that only help the first time (how to tap a symbol, how to drag, that devices are pretend) live in the tour and Help, not in the panel.
- **Folding sections** (`<details>` with a `<summary>`): "How sure is this?", Activity, the Edit tab's "Room size and colours", and the Selected card's **Size** and **Position** in the Playground. Closed at first; whether each is open is remembered in the browser (`twinspace:open-sections`, wrapped in try/catch).
- The **Selected** card shows only while something is selected: a header with the name, the type and the size on one line and a × that clears the selection.
- **Device rows** are one line (icon, name, state, switch). A row's extras (its slider, a light's colours, the last hour's chart, where it is) show only when it is open: clicking its name opens it (and selects the device), tapping its symbol in 3D opens it; one row is open at a time.
- Room tab: the room in two short lines, one list for furniture and doors/windows with a filter (**All · Furniture · Doors & windows**) and the search.
- **Word budget:** on the sample room, before anything is opened, the Room tab shows at most 90 words, the Devices tab 80 and the Edit tab (Playground, nothing selected) 40 (a list's hidden choices don't count). Before this rule they had 128, 110 and 61. The viewer smoke test checks it.

**Panels** (right side; below the 3D view on narrow screens). At the top, a row of **tabs** (`role="tablist"`, arrow keys move between them, it stays in view while the panel scrolls): **Room**, **Devices** (only when the scene has devices) and **Edit** (only in the Playground; switching to My room while it's open goes back to Room). Under the tabs, always visible, the **Selected** card; then the open tab:
- **Room** tab: the room, "The Playground has N changes…", one list of furniture, doors and windows (filter All · Furniture · Doors & windows, and a search box that filters by name or type), and "How sure is this?" (folded).
- **Devices** tab: the Devices panel and Activity.
- **Edit** tab (Playground only): the Playground's tools (§7 My room and Playground). The tab's name shows the number of Playground changes ("Edit · 3"). Switching to the Playground opens this tab.

- Room: name, `width × length m, ceiling h m` (a room with an `outline` says "4.0 × 5.0 m at its widest, not a rectangle"), a badge `measured`/`estimated`, the floor area and how much of it is free ("Floor 15.1 m², about 8.4 m² free", see **Floor area** below), number of objects and doors/windows, and either "Made from N photos by <model>" or "Sample room, written by hand".
- Selected: click an object (in 3D or in the list) → highlight it and show label, type, size, position in words that name the wall plainly ("1.20 m from the west wall (left of the window), 0.80 m from the window wall"), and which way it faces ("faces the door wall").
- Objects: the list, clickable.
- "How sure is this?": the `confidence.notes`.

---

## §8 `AGENTS.md`

For other coding agents (Codex, Cursor, Gemini CLI, …) that read `AGENTS.md` instead of skills: a short file that says what TwinSpace is, that the agent needs to be able to look at image files (otherwise tell the person to switch to a model that can), and "to make a twin, read `.claude/skills/build-twin/SKILL.md` and follow it step by step".

---

## §9 Tests

`tests/test_twin.py`, `unittest`, standard library only, run with `python3 -m unittest`. They never need photos from a real person; they create tiny images when needed (on macOS with `sips`, skipped elsewhere).

At least:
- the sample scene passes `check` with no warnings and its values don't change;
- each cleaning rule in §4 (outline: kept, bounding box set, straightened, dropped for each reason, rectangle outline removed; openings on outline walls by number and by name; sticks-out warning; wall-gap warning against a step wall; facing-the-wall warning; reach warning (furniture across the room, door blocked, chairs ignored); resting warning (floats, sinks, nothing under it, wall-mounted things ignored); unknown type, clamping into the room, rot snapping and footprint swap, size limits after rotation, unique ids, bad openings, swapped `from`/`to`, window depth, door hinge, door swing warning, overlapping openings, ceiling light, colours, overlap warning, wall-gap warning, empty scene error);
- `check` doesn't rewrite a scene that is already clean (file unchanged), and writes the §4 format when it does;
- an invalid space name (`../x`, `My Room`) → exit 1, nothing written;
- `bundle` writes a `twin.html` that contains the scene, no `__TWIN_SCENE__` marker, no `</` inside the scene, and a scene containing `</script>` and `<!--` still round-trips; the viewer's own empty-template check survives bundling;
- `new` creates `photos/`, `plan/` and `scan/` and doesn't overwrite existing notes;
- `prepare`: no photos → exit 1; more than 20 → exit 1; on macOS a rotated test photo comes out upright and at most 1568 px; a plan image goes to `work/plan/` at most 2576 px; a plan PDF is listed, not copied; more than 5 plan files → exit 1; plan files don't count towards the 20;
- `bundle` sets the `<title>` from the scene name, HTML-escaped.
- `bundle` puts the library in the file: one inline module per vendor file, no `import`/`export` left, no `__TWIN_LIBRARY__` left, no `</script` inside; a damaged vendor file → exit 1. `look` with no browser → exit 1 with the plain message, nothing written.
- `floorplan` writes valid SVG (parses as XML) with one rectangle per object (except ceiling lights), escapes labels, works for an outline room, and exits 1 on a broken scene; one device marker per device and a Devices list, none without devices.
- devices: every rule in §4 (`devices` not a list; unknown kind; sensor without or with unknown `measures`; more than 50; ids made unique; missing labels; unknown `object`/`opening` removed; blinds on a door dropped; a lock on a window or without a door dropped; fan and lock defaults; contact without an opening dropped; `at` defaulted and moved inside; `at` removed when attached; states clamped, wrong types defaulted, missing filled, unknown keys dropped); a scene without devices is written without the key; the sample's devices are clean.
- scale warning (door too wide, bed too long; none for a measured room); reach warning (furniture across the room, door blocked, chairs ignored, no doors → none); floor area and free area (rug and wall shelf leave the floor free, L-shaped area).

- devices from furniture: a scene without `devices` gets one per lamp, ceiling light, TV, monitor, radiator, fan, speaker and plant (a soil sensor), with the object's id and label; `"devices": []` stays empty; the new types' default sizes.
- `scan`: synthetic scans (floor, walls, ceiling, a bed, a wardrobe; slightly noisy) turned 0°, 20° and 37° measure within 4 cm, with the ceiling; Z up; no ceiling (a wardrobe top isn't taken for one); 1:10 scale warns "may not be in metres"; thinning a file that lists points in a pattern still measures right; too few points, no scan and other formats → exit 1 with the plain message; `prepare` includes the scan, warns but succeeds with an unreadable one, and says nothing without one; `top.png` is a PNG at about 1 px per cm.
- Playground: `playground` makes a copy and `--reset` replaces it; `changes` finds added, removed and changed objects, devices, openings and the room, names what changed, and ignores device state; `accept` copies one change, brings along a new object for an accepted device, removes devices with their furniture, rejects unknown ids without writing, and `all` makes the two equal; `edits` applies set/remove, adds `added` items, skips stale ones, accepts `keep`, and fails plainly without a block; `bundle` puts the Playground (or `null`) into `twin.html`; `check` cleans `playground.json` and prefixes its warnings.

**Viewer smoke test** (optional, `tests/test_viewer.py`): skipped unless `TWIN_VIEWER_TESTS=1` is set and Google Chrome is installed (slow, about 30 s; no internet needed). It also runs `look` on the sample and checks the three pictures exist and aren't blank. It bundles about ten unusual rooms (the sample, every type, no openings, only openings, 1 × 1 m, 40 × 50 m, 200 objects, an L-shape, a U-shape with a niche, labels full of `</script>`, overlapping door and window, every kind of device), opens each in headless Chrome, presses every button, selects every object, presses every device switch, slider, routine, colour, badge and the automation switch, toggles Evening and Reset devices, checks that device changes are announced, and fails on any JavaScript error, if the 3D view never finishes loading, or if the room panel's floor area differs from `twin.py`'s. It also opens the sample with `#plan` and checks that From above is on, checks every tab and the furniture search, taps symbols (switching, the Devices tab opening on the highlighted row, no switching for thermostats and sensors, the bar on a narrow screen), adds and duplicates device furniture and changes types (devices follow), plant sensors (drying, notice, Watered, routine, yellow leaves), customises the Playground (colours, type, duplicate, room size and wall colour, a new window, door width and hinge, undo/redo, keys, copy → `edits`), Settings (cm and ft-in everywhere, theme, show toggles, shadows, Reset), Measure and Picture, and the tour (`#tour`: every step on screen, Back, remembered, `?` for Help, clicking through the dimming works, "✓ Nice" after trying; never starting by itself headless). Each page gets a fresh browser profile, so saved settings can't leak between pages. Run it after viewer changes: `TWIN_VIEWER_TESTS=1 python3 -m unittest tests.test_viewer`.

---

## §10 Models

The skill works with any model that can look at images. Phase 5 tests the same photos with several models and records the results in `docs/model-tests.md`: room size error against real measurements, objects found and missed, objects on the wrong wall, time taken. The README recommends models only from those results.
