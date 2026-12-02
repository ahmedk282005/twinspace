#!/usr/bin/env python3
"""TwinSpace tool: from photos to a 3D twin (SPEC §4).

Run from the repo root:  python3 tools/twin.py <command> <name>

  new <name>      make a space folder for a room
  prepare <name>  make upright, smaller copies of the photos for Claude to look at
  check <name>    clean and check scene.json
  bundle <name>   check, then write twin.html (the 3D view)

Python 3.9+ standard library only. No network.
"""

import html
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPACES = ROOT / "spaces"
TEMPLATE = ROOT / "viewer" / "template.html"

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
SCENE_TAG_RE = re.compile(
    r'(<script id="twin-scene" type="application/json">)\s*__TWIN_SCENE__\s*(</script>)'
)
TITLE_RE = re.compile(r"(<title>)__TWIN_TITLE__(</title>)")

PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
PLAN_EXT = PHOTO_EXT | {".pdf"}
MAX_PHOTOS = 20
MAX_PLAN_FILES = 5
PHOTO_MAX_PX = 1568
PLAN_MAX_PX = 2576

NOTES_TEMPLATE = """\
# Notes for Claude. Lines starting with # are ignored.
# One real measurement makes every size in your twin more accurate. Examples:
# The room is 3.6 m wide and 4.2 m long.
# My desk is 1.4 m long.
# The ceiling is about 2.5 m high.
"""

WALLS = ("north", "south", "west", "east")

# Default sizes [w, d, h] in metres (SPEC §3).
TYPES = {
    "bed": [1.0, 2.05, 0.5], "sofa": [2.0, 0.9, 0.85], "armchair": [0.8, 0.8, 0.85],
    "chair": [0.5, 0.5, 0.9], "desk": [1.4, 0.7, 0.75], "table": [1.4, 0.8, 0.75],
    "coffee-table": [1.0, 0.55, 0.42], "wardrobe": [1.2, 0.6, 2.0], "shelf": [0.8, 0.3, 1.9],
    "cabinet": [0.8, 0.45, 0.9], "nightstand": [0.45, 0.4, 0.5], "fitness": [0.8, 1.0, 2.0],
    "tv": [1.2, 0.1, 0.7], "monitor": [0.6, 0.2, 0.45], "floor-lamp": [0.35, 0.35, 1.6],
    "ceiling-light": [0.4, 0.4, 0.08], "radiator": [1.2, 0.1, 0.6], "plant": [0.4, 0.4, 1.0],
    "rug": [1.6, 1.0, 0.01], "box": [0.5, 0.4, 0.4], "appliance": [0.6, 0.6, 0.85],
    "sink": [0.6, 0.45, 0.85], "kitchen-counter": [1.8, 0.6, 0.9], "other": [0.5, 0.5, 0.5],
}
NOT_IN_OVERLAP = {"rug", "chair", "ceiling-light"}


class Fail(Exception):
    """A problem to report to the person in plain words (exit code 1)."""


def say(line=""):
    print(line)


def rel(path):
    """A path as the person (and Claude) should see it: relative to the repo root."""
    try:
        return str(Path(path).relative_to(ROOT))
    except ValueError:
        return str(path)


def space_dir(name):
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise Fail(
            f'"{name}" can\'t be used as a space name. Use 1 to 40 lowercase letters, '
            "digits and hyphens, starting with a letter or digit, for example my-room."
        )
    return SPACES / name


# ---------------------------------------------------------------------------
# new
# ---------------------------------------------------------------------------

def cmd_new(name):
    space = space_dir(name)
    if space.exists():
        say(f"The space '{name}' already exists, nothing was changed: {rel(space)}")
        say(f"Photos folder: {space / 'photos'}")
        return 0
    (space / "photos").mkdir(parents=True)
    (space / "plan").mkdir()
    (space / "notes.txt").write_text(NOTES_TEMPLATE, encoding="utf-8")
    say(f"Created the space '{name}'.")
    say(f"Photos folder: {space / 'photos'}")
    say(f"Floor plan folder (optional): {space / 'plan'}")
    say(f"Next: put the photos in, then run: python3 tools/twin.py prepare {name}")
    return 0


# ---------------------------------------------------------------------------
# prepare
# ---------------------------------------------------------------------------

def have_sips():
    return sys.platform == "darwin" and shutil.which("sips") is not None


