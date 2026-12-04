#!/usr/bin/env python3
"""TwinSpace tool: from photos to a 3D twin (SPEC §4).

Run from the repo root:  python3 tools/twin.py <command> <name>

  new <name>      make a space folder for a room
  prepare <name>  make upright, smaller copies of the photos for Claude to look at
  check <name>    clean and check scene.json
  bundle <name>   check, then write twin.html (the 3D view)
  scan <name>     measure a phone's 3D scan (scan/*.obj) and draw it from above

Python 3.9+ standard library only. No network.
"""

import filecmp
import html
import json
import math
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPACES = ROOT / "spaces"
TEMPLATE = ROOT / "viewer" / "template.html"
VENDOR = ROOT / "viewer" / "vendor"
# The library files, in load order, and where their exports go (SPEC §4 bundle).
LIBRARY = [("three.module.min.js", "three"), ("OrbitControls.js", "addons"),
           ("RoundedBoxGeometry.js", "addons"), ("CSS2DRenderer.js", "addons")]
LIBRARY_MARK = "<!-- __TWIN_LIBRARY__ -->"

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
SCENE_TAG_RE = re.compile(
    r'(<script id="twin-scene" type="application/json">)\s*__TWIN_SCENE__\s*(</script>)'
)
TITLE_RE = re.compile(r"(<title>)__TWIN_TITLE__(</title>)")
PLAY_TAG_RE = re.compile(
    r'(<script id="twin-playground" type="application/json">)\s*__TWIN_PLAYGROUND__\s*(</script>)'
)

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
    "sink": [0.6, 0.45, 0.85], "kitchen-counter": [1.8, 0.6, 0.9], "lamp": [0.3, 0.3, 0.5],
    "fan": [0.4, 0.35, 1.1], "speaker": [0.2, 0.2, 0.3], "other": [0.5, 0.5, 0.5],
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
    (space / "scan").mkdir()
    (space / "notes.txt").write_text(NOTES_TEMPLATE, encoding="utf-8")
    say(f"Created the space '{name}'.")
    say(f"Photos folder: {space / 'photos'}")
    say(f"Floor plan folder (optional): {space / 'plan'}")
    say(f"3D scan folder (optional, from a phone app): {space / 'scan'}")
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


# ---------------------------------------------------------------------------
# tidy: misplaced photos, plans and scans go to the right folder (SPEC §4 prepare, step 0)
# ---------------------------------------------------------------------------

VIDEO_EXT = {".mov", ".mp4", ".m4v"}
PLAN_WORDS = re.compile(r"plan|grundriss|floor|layout|blueprint", re.I)
TEXTURE_WORDS = re.compile(r"texture|material|atlas", re.I)
MADE_DIRS = {"work", "look"}
TIDY_WORDS = {"photos": ("photo", "photos"), "plan": ("floor plan file", "floor plan files"), "scan": ("scan file", "scan files")}


def scan_ext():
    return (OTHER_3D - {".zip"}) | {".obj", ".mtl"}


def zip_objs(path):
    """For a scanning app's zip: the .obj entries inside (largest first). None if it isn't a scan export."""
    try:
        with zipfile.ZipFile(path) as z:
            entries = [i for i in z.infolist() if not i.is_dir()]
    except (zipfile.BadZipFile, OSError):
        return None
    objs = sorted((i for i in entries if i.filename.lower().endswith(".obj")), key=lambda i: -i.file_size)
    if not objs and not any(i.filename.lower().endswith(".usdz") for i in entries):
        return None
    return objs


def texture_names(files):
    """Picture names that a scan's .mtl files point to (map_Kd and the like)."""
    names = set()
    for f in files:
        if f.suffix.lower() != ".mtl":
            continue
        try:
            for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
                parts = line.split()
                if parts and (parts[0].lower().startswith("map_") or parts[0].lower() in ("bump", "norm", "disp")):
                    names.add(parts[-1].replace("\\", "/").rsplit("/", 1)[-1].lower())
        except OSError:
            pass
    return names


def tidy_target(p, where, textures):
    """Which folder a file belongs in ('photos', 'plan', 'scan'), or None to leave it."""
    ext = p.suffix.lower()
    if ext == ".zip":
        return "scan" if zip_objs(p) is not None else None
    if ext in scan_ext():
        return "scan"
    if ext == ".pdf":
        return "plan"
    if ext not in PHOTO_EXT:
        return None
    if p.name.lower() in textures or TEXTURE_WORDS.search(p.stem):
        return "scan"
    if where in ("photos", "plan"):
        return where
    if where == "loose":
        return "plan" if PLAN_WORDS.search(p.stem) else "photos"
    return "photos"  # in scan/, but not a texture


def tidy_space(space):
    """Move misplaced files inside the room's folder. Returns lines to print."""
    found = []  # (file, where it is: 'loose', 'photos', 'plan' or 'scan', directly in that folder?)

    def walk(folder, where, top):
        for p in sorted(folder.iterdir()):
            if p.name.startswith(".") or p.is_symlink():
                continue
            if p.is_dir():
                walk(p, where, False)
            elif p.is_file():
                found.append((p, where, top))

    for p in sorted(space.iterdir()):
        if p.name.startswith(".") or p.is_symlink():
            continue
        if p.is_dir() and p.name in ("photos", "plan", "scan"):
            walk(p, p.name, True)
        elif p.is_dir() and p.name not in MADE_DIRS:
            walk(p, "loose", False)
        elif p.is_file():
            found.append((p, "loose", False))
    textures = texture_names([f for f, _, _ in found])
    moved, videos = {}, []
    for f, where, top in found:
        if f.suffix.lower() in VIDEO_EXT:
            videos.append(f.name)
            continue
        target = tidy_target(f, where, textures)
        if target is None or (target == where and top):
            continue
        folder = space / target
        folder.mkdir(exist_ok=True)
        dest = folder / f.name
        if dest.exists():
            try:
                if filecmp.cmp(f, dest, shallow=False):
                    continue  # the same file is already there
            except OSError:
                continue
            n = 2
            while dest.exists():
                dest = folder / f"{f.stem} ({n}){f.suffix}"
                n += 1
        shutil.move(str(f), str(dest))
        moved.setdefault(target, []).append(dest.name)
    lines = []
    for target in ("photos", "plan", "scan"):
        names = moved.get(target)
        if names:
            one, many = TIDY_WORDS[target]
            lines.append(f"Moved {len(names)} {one if len(names) == 1 else many} into {target}: {', '.join(names)}")
    # A scanning app's zip: unpack its largest .obj next to it.
    for z in sorted((space / "scan").glob("*")):
        if z.suffix.lower() != ".zip" or not z.is_file():
            continue
        objs = zip_objs(z)
        out = z.with_suffix(".obj")
        if not objs or out.exists() or objs[0].file_size > SCAN_MAX_BYTES:
            continue
        with zipfile.ZipFile(z) as zf, zf.open(objs[0]) as src, open(out, "wb") as dst:
            shutil.copyfileobj(src, dst)
        lines.append(f"Unpacked the 3D scan from {z.name}: {out.name}")
    if videos:
        lines.append(f"note: videos can't be used, only photos: {', '.join(videos)}")
    return lines


def cmd_prepare(name):
    space = space_dir(name)
    if space.is_dir():
        for line in tidy_space(space):
            say(line)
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
    if scan_files(space):
        say("3D scan:")
        try:
            scan_report(space)
        except Fail as e:
            say(f"warning: {e} The photos still work without it.")
    return 0


# ---------------------------------------------------------------------------
# scan: a phone's 3D scan, measured and drawn from above (SPEC §4 scan)
# ---------------------------------------------------------------------------

OTHER_3D = {".usdz", ".ply", ".glb", ".gltf", ".fbx", ".stl", ".dae", ".zip", ".e57", ".las", ".pts", ".xyz"}
SCAN_MAX_BYTES = 300 * 1024 * 1024
SCAN_MAX_POINTS = 400_000
DIGITS = {  # 3 x 5 pixel digits for the metre numbers
    "0": "111101101101111", "1": "010110010010111", "2": "111001111100111", "3": "111001111001111",
    "4": "101101111001001", "5": "111100111001111", "6": "111100111101111", "7": "111001001001001",
    "8": "111101111101111", "9": "111101111001111", "-": "000000111000000"}


def scan_files(space):
    folder = space / "scan"
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")
                  and p.suffix.lower() in OTHER_3D | {".obj"})


def read_obj_points(path):
    """The vertices of an OBJ file, as a flat list [x, y, z, x, y, z, ...] (a random part of them for big files)."""
    count = 0
    with open(path, "rb") as f:
        for line in f:
            if line.startswith(b"v "):
                count += 1
    # At random, not every n-th one: files often list points in a pattern (floor, ceiling, floor, ...).
    keep = min(1.0, SCAN_MAX_POINTS / max(count, 1))
    pick = random.Random(0).random
    pts = []
    with open(path, "rb") as f:
        for line in f:
            if not line.startswith(b"v ") or (keep < 1 and pick() >= keep):
                continue
            parts = line.split()
            try:
                x, y, z = float(parts[1]), float(parts[2]), float(parts[3])
            except (IndexError, ValueError):
                continue
            if math.isfinite(x) and math.isfinite(y) and math.isfinite(z):
                pts.extend((x, y, z))
    return pts


def _levels(values, size):
    """Histogram of values in bins of `size`: {bin index: count}."""
    h = {}
    for v in values:
        b = math.floor(v / size)
        h[b] = h.get(b, 0) + 1
    return h