def list_files(folder, extensions):
    if not folder.is_dir():
        return []
    files = [p for p in folder.iterdir()
             if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in extensions]
    return sorted(files, key=lambda p: (p.name.lower(), p.name))


def jpeg_orientation(data):
    """Find the EXIF orientation in JPEG bytes. Returns (value, byte offset of the value) or (1, None)."""
    if data[:2] != b"\xff\xd8":
        return 1, None
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            return 1, None
        marker = data[i + 1]
        if marker in (0xD9, 0xDA):  # end of image / start of image data: no more metadata
            return 1, None
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        seg_len = struct.unpack(">H", data[i + 2:i + 4])[0]
        seg = i + 4
        if marker == 0xE1 and data[seg:seg + 6] == b"Exif\x00\x00":
            tiff = seg + 6
            order = data[tiff:tiff + 2]
            if order not in (b"II", b"MM"):
                return 1, None
            e = "<" if order == b"II" else ">"
            try:
                ifd = tiff + struct.unpack(e + "I", data[tiff + 4:tiff + 8])[0]
                count = struct.unpack(e + "H", data[ifd:ifd + 2])[0]
                for k in range(count):
                    entry = ifd + 2 + 12 * k
                    tag, typ = struct.unpack(e + "HH", data[entry:entry + 4])
                    if tag == 0x0112 and typ == 3:
                        value = struct.unpack(e + "H", data[entry + 8:entry + 10])[0]
                        return value, (entry + 8, e)
            except struct.error:
                return 1, None
            return 1, None
        i = seg + seg_len - 2
    return 1, None


# EXIF orientation → sips steps that make the pixels upright.
ORIENT_FIX = {
    2: [["-f", "horizontal"]], 3: [["-r", "180"]], 4: [["-f", "vertical"]],
    5: [["-r", "90"], ["-f", "horizontal"]], 6: [["-r", "90"]],
    7: [["-r", "270"], ["-f", "horizontal"]], 8: [["-r", "270"]],
}


def sips(*args):
    result = subprocess.run(["sips", *map(str, args)], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "sips failed")
    return result.stdout


def pixel_size(path):
    out = sips("-g", "pixelWidth", "-g", "pixelHeight", path)
    w = re.search(r"pixelWidth:\s*(\d+)", out)
    h = re.search(r"pixelHeight:\s*(\d+)", out)
    if not (w and h):
        raise RuntimeError("couldn't read the image size")
    return int(w.group(1)), int(h.group(1))


def make_upright_jpeg(src, dst, max_px):
    """Convert any photo to an upright JPEG no larger than max_px on its long side (macOS sips)."""
    w, h = pixel_size(src)
    args = ["-s", "format", "jpeg", "-s", "formatOptions", "85"]
    if max(w, h) > max_px:
        args += ["-Z", max_px]
    sips(*args, src, "--out", dst)
    orientation, where = jpeg_orientation(dst.read_bytes())
    if orientation in ORIENT_FIX:
        for step in ORIENT_FIX[orientation]:
            sips(*step, dst)
        data = bytearray(dst.read_bytes())
        _, where = jpeg_orientation(bytes(data))
        if where:  # the pixels are upright now; say so in the file too
            offset, e = where
            data[offset:offset + 2] = struct.pack(e + "H", 1)
            dst.write_bytes(bytes(data))


def clear_folder(folder):
    if folder.is_dir():
        for p in folder.iterdir():
            if p.is_file():
                p.unlink()


def prepare_images(files, out_dir, max_px, use_sips, problems):
    """Make copies of images in out_dir. Returns the list of prepared paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    done, used = [], set()
    for src in files:
        is_heic = src.suffix.lower() in (".heic", ".heif")
        if use_sips:
            ext = ".jpg"
        elif is_heic:
            problems.append(f"{src.name}: please export this photo as JPG (HEIC can't be read here)")
            continue
        else:
            ext = src.suffix.lower()
        stem, n = src.stem, 2
        while (stem + ext).lower() in used:
            stem, n = f"{src.stem}-{n}", n + 1
        used.add((stem + ext).lower())
        dst = out_dir / (stem + ext)
        try:
            if use_sips:
                make_upright_jpeg(src, dst, max_px)
            else:
                shutil.copyfile(src, dst)
        except (RuntimeError, OSError) as e:
            problems.append(f"{src.name}: couldn't be read ({e})")
            if dst.exists():
                dst.unlink()
            continue
        done.append(dst)
    return done


def cmd_prepare(name):
    space = space_dir(name)
    photos_dir = space / "photos"
    photos = list_files(photos_dir, PHOTO_EXT)
    if not photos:
        raise Fail(f"No photos in {photos_dir}. Put 4 to 12 photos of the room there first.")
    if len(photos) > MAX_PHOTOS:
        raise Fail(f"There are {len(photos)} photos in {photos_dir}. Please keep the "
                   f"{MAX_PHOTOS} clearest ones and move the others out of the folder.")
    plan_files = list_files(space / "plan", PLAN_EXT)
    if len(plan_files) > MAX_PLAN_FILES:
        raise Fail(f"There are {len(plan_files)} files in {space / 'plan'}. Please keep at most "
                   f"{MAX_PLAN_FILES} (the plan of this room is enough).")

    use_sips = have_sips()
    work = space / "work"
    clear_folder(work)
    clear_folder(work / "plan")
    problems = []
    done = prepare_images(photos, work, PHOTO_MAX_PX, use_sips, problems)
    plan_images = [p for p in plan_files if p.suffix.lower() != ".pdf"]
    plan_pdfs = [p for p in plan_files if p.suffix.lower() == ".pdf"]
    plan_done = prepare_images(plan_images, work / "plan", PLAN_MAX_PX, use_sips, problems) if plan_images else []

    for p in problems:
        say(f"warning: {p}")
    if not done:
        raise Fail("None of the photos could be used. Please add them as JPG files.")
    say(f"Prepared {len(done)} photo{'s' if len(done) != 1 else ''} for Claude to look at:")
    for p in done:
        say(rel(p))
    if plan_done or plan_pdfs:
        say("Floor plan:")
        for p in plan_done + plan_pdfs:
            say(rel(p))
    if not use_sips:
        say("note: photos were copied as they are (no resizing or turning upright on this computer).")
    return 0


# ---------------------------------------------------------------------------
# check
# ---------------------------------------------------------------------------

def isnum(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def r3(v):
    return round(v, 3)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def fmt(v):
    return f"{v:g}"


def is_color(v):
    return isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v) is not None


def slug(text):
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:40].strip("-")


def unique(base, used):
    candidate, n = base, 2
    while candidate in used:
        candidate, n = f"{base}-{n}", n + 1
    used.add(candidate)
    return candidate


def footprint(obj):
    w, d, _ = obj["size"]
    return (d, w) if obj["rot"] in (90, 270) else (w, d)


def clean_room(raw, warn):
    room = raw if isinstance(raw, dict) else {}
    if not isinstance(raw, dict):
        warn("the room size is missing, using 4 × 5 m with a 2.6 m ceiling")
    out = {}
    for key, lo, hi, default, words in (("width", 1, 50, 4, "width"), ("length", 1, 50, 5, "length"),
                                        ("height", 2, 8, 2.6, "ceiling height")):
        v = room.get(key)
        if not isnum(v):
            if isinstance(raw, dict):
                warn(f"room {words} is missing, using {fmt(default)} m")
            out[key] = default
            continue
        c = r3(clamp(v, lo, hi))
        if c != v:
            warn(f"room {words} {fmt(v)} m is outside {fmt(lo)}–{fmt(hi)} m, changed to {fmt(c)} m")
        out[key] = c
    floor = room.get("floor")
    if is_color(floor):
        out["floor"] = floor.lower()
    elif floor is not None:
        warn(f"floor colour {floor!r} isn't #rrggbb, left out")
    return out


def clean_openings(raw, room, warn):
    H = room["height"]
    items = raw if isinstance(raw, list) else []
    out, used, counters = [], set(), {"door": 0, "window": 0}
    for i, o in enumerate(items):
        if not isinstance(o, dict):
            warn(f"door/window #{i + 1} isn't an object, left out")
            continue
        who = o.get("id") or f"door/window #{i + 1}"
        wall = o.get("wall")
        if wall not in WALLS:
            warn(f'"{who}": wall {wall!r} isn\'t north, south, west or east, left out')
            continue
        kind = o.get("kind")
        if kind not in ("door", "window"):
            warn(f'"{who}": kind {kind!r} isn\'t door or window, treated as a window')
            kind = "window"
        a, b = o.get("from"), o.get("to")
        if not (isnum(a) and isnum(b)):
            warn(f'"{who}": position along the wall (from/to) is missing, left out')
            continue
        if a > b:
            warn(f'"{who}": from and to were the wrong way round, swapped')
            a, b = b, a
        length = room["width"] if wall in ("north", "south") else room["length"]
        na = r3(clamp(a, 0, length - 0.3))
        nb = r3(clamp(b, na + 0.3, length))
        if abs(na - a) > 0.005 or abs(nb - b) > 0.005:
            warn(f'"{who}": moved to fit the {wall} wall ({fmt(na)}–{fmt(nb)} m)')
        if kind == "door":
            bottom = 0
            if isnum(o.get("bottom")) and abs(o["bottom"]) > 0.005:
                warn(f'"{who}": a door starts at the floor, bottom set to 0')
            top = o.get("top") if isnum(o.get("top")) else 2.05
        else:
            bottom = o.get("bottom") if isnum(o.get("bottom")) else 0.9
            nbot = r3(clamp(bottom, 0, H - 0.35))
            if abs(nbot - bottom) > 0.005:
                warn(f'"{who}": window bottom changed to {fmt(nbot)} m')
            bottom = nbot
            top = o.get("top") if isnum(o.get("top")) else 2.2
        ntop = r3(clamp(top, bottom + 0.3, H - 0.05))
        if abs(ntop - top) > 0.005:
            warn(f'"{who}": top changed to {fmt(ntop)} m to fit under the ceiling')
        counters[kind] += 1
        oid = slug(o.get("id") or "")
        if not oid:
            n = counters[kind]
            while f"{kind}-{n}" in used:
                n += 1
            oid = f"{kind}-{n}"
        oid = unique(oid, used)
        out.append({"id": oid, "kind": kind, "wall": wall, "from": na, "to": nb,
                    "bottom": bottom, "top": ntop})
    # Overlapping openings on the same wall: warn only.
    for i, p in enumerate(out):
        for q in out[i + 1:]:
            if p["wall"] == q["wall"] and p["from"] < q["to"] - 0.001 and q["from"] < p["to"] - 0.001:
                warn(f'"{p["id"]}" and "{q["id"]}" overlap on the {p["wall"]} wall')
    return out


def clean_objects(raw, room, warn):
    W, L, H = room["width"], room["length"], room["height"]
    items = raw if isinstance(raw, list) else []
    out, used = [], set()
    for i, o in enumerate(items):
        if not isinstance(o, dict):
            warn(f"object #{i + 1} isn't an object, left out")
            continue
        raw_type = o.get("type")
        label = o.get("label") if isinstance(o.get("label"), str) and o.get("label").strip() else None
        typ = raw_type.strip().lower() if isinstance(raw_type, str) else ""
        who = label or typ or f"object #{i + 1}"
        if typ not in TYPES:
            warn(f'"{who}": unknown type {raw_type!r}, drawn as a box')
            if label is None and typ:
                label = raw_type.strip()
            typ = "other"
        label = (label or typ).strip()[:60]
        who = label

        size = o.get("size")
        if isinstance(size, list) and len(size) == 3 and all(isnum(v) and v > 0 for v in size):
            size = list(size)
        else:
            if size is None:
                warn(f'"{who}": no size given, using a typical {typ} size')
            else:
                warn(f'"{who}": size {size!r} isn\'t [width, depth, height], using a typical {typ} size')
            size = list(TYPES[typ])

        rot = o.get("rot", 0)
        if not isnum(rot):
            warn(f'"{who}": rot {rot!r} isn\'t a number, set to 0')
            rot = 0
        nrot = int(round(rot / 90.0)) * 90 % 360
        diff = (rot - nrot) % 360
        if min(diff, 360 - diff) > 0.5:
            warn(f'"{who}": rot {fmt(rot)} turned to {nrot}')
        rot = nrot

        # Size limits along the room axes the object actually covers.
        across, along = (L, W) if rot in (90, 270) else (W, L)
        new = [r3(clamp(size[0], 0.05, across)), r3(clamp(size[1], 0.01, along)), r3(clamp(size[2], 0.01, H))]
        if any(abs(n - s) > 0.0005 for n, s in zip(new, size)):
            warn(f'"{who}": size made to fit the room ({fmt(new[0])} × {fmt(new[1])} × {fmt(new[2])} m)')
        size = new

        at = o.get("at")
        if isinstance(at, list) and len(at) == 2 and all(isnum(v) for v in at):
            at = list(at)
        else:
            warn(f'"{who}": position missing, put in the middle of the room')
            at = [r3(W / 2), r3(L / 2)]

        elev = o.get("elevation", 0)
        if not isnum(elev):
            elev = 0
        nelev = r3(clamp(elev, 0, H))
        if typ == "ceiling-light":
            nelev = r3(H - size[2])
            if abs(nelev - elev) > 0.05:
                warn(f'"{who}": a ceiling light hangs from the ceiling, moved to {fmt(nelev)} m')
        elif abs(nelev - elev) > 0.005:
            warn(f'"{who}": height above the floor changed to {fmt(nelev)} m')
        elev = nelev

        obj = {"id": "", "type": typ, "label": label, "at": at, "size": size, "rot": rot, "elevation": elev}
        fw, fd = footprint(obj)
        nx = r3(clamp(at[0], fw / 2, W - fw / 2))
        nz = r3(clamp(at[1], fd / 2, L - fd / 2))
        moved = math.hypot(nx - at[0], nz - at[1])
        if moved > 0.05:
            warn(f'"{who}": was partly outside the room, moved {moved:.2f} m back in')
        if moved > 0.0005:
            obj["at"] = [nx, nz]

        base = slug(o.get("id") or "") or slug(label) or typ
        obj["id"] = unique(base, used)
        color = o.get("color")
        if is_color(color):
            obj["color"] = color.lower()
        elif color is not None:
            warn(f'"{who}": colour {color!r} isn\'t #rrggbb, left out')
        if isinstance(o.get("notes"), str) and o["notes"].strip():
            obj["notes"] = o["notes"].strip()[:200]
        out.append(obj)
    return out


def overlap_warnings(objects, warn):
    standing = [o for o in objects if o["elevation"] <= 0.001 and o["type"] not in NOT_IN_OVERLAP]
    for i, p in enumerate(standing):
        pw, pd = footprint(p)
        for q in standing[i + 1:]:
            qw, qd = footprint(q)
            dx = min(p["at"][0] + pw / 2, q["at"][0] + qw / 2) - max(p["at"][0] - pw / 2, q["at"][0] - qw / 2)
            dz = min(p["at"][1] + pd / 2, q["at"][1] + qd / 2) - max(p["at"][1] - pd / 2, q["at"][1] - qd / 2)
            if dx > 0 and dz > 0 and dx * dz > 0.05:
                warn(f'"{p["label"]}" and "{q["label"]}" overlap by {dx * dz:.2f} m²')


FREE_STANDING = {"rug", "chair", "ceiling-light", "plant", "floor-lamp", "table", "coffee-table", "armchair", "box"}
BACK_WALL = {0: "north", 90: "west", 180: "south", 270: "east"}


def wall_gap_warnings(objects, room, warn):
    """A standing object whose back is 2–15 cm from a wall almost always belongs against it."""
    for o in objects:
        if o["elevation"] > 0.001 or o["type"] in FREE_STANDING:
            continue
        fw, fd = footprint(o)
        x, z = o["at"]
        wall = BACK_WALL[o["rot"]]
        gap, at = {"west": (x - fw / 2, [fw / 2, z]), "east": (room["width"] - x - fw / 2, [room["width"] - fw / 2, z]),
                   "north": (z - fd / 2, [x, fd / 2]), "south": (room["length"] - z - fd / 2, [x, room["length"] - fd / 2])}[wall]
        if 0.02 <= gap + 1e-9 <= 0.15:
            warn(f'"{o["label"]}" has its back {round(gap * 100)} cm from the {wall} wall; '
                 f'if it stands against it, set "at" to [{fmt(r3(at[0]))}, {fmt(r3(at[1]))}]')


def clean_scene(scene):
    """Clean a scene as SPEC §4 says. Returns (cleaned scene, warnings). Raises Fail on errors."""
    if not isinstance(scene, dict):
        raise Fail("scene.json must contain one JSON object ({ … }).")
    if "version" in scene and scene["version"] != 1:
        raise Fail(f"This scene is version {scene['version']!r}; this TwinSpace understands version 1 only.")
    warnings = []
    warn = warnings.append
    room = clean_room(scene.get("room"), warn)
    openings = clean_openings(scene.get("openings"), room, warn)
    objects = clean_objects(scene.get("objects"), room, warn)
    if not objects and not openings:
        raise Fail("The scene has no furniture and no doors or windows, so there's nothing to show.")
    overlap_warnings(objects, warn)
    wall_gap_warnings(objects, room, warn)

    conf = scene.get("confidence") if isinstance(scene.get("confidence"), dict) else {}
    room_size = conf.get("room_size")
    if room_size not in ("measured", "estimated"):
        room_size = "estimated"
    notes = [n.strip()[:300] for n in conf.get("notes", []) if isinstance(n, str) and n.strip()] \
        if isinstance(conf.get("notes"), list) else []
    if len(notes) > 12:
        warn(f"there were {len(notes)} confidence notes, kept the first 12")
        notes = notes[:12]

    name = scene.get("name")
    name = name.strip()[:80] if isinstance(name, str) and name.strip() else "My space"
    out = {"version": 1, "name": name, "units": "m", "room": room, "openings": openings,
           "objects": objects, "confidence": {"room_size": room_size, "notes": notes}}
    if "source" in scene:
        out["source"] = scene["source"]
    return out, warnings


def scene_text(scene):
    return json.dumps(scene, indent=2, ensure_ascii=False) + "\n"


def read_scene(name):
    path = space_dir(name) / "scene.json"
    if not path.is_file():
        raise Fail(f"There is no scene yet: {rel(path)} doesn't exist.")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise Fail(f"{rel(path)} isn't valid JSON: {e.msg} (line {e.lineno}, column {e.colno}).")
    except UnicodeDecodeError:
        raise Fail(f"{rel(path)} isn't a UTF-8 text file.")


def run_check(name):
    """Clean scene.json, save it if it changed, print the report. Returns the cleaned scene."""
    path = space_dir(name) / "scene.json"
    original = read_scene(name)
    scene, warnings = clean_scene(original)
    if scene != original:
        path.write_text(scene_text(scene), encoding="utf-8")
    room = scene["room"]
    n, k = len(scene["objects"]), len(scene["openings"])
    say(f"OK  {scene['name']} · {fmt(room['width'])} × {fmt(room['length'])} m · "
        f"{n} object{'s' if n != 1 else ''} · {k} {'door/window' if k == 1 else 'doors/windows'} · "
        f"room size {scene['confidence']['room_size']}")
    for w in warnings:
        say(f"warning: {w}")
    if scene != original:
        say(f"{rel(path)} was tidied and saved.")
    return scene


def cmd_check(name):
    run_check(name)
    return 0


# ---------------------------------------------------------------------------
# bundle
# ---------------------------------------------------------------------------

def scene_for_html(scene):
    """The scene as JSON that can sit safely inside a <script> tag (SPEC §4 bundle)."""
    text = json.dumps(scene, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c")


def render(template, scene):
    """Insert the scene and the title into the viewer template."""
    if len(SCENE_TAG_RE.findall(template)) != 1 or len(TITLE_RE.findall(template)) != 1:
        raise Fail("The viewer template is damaged (viewer/template.html). Get a fresh copy of TwinSpace.")
    title = html.escape(f"{scene.get('name') or 'My space'} Twin")
    data = scene_for_html(scene)
    out = SCENE_TAG_RE.sub(lambda m: m.group(1) + data + m.group(2), template, count=1)
    return TITLE_RE.sub(lambda m: m.group(1) + title + m.group(2), out, count=1)


def cmd_bundle(name):
    scene = run_check(name)
    if not TEMPLATE.is_file():
        raise Fail(f"The viewer template is missing: {rel(TEMPLATE)}")
    out = render(TEMPLATE.read_text(encoding="utf-8"), scene)
    target = space_dir(name) / "twin.html"
    target.write_text(out, encoding="utf-8")
    say(f"Twin written: {target}")
    return 0


COMMANDS = {"new": cmd_new, "prepare": cmd_prepare, "check": cmd_check, "bundle": cmd_bundle}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or argv[0] not in COMMANDS:
        say("Usage: python3 tools/twin.py <command> <name>")
        say("Commands: new, prepare, check, bundle")
        return 1
    try:
        return COMMANDS[argv[0]](argv[1])
    except Fail as e:
        say(f"error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