def _best_turn(xs, zs, cell):
    """The turn (degrees, 0-90 in 0.5 steps) that lines the wall points up best on a grid of `cell`."""
    n = len(xs)
    step = max(1, n // 20000)
    xs, zs = xs[::step], zs[::step]
    best, best_score = 0.0, -1
    for k in range(181):
        a = math.radians(k * 0.5)
        c, s = math.cos(a), math.sin(a)
        hu, hv = {}, {}
        for x, z in zip(xs, zs):
            u = math.floor((x * c + z * s) / cell)
            v = math.floor((z * c - x * s) / cell)
            hu[u] = hu.get(u, 0) + 1
            hv[v] = hv.get(v, 0) + 1
        score = sum(q * q for q in hu.values()) + sum(q * q for q in hv.values())
        if score > best_score:
            best, best_score = k * 0.5, score
    return best


def _wall_at(values, lo, hi, cell, low_side):
    """The strongest line of points in the outer third on one side."""
    third = (hi - lo) / 3
    h = _levels([v for v in values if (v <= lo + third if low_side else v >= hi - third)], cell)
    if not h:
        return lo if low_side else hi
    b = max(h, key=lambda i: (h[i], -i if low_side else i))
    return (b + 0.5) * cell


def measure_scan(pts):
    """Measures a room from its points. Returns a dict with the turned points and the sizes found."""
    n = len(pts) // 3
    if n < 100:
        raise Fail("The scan has almost no points in it. Export it again as OBJ, with the whole room.")
    xs, ys, zs = pts[0::3], pts[1::3], pts[2::3]
    ext = lambda a: max(a) - min(a)
    # Up is Y (what scanning apps export) unless Z looks more like it: the floor is a big flat area at the lowest
    # level, so the lowest 5 cm along the up axis hold many points; along a turned room's side only a corner does.
    tol = 0.01 * max(ext(xs), ext(ys), ext(zs))  # about 5 cm in a room, whatever units the scan is in
    def low(a):
        m = min(a)
        return sum(1 for v in a if v - m <= tol)
    up_y = low(zs) <= 1.3 * low(ys)
    if up_y:
        hs, ax, az = ys, xs, zs        # Y up: from above, x to the right and z down the picture
    else:
        hs, ax, az = zs, xs, [-y for y in ys]  # Z up: y points up the picture
    # Sizes are measured in the scan's own units; the bins assume metres unless the scan is clearly not in metres.
    k = 1.0 if 1.5 <= ext(hs) <= 8 else ext(hs) / 2.6
    lv = _levels(hs, 0.05 * k)
    peak = max(lv.values())
    floor_bin = min(b for b, c in lv.items() if c >= 0.3 * peak)
    def level(b):  # the average height of the points within 4 cm of a bin's middle
        mid = (b + 0.5) * 0.05 * k
        near = [h for h in hs if abs(h - mid) <= 0.04 * k]
        return sum(near) / len(near)
    floor = level(floor_bin)
    tops = [b for b, c in lv.items() if c >= 0.25 * peak and (b + 0.5) * 0.05 * k - floor >= 1.8 * k]
    ceiling = level(max(tops)) - floor if tops else None
    band = [(x, z) for x, z, h in zip(ax, az, hs) if 1.2 * k <= h - floor <= 1.9 * k]
    if len(band) < 50:
        band = [(x, z) for x, z, h in zip(ax, az, hs) if h - floor > 0.3 * ext(hs)]
    turn = _best_turn([b[0] for b in band], [b[1] for b in band], 0.02 * k)
    a = math.radians(turn)
    c, s = math.cos(a), math.sin(a)
    us = [x * c + z * s for x, z in zip(ax, az)]
    vs = [z * c - x * s for x, z in zip(ax, az)]
    bu = [x * c + z * s for x, z in band]
    bv = [z * c - x * s for x, z in band]
    west, east = _wall_at(bu, min(bu), max(bu), 0.02 * k, True), _wall_at(bu, min(bu), max(bu), 0.02 * k, False)
    north, south = _wall_at(bv, min(bv), max(bv), 0.02 * k, True), _wall_at(bv, min(bv), max(bv), 0.02 * k, False)
    return {"us": us, "vs": vs, "hs": [h - floor for h in hs], "walls": (west, north, east, south), "ceiling": ceiling,
            "top": max(hs) - floor, "z_up": not up_y, "k": k}


def write_png(path, width, height, rows):
    """rows: a list of `height` bytearrays of width*3 RGB bytes."""
    raw = b"".join(b"\x00" + bytes(r) for r in rows)
    chunk = lambda tag, data: struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
    Path(path).write_bytes(png)


def draw_scan(m, path):
    """The room from above: points shaded by height, the measured walls in red, a 1 m grid from the top-left corner."""
    k = m["k"]
    west, north, east, south = m["walls"]
    lo_u, hi_u = min(min(m["us"]), west), max(max(m["us"]), east)
    lo_v, hi_v = min(min(m["vs"]), north), max(max(m["vs"]), south)
    margin = 0.4 * k
    lo_u, lo_v, hi_u, hi_v = lo_u - margin, lo_v - margin, hi_u + 0.15 * k, hi_v + 0.15 * k
    px = min(100 / k, 2000 / max(hi_u - lo_u, hi_v - lo_v))  # pixels per scan unit: 1 px per cm, at most 2000 px
    W, H = max(1, int((hi_u - lo_u) * px)), max(1, int((hi_v - lo_v) * px))
    top = {}
    # Only what's lower than 1.95 m: then a door is a gap in the wall line and a window a lighter part of it
    # (only the wall under the sill is left), and the ceiling doesn't cover everything.
    for u, v, h in zip(m["us"], m["vs"], m["hs"]):
        if h > 1.95 * k:
            continue
        key = (int((v - lo_v) * px), int((u - lo_u) * px))
        if h > top.get(key, -1e9):
            top[key] = h
    rows = [bytearray(b"\xff" * (W * 3)) for _ in range(H)]
    def dot(x, y, rgb):
        if 0 <= x < W and 0 <= y < H:
            rows[y][x * 3:x * 3 + 3] = bytes(rgb)
    # Points as 3 cm blocks, lowest first so the highest shows: floor light grey, then darker the higher they are.
    span, r = 2.2 * k, max(1, round(0.015 * k * px))
    for (y, x), h in sorted(top.items(), key=lambda e: e[1]):
        g = int(215 - 185 * clamp(h / span, 0, 1))
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                dot(x + dx, y + dy, (g, g, g))
    # Grid every metre, starting at the top-left inside corner, with the metres written along the top and left.
    for i in range(-1, int((hi_u - west) / k) + 2):
        x = int((west + i * k - lo_u) * px)
        for y in range(H):
            dot(x, y, (120, 160, 215))
    for j in range(-1, int((hi_v - north) / k) + 2):
        y = int((north + j * k - lo_v) * px)
        for x in range(W):
            dot(x, y, (120, 160, 215))
    def text(s, x0, y0, size=3):
        for n, ch in enumerate(s):
            bits = DIGITS.get(ch)
            if not bits:
                continue
            for r in range(5):
                for c in range(3):
                    if bits[r * 3 + c] == "1":
                        for dy in range(size):
                            for dx in range(size):
                                dot(x0 + n * 4 * size + c * size + dx, y0 + r * size + dy, (60, 90, 140))
    for i in range(0, int((hi_u - west) / k) + 1):
        text(str(i), int((west + i * k - lo_u) * px) + 4, 4)
    for j in range(1, int((hi_v - north) / k) + 1):
        text(str(j), 4, int((north + j * k - lo_v) * px) + 4)
    # The measured walls, as a thin red frame just outside them (so it doesn't cover doors and windows).
    gap = max(4, round(0.06 * k * px))
    x0, x1 = int((west - lo_u) * px) - gap, int((east - lo_u) * px) + gap
    y0, y1 = int((north - lo_v) * px) - gap, int((south - lo_v) * px) + gap
    for x in range(x0, x1 + 1):
        dot(x, y0, (210, 50, 40)); dot(x, y1, (210, 50, 40))
    for y in range(y0, y1 + 1):
        dot(x0, y, (210, 50, 40)); dot(x1, y, (210, 50, 40))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    write_png(path, W, H, rows)


def scan_report(space):
    """Measures the scan in space/scan, draws work/scan/top.png and prints what Claude needs. Raises Fail."""
    files = scan_files(space)
    objs = [p for p in files if p.suffix.lower() == ".obj"]
    if not objs:
        if files:
            raise Fail(f"{files[0].name} can't be read here. In the scanning app, export the scan as OBJ "
                       f"and put the .obj file in {space / 'scan'}.")
        raise Fail(f"No 3D scan in {space / 'scan'}. Export the scan from the phone app as OBJ and put it there.")
    obj = max(objs, key=lambda p: p.stat().st_size)
    if obj.stat().st_size > SCAN_MAX_BYTES:
        raise Fail(f"{obj.name} is too big: export a smaller scan, or only the room.")
    m = measure_scan(read_obj_points(obj))
    west, north, east, south = m["walls"]
    out = space / "work" / "scan" / "top.png"
    draw_scan(m, out)
    width, length = east - west, south - north
    say(f"Scan: {rel(obj)}")
    say(f"Picture from above: {rel(out)}")
    say(f"Measured: {width:.2f} × {length:.2f} m (top side × left side of the picture: the walls inside the red frame).")
    if m["ceiling"] is not None:
        say(f"Ceiling: {m['ceiling']:.2f} m.")
    else:
        say(f"Ceiling: not in the scan (the highest point is {m['top']:.2f} m above the floor).")
    say("In the picture: the room from above on a 1 m grid, everything up to 1.95 m high; darker = higher. "
        "The walls are dark lines: a gap in one is a door, a lighter part a window (you see the wall under its sill). "
        "Tall cupboards show as dark outlines. The top of the picture is not necessarily the window wall: "
        "match the sides with the photos.")
    k = m["k"]
    if k != 1 or not (1.2 <= width <= 30 and 1.2 <= length <= 30) or (m["ceiling"] is not None and not 1.8 <= m["ceiling"] <= 6):
        say("warning: these sizes don't look like metres, so the scan may not be in metres (scans made from photos "
            "often aren't). Use it for the shape and proportions, and ask for one measurement.")
    return m


def cmd_scan(name):
    scan_report(space_dir(name))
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
    for key, words in (("floor", "floor colour"), ("wall", "wall colour")):
        c = room.get(key)
        if is_color(c):
            out[key] = c.lower()
        elif c is not None:
            warn(f"{words} {c!r} isn't #rrggbb, left out")
    rect_names = {}
    if "outline" in room:
        outline = clean_outline(room["outline"], warn)
        if outline:
            xs, zs = [c[0] for c in outline], [c[1] for c in outline]
            W, L = max(xs), max(zs)
            if not (1 <= W <= 50 and 1 <= L <= 50):
                warn(f"the room outline is {fmt(W)} × {fmt(L)} m, outside 1–50 m, left out")
                outline = None
        if outline:
            if abs(W - out["width"]) > 0.01 or abs(L - out["length"]) > 0.01:
                warn(f"room width and length set from the outline ({fmt(W)} × {fmt(L)} m)")
            out["width"], out["length"] = W, L
            if len(outline) == 4:
                # Just the bounding rectangle: no outline needed. Remember its wall numbers for openings.
                rect_names = {i: wall["side"] for i, wall in enumerate(outline_walls(outline, W, L))}
            else:
                out["outline"] = outline
    return out, rect_names


def outline_walls(outline, W, L):
    """The walls of an outline: wall i runs from corner i to corner i + 1. `side` is the way its outside faces;
    `main` marks the longest wall facing each way (the one a name like "west" means), unless two tie."""
    walls = []
    n = len(outline)
    for i in range(n):
        (x1, z1), (x2, z2) = outline[i], outline[(i + 1) % n]
        if z1 == z2:  # runs east-west: positions along it are x
            mid = (x1 + x2) / 2
            side = "north" if not inside_outline(mid, z1 - 0.001, outline, edge=False) else "south"
            walls.append({"axis": "x", "fixed": z1, "start": min(x1, x2), "end": max(x1, x2), "side": side})
        else:         # runs north-south: positions along it are z
            mid = (z1 + z2) / 2
            side = "west" if not inside_outline(x1 - 0.001, mid, outline, edge=False) else "east"
            walls.append({"axis": "z", "fixed": x1, "start": min(z1, z2), "end": max(z1, z2), "side": side})
    for side in WALLS:
        mine = sorted((w for w in walls if w["side"] == side), key=lambda w: w["start"] - w["end"])
        for w in mine:
            w["main"] = False
        if mine and (len(mine) == 1 or (mine[0]["end"] - mine[0]["start"]) - (mine[1]["end"] - mine[1]["start"]) > 0.01):
            mine[0]["main"] = True
    return walls


def rect_walls(W, L):
    return {"north": {"axis": "x", "fixed": 0, "start": 0, "end": W, "side": "north"},
            "south": {"axis": "x", "fixed": L, "start": 0, "end": W, "side": "south"},
            "west": {"axis": "z", "fixed": 0, "start": 0, "end": L, "side": "west"},
            "east": {"axis": "z", "fixed": W, "start": 0, "end": L, "side": "east"}}


def snap_values(values):
    """Values within 2 cm of an earlier one become that one."""
    kept, out = [], []
    for v in values:
        for k in kept:
            if abs(v - k) < 0.02:
                v = k
                break
        else:
            kept.append(v)
        out.append(v)
    return out


def segments_cross(a, b):
    """Two straight (axis-aligned) walls touch or cross."""
    (ax1, az1), (ax2, az2) = a
    (bx1, bz1), (bx2, bz2) = b
    return (max(min(ax1, ax2), min(bx1, bx2)) <= min(max(ax1, ax2), max(bx1, bx2)) + 1e-9 and
            max(min(az1, az2), min(bz1, bz2)) <= min(max(az1, az2), max(bz1, bz2)) + 1e-9)


def clean_outline(raw, warn):
    """SPEC §4: a list of corners with straight walls, or None (with a warning) when it can't be used."""
    def bad(reason):
        warn(f"the room outline {reason}, so the room is drawn as a rectangle")
        return None
    if not isinstance(raw, list) or not all(isinstance(c, list) and len(c) == 2 and all(isnum(v) for v in c) for c in raw):
        return bad("isn't a list of [x, z] corners")
    pts = [[r3(c[0]), r3(c[1])] for c in raw]
    if len(pts) > 1 and pts[-1] == pts[0]:
        pts.pop()
    if len(pts) < 4:
        return bad("has fewer than 4 corners")
    xs, zs = snap_values([p[0] for p in pts]), snap_values([p[1] for p in pts])
    snapped = [[x, z] for x, z in zip(xs, zs)]
    n = len(snapped)
    for i in range(n):
        (x1, z1), (x2, z2) = snapped[i], snapped[(i + 1) % n]
        if x1 != x2 and z1 != z2:
            return bad(f"has a wall at an angle (corner {i} to corner {(i + 1) % n})")
        if abs(x2 - x1) + abs(z2 - z1) < 0.05:
            return bad(f"has a wall shorter than 5 cm (corner {i} to corner {(i + 1) % n})")
    if min(xs) != 0 or min(zs) != 0:
        return bad("doesn't start at x = 0 and z = 0")
    segs = [(snapped[i], snapped[(i + 1) % n]) for i in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            if j == i + 1 or (i == 0 and j == n - 1):
                # Neighbours share a corner; they must not fold back along the same line.
                a, b = (segs[i], segs[j]) if j == i + 1 else (segs[j], segs[i])
                (p0, p1), (_, p2) = a, b
                if (p0[0] == p1[0] == p2[0] or p0[1] == p1[1] == p2[1]) and \
                        (p2[0] - p1[0]) * (p1[0] - p0[0]) + (p2[1] - p1[1]) * (p1[1] - p0[1]) < 0:
                    return bad("has walls that cross each other")
                continue
            if segments_cross(segs[i], segs[j]):
                return bad("has walls that cross each other")
    if snapped != pts:
        warn("some walls of the room outline were slightly crooked and were straightened")
    return snapped


def inside_outline(x, z, outline, edge=True):
    """Point inside the outline (or on its edge, when edge is true)."""
    n, inside = len(outline), False
    for i in range(n):
        (x1, z1), (x2, z2) = outline[i], outline[(i + 1) % n]
        if edge and min(x1, x2) - 1e-9 <= x <= max(x1, x2) + 1e-9 and min(z1, z2) - 1e-9 <= z <= max(z1, z2) + 1e-9:
            return True  # on this wall
        if (z1 > z) != (z2 > z) and x < x1 + (z - z1) * (x2 - x1) / (z2 - z1):
            inside = not inside
    return inside


def clean_openings(raw, room, warn, rect_names=None):
    H, W, L = room["height"], room["width"], room["length"]
    outline = room.get("outline")
    walls = outline_walls(outline, W, L) if outline else None
    named = rect_walls(W, L)
    items = raw if isinstance(raw, list) else []
    out, used, counters = [], set(), {"door": 0, "window": 0}
    for i, o in enumerate(items):
        if not isinstance(o, dict):
            warn(f"door/window #{i + 1} isn't an object, left out")
            continue
        who = o.get("id") or f"door/window #{i + 1}"
        wall = o.get("wall")
        if isinstance(wall, int) and not isinstance(wall, bool) and not walls and rect_names and wall in rect_names:
            wall = rect_names[wall]  # an outline that was just a rectangle: numbers become names
        if walls:
            if isinstance(wall, str) and wall in WALLS:
                matches = [i for i, w in enumerate(walls) if w["side"] == wall and w["main"]]
                if not matches:
                    n_side = sum(w["side"] == wall for w in walls)
                    why = f"two equally long walls face {wall}" if n_side else f"no wall faces {wall}"
                    warn(f'"{who}": {why}, give the wall number instead; left out')
                    continue
                wall = matches[0]
            if not (isinstance(wall, int) and not isinstance(wall, bool) and 0 <= wall < len(walls)):
                warn(f'"{who}": wall {wall!r} isn\'t a wall number from 0 to {len(walls) - 1}, left out')
                continue
            geo = walls[wall]
        elif wall in WALLS:
            geo = named[wall]
        else:
            warn(f'"{who}": wall {wall!r} isn\'t north, south, west or east, left out')
            continue
        if geo["end"] - geo["start"] < 0.3:
            warn(f'"{who}": wall {wall} is too short for a door or window, left out')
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
        na = r3(clamp(a, geo["start"], geo["end"] - 0.3))
        nb = r3(clamp(b, na + 0.3, geo["end"]))
        if abs(na - a) > 0.005 or abs(nb - b) > 0.005:
            where = f"the {wall} wall" if isinstance(wall, str) else f"wall {wall}"
            warn(f'"{who}": moved to fit {where} ({fmt(na)}–{fmt(nb)} m)')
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
        item = {"id": oid, "kind": kind, "wall": wall, "from": na, "to": nb, "bottom": bottom, "top": ntop}
        hinge = o.get("hinge")
        if hinge is not None:
            if kind != "door":
                warn(f'"{oid}": only doors have a hinge, removed')
            elif hinge not in ("left", "right"):
                warn(f'"{oid}": hinge {hinge!r} isn\'t left or right, removed')
            else:
                item["hinge"] = hinge
        depth = o.get("depth")
        if depth is not None:
            if kind == "door":
                warn(f'"{oid}": only windows have a depth, removed')
            elif not isnum(depth):
                warn(f'"{oid}": depth {depth!r} isn\'t a number, removed')
            else:
                nd = r3(clamp(depth, 0.06, 0.8))
                if abs(nd - depth) > 0.0005:
                    warn(f'"{oid}": window depth changed to {fmt(nd)} m')
                item["depth"] = nd
        out.append(item)
    # Overlapping openings on the same wall: warn only.
    for i, p in enumerate(out):
        for q in out[i + 1:]:
            if p["wall"] == q["wall"] and p["from"] < q["to"] - 0.001 and q["from"] < p["to"] - 0.001:
                where = f'the {p["wall"]} wall' if isinstance(p["wall"], str) else f'wall {p["wall"]}'
                warn(f'"{p["id"]}" and "{q["id"]}" overlap on {where}')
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
        outline = room.get("outline")
        if outline and typ != "ceiling-light":
            hw, hd = max(fw / 2 - 0.05, 0), max(fd / 2 - 0.05, 0)
            x0, z0 = obj["at"]
            grid = [(x0 + hw * (i / 3 - 1), z0 + hd * (j / 3 - 1)) for i in range(7) for j in range(7)]
            if not all(inside_outline(x, z, outline) for x, z in grid):
                warn(f'"{who}": sticks out of the room (outside the outline); move it or check the outline')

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


FREE_STANDING = {"rug", "chair", "ceiling-light", "plant", "floor-lamp", "table", "coffee-table", "armchair", "box", "lamp", "fan"}
BACK = {0: ("z", -1), 90: ("x", -1), 180: ("z", 1), 270: ("x", 1)}  # axis and direction the back points to


def nearest_wall(o, walls, axis, sign):
    """The nearest wall on one side of an object: the side pointing along `axis` in direction `sign`.
    Returns (gap, wall number, wall, half the object's size that way), or None."""
    fw, fd = footprint(o)
    x, z = o["at"]
    if axis == "x":
        edge, lo, hi, half, wall_axis = x + sign * fw / 2, z - fd / 2, z + fd / 2, fw / 2, "z"
    else:
        edge, lo, hi, half, wall_axis = z + sign * fd / 2, x - fw / 2, x + fw / 2, fd / 2, "x"
    best = None
    for i, wl in enumerate(walls):
        if wl["axis"] != wall_axis or min(hi, wl["end"]) - max(lo, wl["start"]) < 0.01:
            continue
        gap = (wl["fixed"] - edge) * sign
        if gap >= -1e-9 and (best is None or gap < best[0]):
            best = (gap, i, wl, half)
    return best


def room_walls(room):
    outline = room.get("outline")
    return outline_walls(outline, room["width"], room["length"]) if outline else list(rect_walls(room["width"], room["length"]).values())


def wall_name(room, i, wl):
    return f'the {wl["side"]} wall' if not room.get("outline") or wl["main"] else f"wall {i}"


def wall_gap_warnings(objects, room, warn):
    """A standing object whose back is 2–15 cm from the nearest wall behind it almost always belongs against it."""
    walls = room_walls(room)
    for o in objects:
        if o["elevation"] > 0.001 or o["type"] in FREE_STANDING:
            continue
        axis, sign = BACK[o["rot"]]
        best = nearest_wall(o, walls, axis, sign)
        if best is None:
            continue
        gap, i, wl, half = best
        if 0.02 <= gap + 1e-9 <= 0.15:
            x, z = o["at"]
            target = wl["fixed"] - sign * half
            at = [target, z] if axis == "x" else [x, target]
            warn(f'"{o["label"]}" has its back {round(gap * 100)} cm from {wall_name(room, i, wl)}; '
                 f'if it stands against it, set "at" to [{fmt(r3(at[0]))}, {fmt(r3(at[1]))}]')


NO_FRONT = {"rug", "plant", "ceiling-light", "box", "floor-lamp", "table", "coffee-table", "other", "fitness", "lamp"}
FACING_AWAY = {"north": 0, "west": 90, "south": 180, "east": 270}  # rot that faces away from that wall


def facing_wall_warnings(objects, room, warn):
    """A thing whose front touches a wall is almost always turned the wrong way round."""
    walls = room_walls(room)
    for o in objects:
        if o["type"] in NO_FRONT:
            continue
        axis, sign = BACK[o["rot"]]
        best = nearest_wall(o, walls, axis, -sign)  # the front points the other way from the back
        if best is None:
            continue
        gap, i, wl, _ = best
        if gap < 0.05:
            warn(f'"{o["label"]}" faces straight into {wall_name(room, i, wl)}; if it stands against that wall, '
                 f'its "rot" should be {FACING_AWAY[wl["side"]]}')


NORMALS = {"north": (0, -1), "south": (0, 1), "west": (-1, 0), "east": (1, 0)}


def door_swing(door, geo):
    """Points covering the quarter circle a door needs to open into the room (SPEC §4)."""
    nx, nz = NORMALS[geo["side"]]
    left = nz if geo["axis"] == "x" else -nx  # which way "left" runs along the wall, seen from inside
    hinge_at_from = (left < 0) == (door["hinge"] == "left")
    h, latch = (door["from"], 1) if hinge_at_from else (door["to"], -1)
    r = door["to"] - door["from"]
    pts = []
    for i in range(1, 7):
        for j in range(0, 7):
            rad, ang = r * i / 6, (math.pi / 2) * j / 6
            along, inward = h + latch * rad * math.cos(ang), rad * math.sin(ang)
            if geo["axis"] == "x":
                pts.append((along, geo["fixed"] - nz * inward))
            else:
                pts.append((geo["fixed"] - nx * inward, along))
    return pts


def door_swing_warnings(openings, objects, room, warn):
    W, L = room["width"], room["length"]
    outline = room.get("outline")
    walls = outline_walls(outline, W, L) if outline else None
    named = rect_walls(W, L)
    for d in openings:
        if d["kind"] != "door" or "hinge" not in d:
            continue
        geo = walls[d["wall"]] if walls else named[d["wall"]]
        pts = door_swing(d, geo)
        for o in objects:
            if o["type"] in ("rug", "ceiling-light") or o["elevation"] >= d["top"]:
                continue
            fw, fd = footprint(o)
            x, z = o["at"]
            if any(abs(px - x) < fw / 2 - 0.02 and abs(pz - z) < fd / 2 - 0.02 for px, pz in pts):
                warn(f'"{o["label"]}" is in the way of "{d["id"]}" opening')


MOVABLE = {"rug", "ceiling-light", "chair"}  # don't block the way: you walk on a rug and push a chair aside


def reach_warnings(openings, objects, room, warn):
    """Floor you can't reach from any door means furniture was probably placed across the room (SPEC §4)."""
    doors = [d for d in openings if d["kind"] == "door"]
    if not doors:
        return
    W, L = room["width"], room["length"]
    outline = room.get("outline") or [[0, 0], [W, 0], [W, L], [0, L]]
    walls = outline_walls(room["outline"], W, L) if room.get("outline") else None
    named = rect_walls(W, L)
    half = 0.2  # a person needs a passage about 40 cm wide
    blocks = []
    for o in objects:
        if o["type"] in MOVABLE or o["elevation"] > 0.5:
            continue
        fw, fd = footprint(o)
        blocks.append((o["at"][0] - fw / 2 - half, o["at"][1] - fd / 2 - half, o["at"][0] + fw / 2 + half, o["at"][1] + fd / 2 + half))
    step = max(0.05, math.ceil(math.sqrt(W * L / 40000) * 100) / 100)
    nx_, nz_ = int(W / step + 1e-9), int(L / step + 1e-9)

    def walkable(x, z):
        return (all(inside_outline(x + dx, z + dz, outline, edge=False) for dx in (-half, half) for dz in (-half, half))
                and not any(a < x < c and b < z < d for a, b, c, d in blocks))
    ok = [[walkable((i + 0.5) * step, (j + 0.5) * step) for j in range(nz_)] for i in range(nx_)]
    # Start just inside each door.
    queue = []
    for d in doors:
        geo = walls[d["wall"]] if walls else named[d["wall"]]
        nx, nz = NORMALS[geo["side"]]
        u = d["from"]
        while u <= d["to"]:
            x, z = (u, geo["fixed"] - nz * (half + step)) if geo["axis"] == "x" else (geo["fixed"] - nx * (half + step), u)
            i, j = int(x / step), int(z / step)
            if 0 <= i < nx_ and 0 <= j < nz_ and ok[i][j]:
                queue.append((i, j))
            u += step
    seen = set(queue)
    while queue:
        i, j = queue.pop()
        for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if 0 <= a < nx_ and 0 <= b < nz_ and ok[a][b] and (a, b) not in seen:
                seen.add((a, b))
                queue.append((a, b))
    total = sum(map(sum, ok))
    lost = (total - len(seen)) * step * step
    if not seen:
        warn("you can't walk in from any door: something stands right inside it")
    elif lost >= 1:
        warn(f"about {fmt(round(lost, 1))} m² of walkable floor can't be reached from the door (passages narrower than 40 cm); "
             f"check that no furniture stands across the room")


NEEDS_SUPPORT = {"monitor", "box", "plant", "lamp"}

# Things with a standard size, to catch a whole room drawn too big or too small (SPEC §4).
# kind, what is measured, usual range in metres, the middle of that range
SCALE_HINTS = [("door", "wide", (0.6, 1.05), 0.85), ("door", "high", (1.9, 2.25), 2.05), ("bed", "long", (1.85, 2.3), 2.0)]


def scale_warnings(openings, objects, warn):
    """An estimated room whose door or bed has an unusual size is probably drawn too big or too small."""
    found = []
    for o in openings:
        if o["kind"] == "door":
            found.append((f'"{o["id"]}"', "door", "wide", o["to"] - o["from"]))
            found.append((f'"{o["id"]}"', "door", "high", o["top"] - o["bottom"]))
    for o in objects:
        if o["type"] == "bed":
            found.append((f'"{o["label"]}"', "bed", "long", max(o["size"][0], o["size"][1])))
    for who, kind, what, value in found:
        _, _, (lo, hi), typical = next(h for h in SCALE_HINTS if h[0] == kind and h[1] == what)
        if lo <= value <= hi:
            continue
        pct = round(abs(value / typical - 1) * 100)
        bigger = "too big" if value > hi else "too small"
        warn(f'{who} is {fmt(r3(value))} m {what}; most {kind}s are {fmt(lo)}–{fmt(hi)} m. If it is an ordinary '
             f'{kind}, everything may be drawn about {pct}% {bigger}; check against the photos')


def resting_warnings(objects, warn):
    """Things placed on furniture should sit on its top, not float above it or sink into it."""
    def contains(o, x, z):
        fw, fd = footprint(o)
        return abs(x - o["at"][0]) <= fw / 2 + 1e-9 and abs(z - o["at"][1]) <= fd / 2 + 1e-9
    for o in objects:
        if o["elevation"] <= 0.001 or o["type"] == "ceiling-light":
            continue
        x, z = o["at"]
        bottom = o["elevation"]
        below = [q for q in objects if q is not o and q["type"] not in ("ceiling-light", "rug")
                 and contains(q, x, z) and q["elevation"] + q["size"][2] <= bottom + 0.15 + 1e-9]
        if not below:
            if o["type"] in NEEDS_SUPPORT:
                warn(f'"{o["label"]}" is {fmt(r3(bottom))} m above the floor with nothing under it')
            continue
        q = max(below, key=lambda q: q["elevation"] + q["size"][2])
        top = r3(q["elevation"] + q["size"][2])
        gap = bottom - top
        if 0.01 <= abs(gap) + 1e-9 <= 0.15:
            how = f"floats {round(gap * 100)} cm above" if gap > 0 else f"sinks {round(-gap * 100)} cm into"
            warn(f'"{o["label"]}" {how} "{q["label"]}"; to sit on it, set "elevation" to {fmt(top)}')


# ---------------------------------------------------------------------------
# devices: smart devices you can use in the twin (SPEC §3 devices, §4)
# ---------------------------------------------------------------------------

DEVICE_KINDS = ["light", "plug", "blinds", "thermostat", "fan", "lock", "speaker", "sensor"]
SENSOR_MEASURES = ["temperature", "humidity", "motion", "contact", "air", "soil"]
DEVICE_WORDS = {"light": "Light", "plug": "Smart plug", "blinds": "Blinds", "thermostat": "Thermostat", "fan": "Fan",
                "lock": "Smart lock", "speaker": "Speaker",
                "temperature": "Temperature sensor", "humidity": "Humidity sensor", "motion": "Motion sensor",
                "contact": "Contact sensor", "air": "Air quality sensor", "soil": "Plant sensor"}
MAX_DEVICES = 50
# state key: (type, default, low, high, decimals); type "bool", "num" or "color"
DEVICE_STATES = {
    "light": {"on": ("bool", True), "brightness": ("num", 100, 1, 100, 0), "color": ("color", "#ffd9a0")},
    "plug": {"on": ("bool", True)},
    "blinds": {"open": ("num", 100, 0, 100, 0)},
    "thermostat": {"target": ("num", 21, 5, 30, 1), "current": ("num", 20, 5, 35, 1)},
    "temperature": {"value": ("num", 21, 5, 35, 1)},
    "humidity": {"value": ("num", 45, 0, 100, 1)},
    "air": {"value": ("num", 600, 350, 5000, 0)},
    "motion": {"detected": ("bool", False)},
    "contact": {"open": ("bool", False)},
    "soil": {"value": ("num", 60, 0, 100, 0), "water_below": ("num", 30, 5, 80, 0)},
    "fan": {"on": ("bool", False), "speed": ("num", 2, 1, 3, 0)},
    "lock": {"locked": ("bool", True)},
    "speaker": {"playing": ("bool", False), "volume": ("num", 30, 0, 100, 0)},
}
# Devices from the furniture, for a scene with no "devices" key (SPEC §4).
DEVICE_FOR_TYPE = {"ceiling-light": "light", "floor-lamp": "light", "lamp": "light", "tv": "plug", "monitor": "plug",
                   "radiator": "thermostat", "fan": "fan", "speaker": "speaker", "plant": "soil"}


def furniture_device(o):
    """The device a piece of furniture is (SPEC §4 Devices from the furniture); a plant gets a plant sensor."""
    what = DEVICE_FOR_TYPE[o["type"]]
    if what in SENSOR_MEASURES:
        return {"id": f'{o["id"]}-sensor', "kind": "sensor", "measures": what, "label": o["label"], "object": o["id"]}
    return {"id": o["id"], "kind": what, "label": o["label"], "object": o["id"]}


def device_elevation(kind, measures, H):
    if kind in ("light", "fan"):
        return r3(max(H - 0.3, 0))
    if kind == "plug" or measures == "soil":
        return 0.3
    if kind == "speaker":
        return min(1.0, H)
    if measures == "motion":
        return min(2.2, H)
    return min(1.5, H)


def clean_state(raw, schema):
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for key, spec in schema.items():
        v = raw.get(key)
        if spec[0] == "bool":
            out[key] = v if isinstance(v, bool) else spec[1]
        elif spec[0] == "color":
            out[key] = v.lower() if is_color(v) else spec[1]
        else:
            _, default, lo, hi, dec = spec
            if not isnum(v):
                v = default
            v = round(min(max(float(v), lo), hi), dec)
            out[key] = int(v) if dec == 0 or v == int(v) else v
    return out


def clean_devices(raw, room, openings, objects, warn):
    if raw is None:
        return []
    if not isinstance(raw, list):
        warn("devices isn't a list, left out")
        return []
    W, L, H = room["width"], room["length"], room["height"]
    object_ids = {o["id"] for o in objects}
    opening_kind = {o["id"]: o["kind"] for o in openings}
    out, used = [], set()
    for i, d in enumerate(raw):
        if len(out) == MAX_DEVICES:
            warn(f"there were {len(raw)} devices, kept the first {MAX_DEVICES}")
            break
        if not isinstance(d, dict):
            warn(f"device #{i + 1} isn't an object, left out")
            continue
        label = d.get("label").strip()[:60] if isinstance(d.get("label"), str) and d.get("label").strip() else None
        kind = d.get("kind").strip().lower() if isinstance(d.get("kind"), str) else ""
        who = label or kind or f"device #{i + 1}"
        if kind not in DEVICE_KINDS:
            warn(f'"{who}": kind {d.get("kind")!r} isn\'t one of {", ".join(DEVICE_KINDS)}, left out')
            continue
        measures = None
        if kind == "sensor":
            measures = d.get("measures").strip().lower() if isinstance(d.get("measures"), str) else None
            if measures not in SENSOR_MEASURES:
                warn(f'"{who}": a sensor needs "measures" ({", ".join(SENSOR_MEASURES)}), left out')
                continue
        label = label or DEVICE_WORDS[measures or kind]
        who = label
        dev = {"id": unique(slug(d.get("id") or "") or slug(label) or kind, used), "kind": kind}
        if measures:
            dev["measures"] = measures
        dev["label"] = label

        obj = d.get("object")
        if obj is not None and obj not in object_ids:
            warn(f'"{who}": object {obj!r} isn\'t in the room, removed')
            obj = None
        opening = d.get("opening")
        needs_opening = kind in ("blinds", "lock") or measures == "contact"
        if needs_opening:
            what = {"blinds": "window", "lock": "door"}.get(kind, "window or door")
            why = (f'needs the {what} it belongs to ("opening")' if opening is None
                   else f"door/window {opening!r} isn't in the room" if opening not in opening_kind
                   else f"blinds belong on a window, not on {opening!r}" if kind == "blinds" and opening_kind[opening] != "window"
                   else f"a lock belongs on a door, not on {opening!r}" if kind == "lock" and opening_kind[opening] != "door"
                   else None)
            if why:
                warn(f'"{who}": {why}, left out')
                used.discard(dev["id"])
                continue
        else:
            opening = None
        if obj is not None:
            dev["object"] = obj
        if opening is not None:
            dev["opening"] = opening
        if obj is None and opening is None:
            at = d.get("at")
            if isinstance(at, list) and len(at) == 2 and all(isnum(v) for v in at):
                x, z = min(max(float(at[0]), 0), W), min(max(float(at[1]), 0), L)
                if math.hypot(x - at[0], z - at[1]) > 0.05:
                    warn(f'"{who}": was outside the room, moved back in')
                dev["at"] = [r3(x), r3(z)]
            else:
                warn(f'"{who}": position missing, put in the middle of the room')
                dev["at"] = [r3(W / 2), r3(L / 2)]
            elev = d.get("elevation")
            dev["elevation"] = r3(min(max(float(elev), 0), H)) if isnum(elev) else device_elevation(kind, measures, H)
        dev["state"] = clean_state(d.get("state"), DEVICE_STATES[measures or kind])
        if isinstance(d.get("notes"), str) and d["notes"].strip():
            dev["notes"] = d["notes"].strip()[:200]
        out.append(dev)
    return out


def clean_scene(scene):
    """Clean a scene as SPEC §4 says. Returns (cleaned scene, warnings). Raises Fail on errors."""
    if not isinstance(scene, dict):
        raise Fail("scene.json must contain one JSON object ({ … }).")
    if "version" in scene and scene["version"] != 1:
        raise Fail(f"This scene is version {scene['version']!r}; this TwinSpace understands version 1 only.")
    warnings = []
    warn = warnings.append
    room, rect_names = clean_room(scene.get("room"), warn)
    openings = clean_openings(scene.get("openings"), room, warn, rect_names)
    objects = clean_objects(scene.get("objects"), room, warn)
    if not objects and not openings:
        raise Fail("The scene has no furniture and no doors or windows, so there's nothing to show.")
    overlap_warnings(objects, warn)
    wall_gap_warnings(objects, room, warn)
    facing_wall_warnings(objects, room, warn)
    resting_warnings(objects, warn)
    door_swing_warnings(openings, objects, room, warn)
    reach_warnings(openings, objects, room, warn)
    raw_devices = scene.get("devices")
    if "devices" not in scene:
        raw_devices = [furniture_device(o) for o in objects if o["type"] in DEVICE_FOR_TYPE]
    devices = clean_devices(raw_devices, room, openings, objects, warn)

    conf = scene.get("confidence") if isinstance(scene.get("confidence"), dict) else {}
    room_size = conf.get("room_size")
    if room_size not in ("measured", "estimated"):
        room_size = "estimated"
    if room_size == "estimated":
        scale_warnings(openings, objects, warn)
    notes = [n.strip()[:300] for n in conf.get("notes", []) if isinstance(n, str) and n.strip()] \
        if isinstance(conf.get("notes"), list) else []
    if len(notes) > 12:
        warn(f"there were {len(notes)} confidence notes, kept the first 12")
        notes = notes[:12]

    name = scene.get("name")
    name = name.strip()[:80] if isinstance(name, str) and name.strip() else "My space"
    out = {"version": 1, "name": name, "units": "m", "room": room, "openings": openings, "objects": objects,
           "devices": devices}
    out["confidence"] = {"room_size": room_size, "notes": notes}
    if "source" in scene:
        out["source"] = scene["source"]
    return out, warnings


def scene_text(scene):
    return json.dumps(scene, indent=2, ensure_ascii=False) + "\n"


def read_scene(name):
    path = space_dir(name) / "scene.json"
    if not path.is_file():
        raise Fail(f"There is no scene yet: {rel(path)} doesn't exist.")
    return read_json(path)


def read_json(path):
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
    say(f"OK  {scene['name']} · {fmt(room['width'])} × {fmt(room['length'])} m"
        f"{' (not a rectangle)' if room.get('outline') else ''} · "
        f"{n} object{'s' if n != 1 else ''} · {k} {'door/window' if k == 1 else 'doors/windows'} · "
        f"{'' if not scene.get('devices') else str(len(scene['devices'])) + (' device · ' if len(scene['devices']) == 1 else ' devices · ')}"
        f"room size {scene['confidence']['room_size']}")
    for w in warnings:
        say(f"warning: {w}")
    if scene != original:
        say(f"{rel(path)} was tidied and saved.")
    return scene


def run_playground(name):
    """Clean playground.json (if there is one) like the scene, save it if it changed, print its warnings
    with "playground: " in front. Returns the cleaned Playground or None (SPEC §4)."""
    path = space_dir(name) / PLAYGROUND
    if not path.is_file():
        return None
    original = read_json(path)
    try:
        play, warnings = clean_scene(original)
    except Fail as e:
        raise Fail(f"{PLAYGROUND}: {e}")
    if play != original:
        path.write_text(scene_text(play), encoding="utf-8")
    for w in warnings:
        say(f"playground: warning: {w}")
    return play


def cmd_check(name):
    run_check(name)
    run_playground(name)
    return 0


# ---------------------------------------------------------------------------
# bundle
# ---------------------------------------------------------------------------

def scene_for_html(scene):
    """The scene as JSON that can sit safely inside a <script> tag (SPEC §4 bundle)."""
    text = json.dumps(scene, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c")


LIB_IMPORT_RE = re.compile(r"""import\s*\{([^}]*)\}\s*from\s*['"]three['"]\s*;?""")
LIB_EXPORT_RE = re.compile(r"export\s*\{([^}]*)\}\s*;?\s*$")


def library_module(src, target):
    """One library file as an inline module that hands its exports to window.__twinLib (SPEC §4 bundle)."""
    def names(body, sep):
        out = []
        for part in body.split(","):
            part = part.strip()
            if not part:
                continue
            a, _, b = part.partition(" as ")
            a, b = a.strip(), (b or a).strip()
            if not (re.fullmatch(r"[\w$]+", a) and re.fullmatch(r"[\w$]+", b)):
                raise ValueError(part)
            out.append(sep(a, b))
        return ", ".join(out)
    damaged = Fail("The 3D library in viewer/vendor/ is missing or damaged. Get a fresh copy of TwinSpace.")
    if "</script" in src.lower() or "<!--" in src or len(LIB_EXPORT_RE.findall(src)) != 1:
        raise damaged
    try:
        src = LIB_IMPORT_RE.sub(lambda m: "const {" + names(m.group(1), lambda a, b: a if a == b else f"{a}: {b}")
                                + "} = window.__twinLib.three;", src)
        src = LIB_EXPORT_RE.sub(lambda m: f"Object.assign(window.__twinLib.{target}, {{"
                                + names(m.group(1), lambda a, b: f"{b}: {a}") + "});\n", src)
    except ValueError:
        raise damaged
    if re.search(r"^\s*(import|export)\b", src, re.M):
        raise damaged
    return ('<script type="module">\nwindow.__twinLib ||= { three: {}, addons: {} };\n' + src + "</script>")


def library_html():
    parts = []
    for name, target in LIBRARY:
        path = VENDOR / name
        if not path.is_file():
            raise Fail("The 3D library in viewer/vendor/ is missing or damaged. Get a fresh copy of TwinSpace.")
        parts.append(library_module(path.read_text(encoding="utf-8"), target))
    return "\n".join(parts)


def render(template, scene, playground=None):
    """Insert the scene, the Playground and the title into the viewer template."""
    if (len(SCENE_TAG_RE.findall(template)) != 1 or len(TITLE_RE.findall(template)) != 1
            or len(PLAY_TAG_RE.findall(template)) != 1):
        raise Fail("The viewer template is damaged (viewer/template.html). Get a fresh copy of TwinSpace.")
    title = html.escape(f"{scene.get('name') or 'My space'} Twin")
    data = scene_for_html(scene)
    if template.count(LIBRARY_MARK) != 1:
        raise Fail("The viewer template is damaged (viewer/template.html). Get a fresh copy of TwinSpace.")
    out = template.replace(LIBRARY_MARK, library_html(), 1)  # first, so nothing in the scene can look like the mark
    out = SCENE_TAG_RE.sub(lambda m: m.group(1) + data + m.group(2), out, count=1)
    play = "null" if playground is None else scene_for_html(playground)
    out = PLAY_TAG_RE.sub(lambda m: m.group(1) + play + m.group(2), out, count=1)
    return TITLE_RE.sub(lambda m: m.group(1) + title + m.group(2), out, count=1)


def cmd_bundle(name):
    scene = run_check(name)
    playground = run_playground(name)
    if not TEMPLATE.is_file():
        raise Fail(f"The viewer template is missing: {rel(TEMPLATE)}")
    out = render(TEMPLATE.read_text(encoding="utf-8"), scene, playground)
    target = space_dir(name) / "twin.html"
    target.write_text(out, encoding="utf-8")
    plan = space_dir(name) / "floorplan.svg"
    plan.write_text(floorplan_svg(scene), encoding="utf-8")
    say(f"Twin written: {target}")
    say(f"Floor plan written: {plan}")
    return 0


# ---------------------------------------------------------------------------
# floorplan: an SVG floor plan from the scene (SPEC §4)
# ---------------------------------------------------------------------------

def grow_outline(outline, walls, pad):
    """The outline moved outward by `pad` metres, wall by wall (corner i sits between wall i-1 and wall i)."""
    n = len(walls)
    out = []
    for i, w in enumerate(walls):
        prev = walls[i - 1]
        moved = lambda wl: wl["fixed"] + pad * NORMALS[wl["side"]][1 if wl["axis"] == "x" else 0]
        cx, cz = outline[i]
        if prev["axis"] == w["axis"]:
            out.append([cx, moved(w)] if w["axis"] == "x" else [moved(w), cz])
        else:
            out.append([moved(prev), moved(w)] if w["axis"] == "x" else [moved(w), moved(prev)])
    return out


def floor_area(room, objects):
    """Floor area and the part not covered by furniture standing on the floor, in m² (SPEC §4 Floor area)."""
    W, L = room["width"], room["length"]
    outline = room.get("outline") or [[0, 0], [W, 0], [W, L], [0, L]]
    n = len(outline)
    area = abs(sum(outline[i][0] * outline[(i + 1) % n][1] - outline[(i + 1) % n][0] * outline[i][1] for i in range(n))) / 2
    boxes = []
    for o in objects:
        if o["elevation"] <= 0.01 and o["type"] not in ("rug", "ceiling-light"):
            fw, fd = footprint(o)
            boxes.append((o["at"][0] - fw / 2, o["at"][1] - fd / 2, o["at"][0] + fw / 2, o["at"][1] + fd / 2))
    step, free = max(0.05, math.ceil(math.sqrt(W * L / 40000) * 100) / 100), 0  # at most about 40 000 points
    for i in range(int(W / step + 1e-9)):
        x = (i + 0.5) * step
        for j in range(int(L / step + 1e-9)):
            z = (j + 0.5) * step
            if inside_outline(x, z, outline) and not any(a <= x <= c and b <= z <= d for a, b, c, d in boxes):
                free += 1
    return round(area, 1), round(free * step * step, 1)


def floorplan_svg(scene):
    S, T = 100, 0.12              # pixels per metre, wall thickness in metres
    room = scene["room"]
    W, L = room["width"], room["length"]
    outline = room.get("outline") or [[0, 0], [W, 0], [W, L], [0, L]]
    walls = outline_walls(outline, W, L)
    named = {} if room.get("outline") else {w["side"]: i for i, w in enumerate(walls)}
    objects = [o for o in scene["objects"] if o["type"] != "ceiling-light"]
    wall_of = lambda o: o["wall"] if isinstance(o["wall"], int) else named[o["wall"]]
    # How far each wall's outside reaches (deep windows stick out), so text outside the walls clears them.
    reach = [max([T] + [o.get("depth", 0) for o in scene["openings"] if o["kind"] == "window" and wall_of(o) == i])
             for i in range(len(walls))]
    extra = max(reach) - T
    ox, oy = round(100 + extra * S), round(185 + extra * S)   # where x = 0, z = 0 lands
    devices = scene.get("devices", [])
    list_h = 36 + 18 * len(objects) + (36 + 18 * len(devices) if devices else 0)
    width, height = max(int(W * S + 2 * ox), 560), int(L * S + oy + 130 + extra * S + list_h)
    X = lambda x: round(ox + x * S, 1)
    Y = lambda z: round(oy + z * S, 1)
    esc = lambda t: html.escape(str(t), quote=True)
    ink, muted, bg, floor, wall_c = "#2b2926", "#7a7166", "#faf8f4", "#efe7da", "#2b2926"
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
             f'font-family="system-ui, -apple-system, Segoe UI, Roboto, sans-serif">',
             f'<rect width="{width}" height="{height}" fill="{bg}"/>']
    pts = lambda poly: " ".join(f"{X(x)},{Y(z)}" for x, z in poly)

    # Title.
    size = f"{fmt(W)} × {fmt(L)} m" + (" at its widest" if room.get("outline") else "")
    parts.append(f'<text x="{ox}" y="44" font-size="22" font-weight="700" fill="{ink}">{esc(scene["name"])}</text>')
    area, free = floor_area(room, scene["objects"])
    parts.append(f'<text x="{ox}" y="70" font-size="14" fill="{muted}">{esc(size)} · ceiling {fmt(room["height"])} m · '
                 f'sizes {esc(scene["confidence"]["room_size"])}</text>')
    parts.append(f'<text x="{ox}" y="90" font-size="14" fill="{muted}">Floor {fmt(area)} m², about {fmt(free)} m² free</text>')

    # Walls: the grown outline in wall colour, the room on top.
    parts.append(f'<polygon points="{pts(grow_outline(outline, walls, T))}" fill="{wall_c}"/>')
    parts.append(f'<polygon points="{pts(outline)}" fill="{floor}"/>')

    def wall_rect(wl, a, b, d0, d1):
        """A rectangle along wall wl from a to b, from d0 to d1 metres outward."""
        nx, nz = NORMALS[wl["side"]]
        if wl["axis"] == "x":
            z0, z1 = sorted((wl["fixed"] + nz * d0, wl["fixed"] + nz * d1))
            return a, z0, b, z1
        x0, x1 = sorted((wl["fixed"] + nx * d0, wl["fixed"] + nx * d1))
        return x0, a, x1, b

    def rect(x0, z0, x1, z1, **attrs):
        extra = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in attrs.items())
        return f'<rect x="{X(x0)}" y="{Y(z0)}" width="{round((x1 - x0) * S, 1)}" height="{round((z1 - z0) * S, 1)}" {extra}/>'

    # Doors and windows.
    for o in scene["openings"]:
        wl = walls[o["wall"]] if isinstance(o["wall"], int) else walls[named[o["wall"]]]
        a, b = o["from"], o["to"]
        nx, nz = NORMALS[wl["side"]]
        if o["kind"] == "window":
            depth = max(o.get("depth", 0), T)
            if depth > T:
                parts.append(rect(*wall_rect(wl, a - T, b + T, T - 0.01, depth), fill=wall_c))
            parts.append(rect(*wall_rect(wl, a, b, -0.005, depth), fill=bg))
            for f in (depth - 0.05, depth - 0.02):
                x0, z0, x1, z1 = wall_rect(wl, a, b, f, f)
                parts.append(f'<line x1="{X(x0)}" y1="{Y(z0)}" x2="{X(x1)}" y2="{Y(z1)}" stroke="#5b8fb0" stroke-width="1.5"/>')
            for e in (a, b):
                x0, z0, x1, z1 = wall_rect(wl, e, e, depth - 0.06, depth)
                parts.append(f'<line x1="{X(x0)}" y1="{Y(z0)}" x2="{X(x1)}" y2="{Y(z1)}" stroke="#5b8fb0" stroke-width="1.5"/>')
        else:
            parts.append(rect(*wall_rect(wl, a, b, -0.005, T + 0.005), fill=floor))
            if "hinge" in o:
                left = nz if wl["axis"] == "x" else -nx
                at_from = (left < 0) == (o["hinge"] == "left")
                h, latch, r = (a, 1, b - a) if at_from else (b, -1, b - a)
                def pt(along, inward):
                    return (along, wl["fixed"] - nz * inward) if wl["axis"] == "x" else (wl["fixed"] - nx * inward, along)
                arc = [pt(h + latch * r * math.cos(t * math.pi / 48), r * math.sin(t * math.pi / 48)) for t in range(25)]
                parts.append(f'<polyline points="{pts(arc)}" fill="none" stroke="{muted}" stroke-width="1" stroke-dasharray="4 3"/>')
                hx, hz = pt(h, 0)
                ex, ez = arc[-1]
                parts.append(f'<line x1="{X(hx)}" y1="{Y(hz)}" x2="{X(ex)}" y2="{Y(ez)}" stroke="{ink}" stroke-width="2"/>')

    # Furniture: rugs first, then things on the floor, then things above it.
    order = sorted(range(len(objects)), key=lambda i: (objects[i]["type"] != "rug", objects[i]["elevation"] > 0.001))
    texts = []
    for i in order:
        o = objects[i]
        fw, fd = footprint(o)
        x, z = o["at"]
        x0, z0, x1, z1 = x - fw / 2, z - fd / 2, x + fw / 2, z + fd / 2
        style = {"fill": "#d8c9b1", "stroke": "#6d5e4b", "stroke_width": "1"}
        if o["type"] == "rug":
            style = {"fill": "#e6dccb", "stroke": "#9c8d77", "stroke_width": "1", "stroke_dasharray": "5 3"}
        elif o["elevation"] > 0.001:
            style.update({"fill_opacity": "0.55", "stroke_dasharray": "2 2"})
        parts.append(rect(x0, z0, x1, z1, **style, **{"class": "obj"}))
        if o["type"] not in NO_FRONT:
            # A thicker line on the front edge.
            fx = {0: (x0, z1, x1, z1), 90: (x1, z0, x1, z1), 180: (x0, z0, x1, z0), 270: (x0, z0, x0, z1)}[o["rot"]]
            parts.append(f'<line x1="{X(fx[0])}" y1="{Y(fx[1])}" x2="{X(fx[2])}" y2="{Y(fx[3])}" stroke="#6d5e4b" stroke-width="3"/>')
        texts.append((i, X(x), Y(z), fw, fd))

    # Labels and numbers last, so nothing covers them; numbers that would sit on top of each other
    # (a box on a wardrobe) move apart.
    placed = []
    for i, cx, cz, fw, fd in sorted(texts, key=lambda t: objects[t[0]]["elevation"]):
        n, label = i + 1, objects[i]["label"]
        while any(abs(cx - px) < 16 and abs(cz - pz) < 14 for px, pz in placed):
            cx += 18
        placed.append((cx, cz))
        if fw * S > 7 * len(label) + 16 and fd * S > 34 and len(placed) and cx == X(objects[i]["at"][0]):
            parts.append(f'<text x="{cx}" y="{cz - 3}" font-size="11" text-anchor="middle" fill="{ink}">{esc(label)}</text>')
            parts.append(f'<text x="{cx}" y="{cz + 11}" font-size="10" text-anchor="middle" fill="{muted}">{n}</text>')
        else:
            parts.append(f'<text x="{cx}" y="{cz + 4}" font-size="11" font-weight="600" text-anchor="middle" fill="{ink}">{n}</text>')

    # Smart devices: a lettered marker at each one's place.
    letter = lambda k: chr(65 + k % 26) + ("" if k < 26 else str(k // 26 + 1))
    by_id = {o["id"]: o for o in scene["objects"]}
    on_opening = {}
    for k, d in enumerate(devices):
        if "opening" in d:
            o = next(o for o in scene["openings"] if o["id"] == d["opening"])
            wl = walls[wall_of(o)]
            nx, nz = NORMALS[wl["side"]]
            m = on_opening.get(d["opening"], 0)
            on_opening[d["opening"]] = m + 1
            along = (o["from"] + o["to"]) / 2 + 0.25 * m
            x, z = (along, wl["fixed"] - nz * 0.18) if wl["axis"] == "x" else (wl["fixed"] - nx * 0.18, along)
        elif "object" in d:
            x, z = by_id[d["object"]]["at"]
        else:
            x, z = d["at"]
        cx, cz = X(x), Y(z)
        while any(abs(cx - px) < 18 and abs(cz - pz) < 18 for px, pz in placed):
            cz += 20
        placed.append((cx, cz))
        parts.append(f'<circle class="dev" cx="{cx}" cy="{cz}" r="9" fill="#f3c66b" stroke="{ink}" stroke-width="1.2"/>')
        parts.append(f'<text x="{cx}" y="{cz + 4}" font-size="10" font-weight="700" text-anchor="middle" fill="{ink}">{letter(k)}</text>')

    # Wall lengths just outside each wall, and the main walls' names beyond them.
    has = lambda i, kind: any(wall_of(o) == i and o["kind"] == kind for o in scene["openings"])
    for i, wl in enumerate(walls):
        nx, nz = NORMALS[wl["side"]]
        mid = (wl["start"] + wl["end"]) / 2
        def at(off):
            return (mid, wl["fixed"] + nz * off) if wl["axis"] == "x" else (wl["fixed"] + nx * off, mid)
        def text(off, body, size, color, weight="400"):
            tx, tz = at(off)
            rot = "" if wl["axis"] == "x" else f' transform="rotate(-90 {X(tx)} {Y(tz)})"'
            parts.append(f'<text x="{X(tx)}" y="{Y(tz) + 4}" font-size="{size}" font-weight="{weight}" text-anchor="middle" '
                         f'fill="{color}"{rot}>{body}</text>')
        if wl["end"] - wl["start"] >= 0.5:  # short walls (a niche's sides) would only clutter the corner
            text(reach[i] + 0.14, f"{fmt(r3(wl['end'] - wl['start']))} m", 11, ink, "600")
        if wl["main"]:
            words = ("window and door wall" if has(i, "window") and has(i, "door") else "window wall" if has(i, "window")
                     else "door wall" if has(i, "door") else "")
            text(reach[i] + 0.36, esc(wl["side"].capitalize() + (f" · {words}" if words else "")), 12, muted)

    # Scale bar.
    by = Y(L) + 90 + round(extra * S)
    parts.append(f'<line x1="{ox}" y1="{by}" x2="{ox + S}" y2="{by}" stroke="{ink}" stroke-width="2"/>')
    for x in (ox, ox + S):
        parts.append(f'<line x1="{x}" y1="{by - 5}" x2="{x}" y2="{by + 5}" stroke="{ink}" stroke-width="2"/>')
    parts.append(f'<text x="{ox + S + 10}" y="{by + 4}" font-size="12" fill="{muted}">1 m</text>')

    # The list.
    ly = by + 36
    for i, o in enumerate(objects):
        parts.append(f'<text x="{ox}" y="{ly + 18 * i}" font-size="12" fill="{ink}"><tspan font-weight="600">{i + 1}</tspan>'
                     f'  {esc(o["label"])} <tspan fill="{muted}">({esc(o["type"])})</tspan></text>')
    if devices:
        dy = ly + 18 * len(objects) + 24
        parts.append(f'<text x="{ox}" y="{dy}" font-size="12" font-weight="700" fill="{ink}">Devices (pretend for now)</text>')
        for k, d in enumerate(devices):
            parts.append(f'<text x="{ox}" y="{dy + 18 * (k + 1)}" font-size="12" fill="{ink}"><tspan font-weight="600">{letter(k)}</tspan>'
                         f'  {esc(d["label"])} <tspan fill="{muted}">({esc(DEVICE_WORDS[d.get("measures") or d["kind"]].lower())})</tspan></text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def cmd_floorplan(name):
    scene = run_check(name)
    target = space_dir(name) / "floorplan.svg"
    target.write_text(floorplan_svg(scene), encoding="utf-8")
    say(f"Floor plan written: {target}")
    return 0



# ---------------------------------------------------------------------------
# look: pictures of the twin, so the agent can check its own work (SPEC §4)
# ---------------------------------------------------------------------------

BROWSERS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]
BROWSER_NAMES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"]
VIEWS = [("3d.png", ""), ("above.png", "#plan"), ("inside.png", "#inside")]


def find_browser():
    for path in BROWSERS:
        if Path(path).is_file():
            return path
    for name in BROWSER_NAMES:
        found = shutil.which(name)
        if found:
            return found
    return None


def cmd_look(name):
    browser = find_browser()
    if not browser:
        raise Fail("To take pictures I need Google Chrome (or Chromium or Edge). Without it, check the scene by reading it.")
    cmd_bundle(name)
    twin_file = space_dir(name) / "twin.html"
    out = space_dir(name) / "look"
    out.mkdir(exist_ok=True)
    for old in out.glob("*.png"):
        old.unlink()
    url = twin_file.resolve().as_uri()
    for file, view in VIEWS:
        target = out / file
        with tempfile.TemporaryDirectory() as profile:
            try:
                subprocess.run([browser, "--headless=new", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                                "--hide-scrollbars", "--window-size=1280,800", "--virtual-time-budget=8000",
                                f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
                                f"--screenshot={target}", url + view],
                               capture_output=True, timeout=90)
            except (OSError, subprocess.TimeoutExpired):
                pass
        if not target.is_file() or target.stat().st_size < 5000:
            raise Fail("The pictures came out empty. Check the scene by reading it instead.")
        say(f"Picture: {target}")
    return 0


# ---------------------------------------------------------------------------
# the Playground: playground, changes, accept, edits (SPEC §4 The Playground)
# ---------------------------------------------------------------------------

PLAYGROUND = "playground.json"
EDITS_RE = re.compile(r"<twinspace-edits>(.*?)</twinspace-edits>", re.S)


def _what(old, new, fields):
    """Words for what changed between two versions of one thing."""
    out = []
    for word, keys in fields:
        if any(old.get(k) != new.get(k) for k in keys) and word not in out:
            out.append(word)
    rest = set(old) | set(new)
    for _, keys in fields:
        rest -= set(keys)
    if any(old.get(k) != new.get(k) for k in rest) and not out:
        out.append("changed")
    return out


OBJECT_WHAT = [("moved", ["at"]), ("turned", ["rot"]), ("resized", ["size"]), ("height above the floor", ["elevation"]),
               ("renamed", ["label"]), ("recoloured", ["color"]), ("type", ["type"]), ("notes", ["notes"])]
OPENING_WHAT = [("moved", ["wall", "from", "to"]), ("height", ["bottom", "top"]), ("hinge", ["hinge"]),
                ("depth", ["depth"]), ("kind", ["kind"])]
DEVICE_WHAT = [("kind", ["kind", "measures"]), ("renamed", ["label"]),
               ("moved", ["object", "opening", "at", "elevation"]), ("notes", ["notes"])]


def _no_state(d):
    return {k: v for k, v in d.items() if k != "state"}


def opening_label(o):
    return f"{'Door' if o['kind'] == 'door' else 'Window'} {o['id']}"


def device_label(d):
    words = DEVICE_WORDS[d.get("measures") or d["kind"]]
    return d["label"] if d["label"] == words else f"{d['label']} ({words.lower()})"


def scene_changes(mine, play):
    """Differences between My room and the Playground: [(change id, verb, label, [what])] (SPEC §4)."""
    out = []
    room_fields = [("size", ["width", "length"]), ("height", ["height"]), ("floor colour", ["floor"]), ("wall colour", ["wall"]),
                   ("shape", ["outline"])]
    if mine["room"] != play["room"]:
        out.append(("room", "Changed", "the room", _what(mine["room"], play["room"], room_fields)))
    for key, prefix, label, fields, strip in (
            ("openings", "opening:", opening_label, OPENING_WHAT, lambda x: x),
            ("objects", "", lambda o: o["label"], OBJECT_WHAT, lambda x: x),
            ("devices", "device:", device_label, DEVICE_WHAT, _no_state)):
        old = {x["id"]: x for x in mine.get(key, [])}
        new = {x["id"]: x for x in play.get(key, [])}
        for i, x in new.items():
            if i not in old:
                out.append((prefix + i, "Added", label(x), []))
            elif strip(old[i]) != strip(x):
                out.append((prefix + i, "Changed", label(x), _what(strip(old[i]), strip(x), fields)))
        for i, x in old.items():
            if i not in new:
                out.append((prefix + i, "Removed", label(x), []))
    return out


def change_line(c):
    cid, verb, label, what = c
    return f"{cid}  {verb}: {label}" + (f" ({', '.join(what)})" if what else "")


def _put(items, new_item, old_ids_order=None):
    for i, x in enumerate(items):
        if x["id"] == new_item["id"]:
            items[i] = new_item
            return
    items.append(new_item)


def accept_changes(mine, play, ids):
    """My room with the named changes taken from the Playground. Returns (new scene, lines to print).
    Raises Fail for ids that aren't changes."""
    import copy
    changes = {c[0]: c for c in scene_changes(mine, play)}
    if "all" in ids:
        ids = list(changes)
    unknown = [i for i in ids if i not in changes]
    if unknown:
        raise Fail(f"Not a change: {', '.join(unknown)}. Run changes to see the list.")
    new = copy.deepcopy(mine)
    lines, done, queue = [], set(), list(ids)
    lists = {"opening:": "openings", "device:": "devices", "": "objects"}
    while queue:
        cid = queue.pop(0)
        if cid in done:
            continue
        done.add(cid)
        c = changes[cid]
        lines.append(f"Kept in your room: {c[2]}" + {"Added": " (added)", "Removed": " (removed)"}.get(c[1], f" ({', '.join(c[3])})" if c[3] else ""))
        if cid == "room":
            new["room"] = copy.deepcopy(play["room"])
            continue
        prefix = "opening:" if cid.startswith("opening:") else "device:" if cid.startswith("device:") else ""
        key, item_id = lists[prefix], cid[len(prefix):]
        new.setdefault(key, [])
        if c[1] == "Removed":
            new[key] = [x for x in new[key] if x["id"] != item_id]
            if key in ("objects", "openings"):
                field = "object" if key == "objects" else "opening"
                gone = [d for d in new.get("devices", []) if d.get(field) == item_id]
                for d in gone:
                    lines.append(f"  also removed from your room: {device_label(d)} (it was on {c[2]})")
                new["devices"] = [d for d in new.get("devices", []) if d.get(field) != item_id]
            continue
        item = copy.deepcopy(next(x for x in play[key] if x["id"] == item_id))
        _put(new[key], item)
        if key == "devices":
            # Things that belong together come along: a device on new furniture or a new door or window.
            for field, pre, lst in (("object", "", "objects"), ("opening", "opening:", "openings")):
                ref = item.get(field)
                if ref and not any(x["id"] == ref for x in new.get(lst, [])) and (pre + ref) in changes and (pre + ref) not in done:
                    lines.append(f"  also kept, because {device_label(item)} is on it: {changes[pre + ref][2]}")
                    queue.insert(0, pre + ref)
    for k in ("name", "confidence", "source"):
        if k in play:
            new[k] = copy.deepcopy(play[k])
    return new, lines


def _load_both(name, make=False):
    mine = run_check(name)
    play = run_playground(name)
    if play is None and make:
        play = mine
        (space_dir(name) / PLAYGROUND).write_text(scene_text(mine), encoding="utf-8")
        say("Playground made from My room.")
    return mine, play


def cmd_playground(name, *args):
    if args not in ((), ("--reset",)):
        raise Fail("Usage: python3 tools/twin.py playground <name> [--reset]")
    path = space_dir(name) / PLAYGROUND
    if args and path.is_file():
        mine = run_check(name)
        path.write_text(scene_text(mine), encoding="utf-8")
        say("Playground reset to My room.")
    elif path.is_file():
        say("The Playground exists already; nothing changed.")
    else:
        _load_both(name, make=True)
    return cmd_bundle(name)


def cmd_changes(name):
    mine, play = _load_both(name)
    changes = scene_changes(mine, play) if play else []
    if not changes:
        say("The Playground is the same as My room.")
        return 0
    say(f"{len(changes)} change{'s' if len(changes) != 1 else ''} in the Playground, not yet in My room:")
    for c in changes:
        say("  " + change_line(c))
    return 0


def _accept(name, mine, play, ids):
    new, lines = accept_changes(mine, play, ids)
    cleaned, _ = clean_scene(new)
    (space_dir(name) / "scene.json").write_text(scene_text(cleaned), encoding="utf-8")
    for line in lines:
        say(line)
    left = len(scene_changes(cleaned, play))
    say(f"{left} change{'s' if left != 1 else ''} left in the Playground." if left else "My room and the Playground are the same now.")


def cmd_accept(name, *ids):
    if not ids:
        raise Fail("Say which changes to keep: python3 tools/twin.py accept <name> <change id…|all> (see changes).")
    mine, play = _load_both(name)
    if play is None:
        raise Fail("There's no Playground yet, so there's nothing to keep.")
    _accept(name, mine, play, list(ids))
    return cmd_bundle(name)


def cmd_edits(name, file=None):
    if not file:
        raise Fail("Usage: python3 tools/twin.py edits <name> <file with the pasted changes>")
    path = Path(file)
    no_block = Fail("I couldn't find the changes in that text. In the twin's Playground, press Copy changes and paste everything.")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise Fail(f"I couldn't read {file}.")
    m = EDITS_RE.search(text)
    if not m:
        raise no_block
    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError:
        raise no_block
    if not isinstance(data, dict) or data.get("twinspace") != "edits" or not isinstance(data.get("edits"), list):
        raise no_block
    mine, play = _load_both(name, make=True)
    import copy
    play = copy.deepcopy(play)
    applied = 0
    for e in data["edits"]:
        if not isinstance(e, dict) or e.get("item") not in ("object", "device", "opening", "room") or e.get("op") not in ("set", "remove"):
            say("Skipped an edit I don't understand.")
            continue
        if e["item"] == "room":
            if e["op"] != "set" or not isinstance(e.get("value"), dict):
                say("Skipped an edit I don't understand.")
                continue
            play["room"] = e["value"]
            applied += 1
            continue
        key = {"object": "objects", "device": "devices", "opening": "openings"}[e["item"]]
        play.setdefault(key, [])
        if e["op"] == "remove":
            before = len(play[key])
            play[key] = [x for x in play[key] if x.get("id") != e.get("id")]
            applied += before != len(play[key])
            if key == "openings":  # its devices go with it
                play["devices"] = [d for d in play.get("devices", []) if not isinstance(d, dict) or d.get("opening") != e.get("id")]
            continue
        value = e.get("value")
        if not isinstance(value, dict) or not isinstance(value.get("id"), str):
            say("Skipped an edit I don't understand.")
            continue
        if any(x.get("id") == value["id"] for x in play[key]) or e.get("added"):
            _put(play[key], value)
            applied += 1
        else:
            say(f"Skipped an edit for \"{value.get('label') or value['id']}\": it isn't in the Playground any more.")
    try:
        play, warnings = clean_scene(play)
    except Fail as err:
        raise Fail(f"{PLAYGROUND}: {err}")
    (space_dir(name) / PLAYGROUND).write_text(scene_text(play), encoding="utf-8")
    say(f"{applied} edit{'s' if applied != 1 else ''} put into the Playground.")
    for w in warnings:
        say(f"playground: warning: {w}")
    keep = [k for k in data.get("keep", []) if isinstance(k, str)]
    ids = {c[0] for c in scene_changes(mine, play)}
    for k in keep:
        if k not in ids:
            say(f"Skipped keeping {k}: it isn't a change any more.")
    keep = [k for k in keep if k in ids]
    if keep:
        _accept(name, mine, play, keep)
    else:
        say("Nothing was ticked, so My room stays as it is.")
    return cmd_bundle(name)


COMMANDS = {"new": cmd_new, "prepare": cmd_prepare, "scan": cmd_scan, "check": cmd_check, "bundle": cmd_bundle, "floorplan": cmd_floorplan, "look": cmd_look,
            "playground": cmd_playground, "changes": cmd_changes, "accept": cmd_accept, "edits": cmd_edits}
EXTRA_ARGS = {"playground", "accept", "edits"}  # commands that take more than the name


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2 or argv[0] not in COMMANDS or (len(argv) > 2 and argv[0] not in EXTRA_ARGS):
        say("Usage: python3 tools/twin.py <command> <name>")
        say("Commands: new, prepare, scan, check, bundle, floorplan, look, playground, changes, accept, edits")
        return 1
    try:
        return COMMANDS[argv[0]](*argv[1:])
    except Fail as e:
        say(f"error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
