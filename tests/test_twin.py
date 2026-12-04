"""Tests for tools/twin.py (SPEC §9). Run from the repo root: python3 -m unittest"""

import contextlib
import copy
import io
import json
import math
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import twin  # noqa: E402

SAMPLE = ROOT / "spaces" / "example-room" / "scene.json"
HAVE_SIPS = twin.have_sips()


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def run(*argv):
    """Run a twin.py command; returns (exit code, output)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = twin.main(list(argv))
    return code, out.getvalue()


def base_scene(**changes):
    scene = {
        "version": 1, "name": "Test room", "units": "m",
        "room": {"width": 4, "length": 5, "height": 2.6},
        "openings": [], "objects": [],
        "confidence": {"room_size": "estimated", "notes": []},
    }
    scene.update(changes)
    return scene


def obj(**fields):
    o = {"id": "thing", "type": "box", "label": "Thing", "at": [2, 2.5], "size": [0.5, 0.4, 0.4], "rot": 0, "elevation": 0}
    o.update(fields)
    return o


def clean(scene):
    return twin.clean_scene(scene)


def make_png(path, w, h, left=(255, 0, 0), right=(0, 0, 255)):
    """A small PNG: left half one colour, right half another (so rotation can be seen)."""
    half = w // 2
    row = b"\x00" + bytes(left) * half + bytes(right) * (w - half)
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(row * h)) + chunk(b"IEND", b""))
    Path(path).write_bytes(png)


def make_rotated_jpeg(path, w, h, orientation):
    """A JPEG whose pixels are w × h, with an EXIF orientation tag (like a phone photo)."""
    png = Path(path).with_suffix(".tmp.png")
    make_png(png, w, h)
    subprocess.run(["sips", "-s", "format", "jpeg", str(png), "--out", str(path)], capture_output=True, check=True)
    png.unlink()
    tiff = (b"MM\x00\x2a" + struct.pack(">I", 8) + struct.pack(">H", 1)
            + struct.pack(">HHIHH", 0x0112, 3, 1, orientation, 0) + struct.pack(">I", 0))
    app1 = b"\xff\xe1" + struct.pack(">H", len(tiff) + 8) + b"Exif\x00\x00" + tiff
    data = Path(path).read_bytes()
    Path(path).write_bytes(data[:2] + app1 + data[2:])


def bmp_pixel_rows(jpeg_path, tmp):
    """Decode a JPEG through sips to BMP; returns (width, height, pixel(x, y) -> (r, g, b)) with y=0 at the top."""
    bmp = Path(tmp) / "decoded.bmp"
    subprocess.run(["sips", "-s", "format", "bmp", str(jpeg_path), "--out", str(bmp)], capture_output=True, check=True)
    d = bmp.read_bytes()
    offset = struct.unpack("<I", d[10:14])[0]
    w, h = struct.unpack("<ii", d[18:26])
    bpp = struct.unpack("<H", d[28:30])[0] // 8
    stride = (w * bpp + 3) & ~3
    def pixel(x, y):
        row = (abs(h) - 1 - y) if h > 0 else y
        i = offset + row * stride + x * bpp
        b, g, r = d[i], d[i + 1], d[i + 2]
        return r, g, b
    return w, abs(h), pixel


class TempSpaces(unittest.TestCase):
    """Each test gets its own empty spaces/ folder."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.spaces = Path(self.tmp) / "spaces"
        self.spaces.mkdir()
        patcher = mock.patch.object(twin, "SPACES", self.spaces)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def write_scene(self, name, scene, text=None):
        d = self.spaces / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "scene.json").write_text(text if text is not None else json.dumps(scene), encoding="utf-8")
        return d / "scene.json"


# ---------------------------------------------------------------------------
# check: the sample
# ---------------------------------------------------------------------------

class SampleTests(unittest.TestCase):
    def test_sample_is_clean_and_unchanged(self):
        original = json.loads(SAMPLE.read_text(encoding="utf-8"))
        cleaned, warnings = clean(copy.deepcopy(original))
        self.assertEqual(warnings, [])
        self.assertEqual(cleaned, original)

    def test_sample_is_stored_in_check_format(self):
        text = SAMPLE.read_text(encoding="utf-8")
        self.assertEqual(twin.scene_text(json.loads(text)), text)


# ---------------------------------------------------------------------------
# check: cleaning rules
# ---------------------------------------------------------------------------

class RoomRules(unittest.TestCase):
    def test_room_clamped_and_defaults(self):
        s, w = clean(base_scene(room={"width": 0.5, "length": 80, "floor": "#ABCDEF"}, objects=[obj()]))
        self.assertEqual(s["room"], {"width": 1, "length": 50, "height": 2.6, "floor": "#abcdef"})
        self.assertTrue(any("width" in x for x in w))
        self.assertTrue(any("ceiling height" in x for x in w))

    def test_bad_floor_colour_dropped(self):
        s, w = clean(base_scene(room={"width": 4, "length": 5, "height": 2.6, "floor": "brown"}, objects=[obj()]))
        self.assertNotIn("floor", s["room"])
        self.assertTrue(any("floor colour" in x for x in w))


class OpeningRules(unittest.TestCase):
    def openings(self, *ops):
        return clean(base_scene(openings=list(ops)))

    def test_bad_wall_dropped(self):
        s, w = clean(base_scene(openings=[{"kind": "door", "wall": "up", "from": 1, "to": 2}], objects=[obj()]))
        self.assertEqual(s["openings"], [])
        self.assertTrue(any("wall 'up'" in x for x in w))

    def test_bad_kind_becomes_window(self):
        s, w = self.openings({"kind": "hatch", "wall": "north", "from": 1, "to": 2})
        self.assertEqual(s["openings"][0]["kind"], "window")
        self.assertEqual(s["openings"][0]["id"], "window-1")

    def test_from_to_swapped(self):
        s, w = self.openings({"kind": "window", "wall": "north", "from": 2.5, "to": 1.0})
        o = s["openings"][0]
        self.assertEqual((o["from"], o["to"]), (1.0, 2.5))
        self.assertTrue(any("swapped" in x for x in w))

    def test_clamped_to_wall_length(self):
        # west wall is the room length (5 m)
        s, w = self.openings({"kind": "window", "wall": "west", "from": 4.9, "to": 6.0})
        o = s["openings"][0]
        self.assertEqual((o["from"], o["to"]), (4.7, 5))
        s, w = self.openings({"kind": "window", "wall": "north", "from": 3.0, "to": 6.0})
        self.assertEqual(s["openings"][0]["to"], 4)  # north wall is the width (4 m)

    def test_door_heights(self):
        s, w = self.openings({"kind": "door", "wall": "south", "from": 1, "to": 2, "bottom": 0.5})
        o = s["openings"][0]
        self.assertEqual((o["bottom"], o["top"]), (0, 2.05))
        self.assertTrue(any("door starts at the floor" in x for x in w))

    def test_window_heights(self):
        s, _ = self.openings({"kind": "window", "wall": "north", "from": 1, "to": 2})
        self.assertEqual((s["openings"][0]["bottom"], s["openings"][0]["top"]), (0.9, 2.2))
        s, w = self.openings({"kind": "window", "wall": "north", "from": 1, "to": 2, "bottom": 2.5, "top": 3})
        o = s["openings"][0]
        self.assertEqual((o["bottom"], o["top"]), (2.25, 2.55))

    def test_ids_generated_per_kind_and_unique(self):
        s, _ = self.openings(
            {"kind": "door", "wall": "south", "from": 0, "to": 1},
            {"kind": "window", "wall": "north", "from": 0, "to": 1},
            {"kind": "window", "wall": "north", "from": 2, "to": 3},
            {"id": "door-1", "kind": "door", "wall": "east", "from": 1, "to": 2},
        )
        self.assertEqual([o["id"] for o in s["openings"]], ["door-1", "window-1", "window-2", "door-1-2"])

    def test_overlapping_openings_warned_not_changed(self):
        a = {"id": "window-1", "kind": "window", "wall": "north", "from": 1, "to": 2, "bottom": 0.9, "top": 2.2}
        b = {"id": "window-2", "kind": "window", "wall": "north", "from": 1.5, "to": 3, "bottom": 0.9, "top": 2.2}
        c = {"id": "window-3", "kind": "window", "wall": "south", "from": 1.5, "to": 3, "bottom": 0.9, "top": 2.2}
        s, w = self.openings(a, b, c)
        self.assertEqual(s["openings"], [a, b, c])
        self.assertEqual([x for x in w if "overlap" in x], ['"window-1" and "window-2" overlap on the north wall'])


class ObjectRules(unittest.TestCase):
    def one(self, room=None, **fields):
        scene = base_scene(objects=[obj(**fields)])
        if room:
            scene["room"] = room
        s, w = clean(scene)
        return s["objects"][0], w

    def test_unknown_type(self):
        o, w = self.one(type="lava-lamp", label="Lava lamp")
        self.assertEqual((o["type"], o["label"]), ("other", "Lava lamp"))
        self.assertIn("\"Lava lamp\": unknown type 'lava-lamp', drawn as a box", w)

    def test_missing_size_uses_default(self):
        o, w = self.one(type="bed", size=None)
        self.assertEqual(o["size"], [1.0, 2.05, 0.5])
        o, w = self.one(type="desk", size=[1, "x", 2])
        self.assertEqual(o["size"], [1.4, 0.7, 0.75])

    def test_rot_snapped(self):
        self.assertEqual(self.one(rot=100)[0]["rot"], 90)
        self.assertEqual(self.one(rot=-90)[0]["rot"], 270)
        self.assertEqual(self.one(rot=360)[0]["rot"], 0)
        o, w = self.one(rot=-90)
        self.assertEqual(w, [])

    def test_clamped_into_room_with_warning(self):
        o, w = self.one(at=[0, 0], size=[1, 1, 1])
        self.assertEqual(o["at"], [0.5, 0.5])
        self.assertTrue(any("outside the room" in x for x in w))

    def test_small_move_no_warning(self):
        o, w = self.one(at=[0.22, 2.5], size=[0.5, 0.4, 0.4])
        self.assertEqual(o["at"], [0.25, 2.5])
        self.assertEqual(w, [])

    def test_footprint_swapped_for_rot_90(self):
        # 2 m wide, 0.5 m deep, turned to face east: covers 0.5 m along x and 2 m along z.
        o, w = self.one(type="wardrobe", at=[0, 2.5], size=[2, 0.5, 2], rot=90)
        self.assertEqual(o["at"], [0.25, 2.5])
        o, w = self.one(type="wardrobe", at=[2, 0], size=[2, 0.5, 2], rot=90)
        self.assertEqual(o["at"], [2, 1])

    def test_size_limits_after_rotation(self):
        room = {"width": 3, "length": 6, "height": 2.6}
        o, w = self.one(room=room, type="kitchen-counter", at=[0.3, 3], size=[5, 0.6, 0.9], rot=90)
        self.assertEqual(o["size"], [5, 0.6, 0.9])  # along the 6 m wall: fits
        o, w = self.one(room=room, type="kitchen-counter", at=[1.5, 0.3], size=[5, 0.6, 0.9], rot=0)
        self.assertEqual(o["size"][0], 3)  # along the 3 m wall: cut to 3
        self.assertTrue(any("size made to fit" in x for x in w))
        o, w = self.one(room=room, at=[1, 1], size=[0.5, 0.5, 4])
        self.assertEqual(o["size"][2], 2.6)

    def test_missing_at_goes_to_centre(self):
        o, w = self.one(at=None)
        self.assertEqual(o["at"], [2, 2.5])
        self.assertTrue(any("middle of the room" in x for x in w))

    def test_elevation_clamped(self):
        self.assertEqual(self.one(elevation=-1)[0]["elevation"], 0)
        self.assertEqual(self.one(elevation=9)[0]["elevation"], 2.6)

    def test_ceiling_light_hangs_from_ceiling(self):
        o, w = self.one(type="ceiling-light", size=[0.4, 0.4, 0.1], elevation=0)
        self.assertEqual(o["elevation"], 2.5)
        self.assertTrue(any("ceiling light" in x for x in w))

    def test_ids_slugged_and_unique(self):
        s, _ = clean(base_scene(objects=[
            obj(id=None, type="chair", label="Chair"),
            obj(id=None, type="chair", label="Chair"),
            obj(id="Desk Chair!", type="chair", label="x"),
            obj(id=None, type="plant", label="Bücherregal"),
        ]))
        self.assertEqual([o["id"] for o in s["objects"]], ["chair", "chair-2", "desk-chair", "bucherregal"])

    def test_label_default_and_length(self):
        o, _ = self.one(label=None, type="desk")
        self.assertEqual(o["label"], "desk")
        o, _ = self.one(label="x" * 100)
        self.assertEqual(len(o["label"]), 60)

    def test_colours(self):
        o, w = self.one(color="#AABBCC")
        self.assertEqual(o["color"], "#aabbcc")
        o, w = self.one(color="red")
        self.assertNotIn("color", o)
        self.assertTrue(any("colour" in x for x in w))

    def test_notes_cut(self):
        o, _ = self.one(notes="n" * 300)
        self.assertEqual(len(o["notes"]), 200)


L_ROOM = [[0, 0], [4, 0], [4, 3], [2.5, 3], [2.5, 5], [0, 5]]


def l_scene(**room_changes):
    room = {"width": 4, "length": 5, "height": 2.5, "outline": [list(c) for c in L_ROOM]}
    room.update(room_changes)
    return base_scene(room=room, objects=[obj()])


class OutlineRules(unittest.TestCase):
    def test_kept_and_sets_bounding_box(self):
        s, w = clean(l_scene(width=3, length=4))
        self.assertEqual(s["room"]["outline"], L_ROOM)
        self.assertEqual((s["room"]["width"], s["room"]["length"]), (4, 5))
        self.assertEqual(w, ["room width and length set from the outline (4 × 5 m)"])
        self.assertEqual(list(s["room"]), ["width", "length", "height", "outline"])

    def test_clean_outline_no_warnings(self):
        _, w = clean(l_scene())
        self.assertEqual(w, [])

    def test_closing_corner_removed_and_crooked_wall_straightened(self):
        s, w = clean(l_scene(outline=L_ROOM + [[0, 0]]))
        self.assertEqual(s["room"]["outline"], L_ROOM)
        crooked = [[0, 0], [4, 0.01], [4, 3], [2.5, 3], [2.51, 5], [0, 5]]
        s, w = clean(l_scene(outline=crooked))
        self.assertEqual(s["room"]["outline"], L_ROOM)
        self.assertTrue(any("straightened" in x for x in w))

    def test_rectangle_outline_removed_and_wall_numbers_become_names(self):
        scene = base_scene(room={"width": 4, "length": 5, "height": 2.6, "outline": [[0, 0], [4, 0], [4, 5], [0, 5]]},
                           openings=[{"kind": "door", "wall": 2, "from": 1, "to": 1.9}], objects=[obj()])
        s, w = clean(scene)
        self.assertNotIn("outline", s["room"])
        self.assertEqual(s["openings"][0]["wall"], "south")
        self.assertEqual(w, [])

    def test_dropped_for_each_reason(self):
        cases = {
            "fewer than 4 corners": [[0, 0], [4, 0], [4, 5]],
            "isn't a list": [[0, 0], [4, 0], "x", [0, 5]],
            "at an angle": [[0, 0], [4, 0], [3, 5], [0, 5]],
            "shorter than 5 cm": [[0, 0], [4, 0], [4, 3], [3.97, 3], [3.97, 5], [0, 5]],
            "cross each other": [[0, 0], [4, 0], [4, 5], [2, 5], [2, -1], [0, -1]],
            "start at x = 0": [[1, 0], [4, 0], [4, 5], [1, 5]],
        }
        for reason, outline in cases.items():
            with self.subTest(reason):
                s, w = clean(l_scene(outline=outline))
                self.assertNotIn("outline", s["room"])
                self.assertTrue(any("drawn as a rectangle" in x for x in w), w)
        s, w = clean(l_scene(outline=[[0, 0], [4, 0], [4, 5], [2, 5], [2, 2], [3, 2], [3, 5], [0, 5]]))
        self.assertNotIn("outline", s["room"])  # a wall folds back on itself

    def test_openings_by_number_and_by_name(self):
        scene = l_scene()
        scene["openings"] = [
            {"kind": "window", "wall": 0, "from": 1, "to": 2.5},
            {"kind": "window", "wall": "north", "from": 0.5, "to": 0.9},
            {"kind": "door", "wall": "east", "from": 0.5, "to": 1.4},   # only wall 1 lies on the east side
            {"kind": "door", "wall": 3, "from": 1, "to": 2},            # wall 3 runs z 3..5 at x 2.5: clamped
            {"kind": "door", "wall": 9, "from": 1, "to": 2},
        ]
        s, w = clean(scene)
        self.assertEqual([(o["wall"], o["from"], o["to"]) for o in s["openings"]],
                         [(0, 1, 2.5), (0, 0.5, 0.9), (1, 0.5, 1.4), (3, 3, 3.3)])
        self.assertTrue(any("wall 3" in x and "moved" in x for x in w))
        self.assertTrue(any("from 0 to 5" in x for x in w))

    def test_name_with_several_walls_is_dropped(self):
        u = [[0, 0], [1.5, 0], [1.5, 2], [2.5, 2], [2.5, 0], [4, 0], [4, 4], [0, 4]]  # two equal walls at z = 0
        scene = base_scene(room={"width": 4, "length": 4, "outline": u},
                           openings=[{"kind": "window", "wall": "north", "from": 0.2, "to": 0.8}], objects=[obj(at=[2, 3])])
        s, w = clean(scene)
        self.assertEqual(s["openings"], [])
        self.assertTrue(any("two equally long walls face north" in x for x in w))

    def test_name_means_longest_wall_facing_that_way(self):
        niche = [[0.3, 0], [3.1, 0], [3.1, 4.6], [0.3, 4.6], [0.3, 0.9], [0, 0.9], [0, 0.3], [0.3, 0.3]]
        scene = base_scene(room={"width": 3.1, "length": 4.6, "height": 2.5, "outline": niche},
                           openings=[{"kind": "window", "wall": "west", "from": 2, "to": 3},
                                     {"kind": "window", "wall": 5, "from": 0.35, "to": 0.85}], objects=[obj(at=[2, 3])])
        s, w = clean(scene)
        self.assertEqual([o["wall"] for o in s["openings"]], [3, 5])  # wall 3 is the long west wall at x = 0.3
        self.assertEqual(w, [])

    def test_sticks_out_warning(self):
        scene = l_scene()
        scene["objects"] = [obj(id="bed", type="bed", label="Bed", at=[3.3, 4], size=[1, 2, 0.5]),
                            obj(id="desk", type="desk", label="Desk", at=[1, 1], size=[1.2, 0.6, 0.75])]
        s, w = clean(scene)
        self.assertEqual([x for x in w if "sticks out" in x],
                         ['"Bed": sticks out of the room (outside the outline); move it or check the outline'])
        self.assertEqual(s["objects"][0]["at"], [3.3, 4])

    def test_wall_gap_against_a_step_wall(self):
        scene = l_scene()
        # Wardrobe in the lower part, back towards wall 3 (x = 2.5), 10 cm off it.
        scene["objects"] = [obj(id="wardrobe", type="wardrobe", label="Wardrobe", at=[2.1, 4], size=[1, 0.6, 2], rot=270)]
        _, w = clean(scene)
        self.assertEqual([x for x in w if "from wall" in x],
                         ['"Wardrobe" has its back 10 cm from wall 3; if it stands against it, set "at" to [2.2, 4]'])


class WindowDepth(unittest.TestCase):
    def test_depth(self):
        s, w = clean(base_scene(objects=[obj()], openings=[
            {"kind": "window", "wall": "north", "from": 1, "to": 2, "depth": 0.35},
            {"kind": "window", "wall": "north", "from": 2.5, "to": 3.5, "depth": 2},
            {"kind": "window", "wall": "west", "from": 1, "to": 2, "depth": "deep"},
            {"kind": "door", "wall": "south", "from": 1, "to": 1.9, "depth": 0.3},
        ]))
        self.assertEqual([o.get("depth") for o in s["openings"]], [0.35, 0.8, None, None])
        self.assertEqual(list(s["openings"][0]), ["id", "kind", "wall", "from", "to", "bottom", "top", "depth"])
        self.assertEqual(len(w), 3)


class DoorHinge(unittest.TestCase):
    def test_hinge_cleaning(self):
        s, w = clean(base_scene(objects=[obj()], openings=[
            {"kind": "door", "wall": "south", "from": 1, "to": 1.9, "hinge": "left"},
            {"kind": "door", "wall": "east", "from": 1, "to": 1.9, "hinge": "middle"},
            {"kind": "window", "wall": "north", "from": 1, "to": 2, "hinge": "left", "depth": 0.3},
        ]))
        self.assertEqual([o.get("hinge") for o in s["openings"]], ["left", None, None])
        self.assertEqual(list(s["openings"][2]), ["id", "kind", "wall", "from", "to", "bottom", "top", "depth"])
        self.assertEqual(len(w), 2)

    def test_swing_blocked(self):
        # South wall door x 1..1.9. Seen from inside facing south, left is east: hinge "left" is at x = 1.9,
        # so it swings over x 1.0..1.9 and up to 0.9 m into the room (z 4.1..5).
        def run(hinge, at):
            _, w = clean(base_scene(objects=[obj(id="box", type="cabinet", label="Cabinet", at=at, size=[0.4, 0.4, 0.9])],
                                    openings=[{"kind": "door", "wall": "south", "from": 1, "to": 1.9, "hinge": hinge}]))
            return [x for x in w if "in the way" in x]
        self.assertEqual(run("left", [1.3, 4.6]), ['"Cabinet" is in the way of "door-1" opening'])
        self.assertEqual(run("left", [2.4, 4.6]), [])   # beside the hinge, outside the swing
        self.assertEqual(run("right", [2.4, 4.6]), [])
        self.assertEqual(run("right", [0.5, 4.6]), [])
        self.assertEqual(run("left", [1.3, 3.5]), [])   # further into the room than the door is wide

    def test_swing_on_west_wall(self):
        # West wall door z 2..2.9; facing west from inside, left is south (larger z): hinge left at z = 2.9.
        _, w = clean(base_scene(objects=[obj(id="c", type="cabinet", label="Cabinet", at=[0.3, 3.2], size=[0.4, 0.4, 0.9])],
                                openings=[{"kind": "door", "wall": "west", "from": 2, "to": 2.9, "hinge": "right"}]))
        self.assertEqual([x for x in w if "in the way" in x], [])  # hinge at z = 2: swings over z 2..2.9 only
        _, w = clean(base_scene(objects=[obj(id="c", type="cabinet", label="Cabinet", at=[0.3, 2.5], size=[0.4, 0.4, 0.9])],
                                openings=[{"kind": "door", "wall": "west", "from": 2, "to": 2.9, "hinge": "right"}]))
        self.assertEqual([x for x in w if "in the way" in x], ['"Cabinet" is in the way of "door-1" opening'])


class OverlapAndErrors(unittest.TestCase):
    def test_overlap_warning(self):
        s, w = clean(base_scene(objects=[
            obj(id="bed", type="bed", label="Bed", at=[1, 1.5], size=[1, 2, 0.5]),
            obj(id="wardrobe", type="wardrobe", label="Wardrobe", at=[1.2, 1.5], size=[1, 0.6, 2]),
            obj(id="rug", type="rug", label="Rug", at=[1, 1.5], size=[1.6, 1, 0.01]),
            obj(id="tv", type="tv", label="TV", at=[1, 1.5], size=[1, 0.1, 0.6], elevation=1.2),
        ]))
        overlaps = [x for x in w if "overlap" in x]
        self.assertEqual(overlaps, ['"Bed" and "Wardrobe" overlap by 0.48 m²'])
        self.assertEqual(s["objects"][0]["at"], [1, 1.5])  # not changed

    def test_wall_gap_warning(self):
        s, w = clean(base_scene(objects=[
            obj(id="wardrobe", type="wardrobe", label="Wardrobe", at=[0.38, 3.7], size=[1, 0.6, 2], rot=90),
            obj(id="desk", type="desk", label="Desk", at=[0.3, 1.5], size=[1.2, 0.6, 0.75], rot=90),
            obj(id="rug", type="rug", label="Rug", at=[1.6, 2], size=[1, 1, 0.01]),
            obj(id="shelf", type="shelf", label="Shelf", at=[2, 0.5], size=[0.8, 0.3, 1.8], elevation=0.5),
        ]))
        gaps = [x for x in w if "from the" in x]
        self.assertEqual(gaps, ['"Wardrobe" has its back 8 cm from the west wall; if it stands against it, set "at" to [0.3, 3.7]'])
        self.assertEqual(s["objects"][0]["at"], [0.38, 3.7])  # not changed

    def test_resting_warning(self):
        _, w = clean(base_scene(objects=[
            obj(id="desk", type="desk", label="Desk", at=[1, 1], size=[1.4, 0.7, 0.75]),
            obj(id="monitor", type="monitor", label="Monitor", at=[1, 0.9], size=[0.6, 0.2, 0.4], elevation=0.79),
            obj(id="lamp", type="box", label="Box", at=[1.3, 1.1], size=[0.2, 0.2, 0.2], elevation=0.72),
            obj(id="ok", type="plant", label="Plant", at=[0.6, 1], size=[0.2, 0.2, 0.3], elevation=0.75),
            obj(id="float", type="monitor", label="Screen", at=[3, 4], size=[0.6, 0.2, 0.4], elevation=1),
            obj(id="tv", type="tv", label="TV", at=[3, 0.1], size=[1, 0.1, 0.6], elevation=1.2),
        ]))
        self.assertEqual([x for x in w if "floats" in x or "sinks" in x or "nothing under" in x], [
            '"Monitor" floats 4 cm above "Desk"; to sit on it, set "elevation" to 0.75',
            '"Box" sinks 3 cm into "Desk"; to sit on it, set "elevation" to 0.75',
            '"Screen" is 1 m above the floor with nothing under it',
        ])

    def test_reach_warning(self):
        door = [{"id": "door", "kind": "door", "wall": "south", "from": 1.5, "to": 2.4}]
        across = obj(id="w", type="wardrobe", label="Wardrobe", at=[2, 2.5], size=[4, 0.6, 2])
        _, w = clean(base_scene(openings=door, objects=[across]))
        reach = [x for x in w if "can't be reached" in x]
        self.assertEqual(len(reach), 1, w)
        self.assertIn("about 6.5 m² of walkable floor", reach[0])
        # A chair across the way is fine (you push it aside), and so is a room without doors.
        _, w = clean(base_scene(openings=door, objects=[dict(across, type="chair")]))
        self.assertFalse([x for x in w if "reached" in x], w)
        _, w = clean(base_scene(objects=[across]))
        self.assertFalse([x for x in w if "reached" in x], w)
        # Something right inside the door.
        _, w = clean(base_scene(openings=door, objects=[obj(id="c", type="cabinet", label="Cabinet", at=[2, 4.6], size=[1.6, 0.8, 1])]))
        self.assertIn("you can't walk in from any door: something stands right inside it", w)

    def test_floor_area(self):
        room = {"width": 4, "length": 5, "height": 2.5}
        objs = [{"type": "wardrobe", "at": [0.5, 0.5], "size": [1, 1, 2], "rot": 0, "elevation": 0},
                {"type": "rug", "at": [2, 2], "size": [2, 2, 0.01], "rot": 0, "elevation": 0},
                {"type": "shelf", "at": [3, 3], "size": [1, 1, 0.3], "rot": 0, "elevation": 1.5}]
        self.assertEqual(twin.floor_area(room, objs), (20.0, 19.0))  # rug and wall shelf leave the floor free
        l_room = twin.clean_scene(l_scene())[0]["room"]
        self.assertEqual(twin.floor_area(l_room, [])[0], 17.0)

    def test_scale_warnings(self):
        scene = base_scene(
            openings=[{"id": "door", "kind": "door", "wall": "south", "from": 1, "to": 2.3, "top": 2.0}],
            objects=[obj(id="bed", type="bed", label="Bed", at=[2, 2], size=[1.4, 2.6, 0.5])])
        _, w = clean(scene)
        scale = [x for x in w if "most " in x]
        self.assertEqual(len(scale), 2, w)
        self.assertIn('"door" is 1.3 m wide; most doors are 0.6–1.05 m', scale[0])
        self.assertIn("about 53% too big", scale[0])
        self.assertIn('"Bed" is 2.6 m long; most beds are 1.85–2.3 m', scale[1])
        # A measured room is trusted.
        scene["confidence"] = {"room_size": "measured"}
        _, w = clean(scene)
        self.assertFalse([x for x in w if "most " in x])

    def test_facing_wall_warning(self):
        _, w = clean(base_scene(objects=[
            # Bookcase against the east wall (x 4) but turned to face east, into the wall.
            obj(id="shelf", type="shelf", label="Bookcase", at=[3.85, 1], size=[0.8, 0.3, 1.9], rot=90),
            obj(id="ok", type="wardrobe", label="Wardrobe", at=[0.3, 3], size=[1, 0.6, 2], rot=90),
            obj(id="plant", type="plant", label="Plant", at=[0.2, 0.2], size=[0.4, 0.4, 1], rot=180),
        ]))
        self.assertEqual([x for x in w if "faces straight" in x],
                         ['"Bookcase" faces straight into the east wall; if it stands against that wall, its "rot" should be 270'])

    def test_empty_scene_is_an_error(self):
        with self.assertRaises(twin.Fail):
            clean(base_scene())

    def test_wrong_version_is_an_error(self):
        with self.assertRaises(twin.Fail):
            clean(base_scene(version=2, objects=[obj()]))

    def test_top_level_fields(self):
        s, _ = clean({"objects": [obj()], "name": "n" * 100, "units": "cm",
                      "confidence": {"room_size": "guess", "notes": ["a"] * 15}, "source": {"x": 1}})
        self.assertEqual((s["version"], s["units"], len(s["name"])), (1, "m", 80))
        self.assertEqual(s["confidence"]["room_size"], "estimated")
        self.assertEqual(len(s["confidence"]["notes"]), 12)
        self.assertEqual(s["source"], {"x": 1})
        self.assertEqual(list(s), ["version", "name", "units", "room", "openings", "objects", "devices", "confidence", "source"])


# ---------------------------------------------------------------------------
# check / bundle / new on disk
# ---------------------------------------------------------------------------

class CheckOnDisk(TempSpaces):
    def test_clean_scene_not_rewritten(self):
        compact = json.dumps(json.loads(SAMPLE.read_text(encoding="utf-8")))  # same data, different layout
        path = self.write_scene("room", None, text=compact)
        code, out = run("check", "room")
        self.assertEqual(code, 0, out)
        self.assertEqual(path.read_text(encoding="utf-8"), compact)
        self.assertNotIn("tidied", out)

    def test_changed_scene_written_in_format(self):
        path = self.write_scene("room", base_scene(objects=[obj(rot=91)]))
        code, out = run("check", "room")
        self.assertEqual(code, 0, out)
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text, twin.scene_text(json.loads(text)))
        self.assertIn('\n  "version": 1,', text)
        self.assertIn("tidied", out)

    def test_report_line(self):
        self.write_scene("room", base_scene(objects=[obj(type="lava-lamp", label="Lava lamp")]))
        code, out = run("check", "room")
        self.assertTrue(out.startswith("OK  Test room · 4 × 5 m · 1 object · 0 doors/windows · room size estimated"), out)
        self.assertIn("warning: \"Lava lamp\": unknown type 'lava-lamp', drawn as a box", out)

    def test_missing_and_broken_files(self):
        code, out = run("check", "nothing-here")
        self.assertEqual(code, 1)
        self.write_scene("broken", None, text="{oops")
        code, out = run("check", "broken")
        self.assertEqual(code, 1)
        self.assertIn("isn't valid JSON", out)

    def test_error_exit_and_file_untouched(self):
        path = self.write_scene("empty", base_scene())
        before = path.read_text()
        code, out = run("check", "empty")
        self.assertEqual(code, 1)
        self.assertEqual(path.read_text(), before)


class NameTests(TempSpaces):
    def test_invalid_names(self):
        for bad in ("../x", "My Room", "", "-room", "a" * 41, "room/../../etc"):
            for cmd in ("new", "prepare", "check", "bundle"):
                code, out = run(cmd, bad)
                self.assertEqual(code, 1, (cmd, bad, out))
                self.assertIn("can't be used as a space name", out)
        self.assertEqual(list(self.spaces.iterdir()), [])
        self.assertFalse((Path(self.tmp) / "x").exists())


class FloorplanTests(TempSpaces):
    SVG = "{http://www.w3.org/2000/svg}"

    def plan(self, scene):
        import xml.etree.ElementTree as ET
        self.write_scene("room", scene)
        code, out = run("floorplan", "room")
        self.assertEqual(code, 0, out)
        text = (self.spaces / "room" / "floorplan.svg").read_text(encoding="utf-8")
        return text, ET.fromstring(text)

    def test_sample(self):
        sample = json.loads(SAMPLE.read_text())
        _, root = self.plan(sample)
        rects = [r for r in root.iter(self.SVG + "rect") if r.get("class") == "obj"]
        self.assertEqual(len(rects), sum(o["type"] != "ceiling-light" for o in sample["objects"]))

    def test_devices_get_markers_and_a_list(self):
        sample = json.loads(SAMPLE.read_text())
        text, root = self.plan(sample)
        marks = [c for c in root.iter(self.SVG + "circle") if c.get("class") == "dev"]
        self.assertEqual(len(marks), len(sample["devices"]))
        self.assertIn("Devices (pretend for now)", text)
        self.assertIn("Door sensor", "".join(root.itertext()))
        _, root = self.plan(base_scene(objects=[obj()]))
        self.assertFalse([c for c in root.iter(self.SVG + "circle") if c.get("class") == "dev"])

    def test_labels_are_escaped(self):
        nasty = '</svg><script>alert(1)</script> & "x"'
        text, root = self.plan(base_scene(name=nasty, objects=[obj(label=nasty)]))
        self.assertNotIn("<script>", text)
        self.assertIn("&lt;/svg&gt;", text)
        self.assertIn(nasty, "".join(root.itertext()))

    def test_outline_room(self):
        _, root = self.plan(l_scene())
        floor = list(root.iter(self.SVG + "polygon"))[1]
        self.assertEqual(len(floor.get("points").split()), 6)

    def test_broken_scene_fails(self):
        self.write_scene("room", None, text="{ not json")
        code, _ = run("floorplan", "room")
        self.assertEqual(code, 1)
        self.assertFalse((self.spaces / "room" / "floorplan.svg").exists())

    def test_bundle_writes_it_too(self):
        self.write_scene("room", json.loads(SAMPLE.read_text()))
        code, out = run("bundle", "room")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.spaces / "room" / "floorplan.svg").exists())


class DeviceRules(unittest.TestCase):
    def scene(self, devices):
        return base_scene(
            openings=[{"id": "window-1", "kind": "window", "wall": "north", "from": 1, "to": 2, "bottom": 0.9, "top": 2.2},
                      {"id": "door-1", "kind": "door", "wall": "south", "from": 1, "to": 1.9}],
            objects=[obj(id="lamp", type="floor-lamp", label="Lamp", at=[0.3, 0.3], size=[0.35, 0.35, 1.6])],
            devices=devices)

    def test_devices_from_furniture(self):
        types = ["ceiling-light", "floor-lamp", "lamp", "tv", "monitor", "radiator", "fan", "speaker", "desk", "plant"]
        objects = [obj(id=t, type=t, label=t.title(), at=[0.5 + 0.3 * i, 1 + 0.3 * i]) for i, t in enumerate(types)]
        cleaned, w = clean(base_scene(objects=objects))
        devs = cleaned["devices"]
        self.assertEqual([(d["id"], d["kind"], d["object"], d["label"]) for d in devs],
                         [("ceiling-light", "light", "ceiling-light", "Ceiling-Light"), ("floor-lamp", "light", "floor-lamp", "Floor-Lamp"),
                          ("lamp", "light", "lamp", "Lamp"), ("tv", "plug", "tv", "Tv"), ("monitor", "plug", "monitor", "Monitor"),
                          ("radiator", "thermostat", "radiator", "Radiator"), ("fan", "fan", "fan", "Fan"),
                          ("speaker", "speaker", "speaker", "Speaker"), ("plant-sensor", "sensor", "plant", "Plant")])
        self.assertEqual(devs[-2]["state"], {"playing": False, "volume": 30})
        self.assertEqual((devs[-1]["measures"], devs[-1]["state"]), ("soil", {"value": 60, "water_below": 30}))
        self.assertFalse([x for x in w if "device" in x.lower()])
        # Once written, it stays as it is; an explicit empty list stays empty.
        self.assertEqual(clean(cleaned)[0], cleaned)
        cleaned, w = clean(dict(base_scene(objects=objects), devices=[]))
        self.assertEqual(cleaned["devices"], [])
        cleaned, w = clean(base_scene(objects=[obj()]))
        self.assertEqual(cleaned["devices"], [])

    def test_plant_sensor_state(self):
        cleaned, w = clean(self.scene([{"kind": "sensor", "measures": "soil", "object": "lamp", "state": {"value": 140, "water_below": 2, "x": 1}},
                                       {"kind": "sensor", "measures": "soil", "at": [1, 1], "state": {"value": "wet"}}]))
        devs = cleaned["devices"]
        self.assertEqual(devs[0]["label"], "Plant sensor")
        self.assertEqual(devs[0]["state"], {"value": 100, "water_below": 5})
        self.assertEqual(devs[1]["state"], {"value": 60, "water_below": 30})
        self.assertEqual(devs[1]["elevation"], 0.3)

    def test_new_type_sizes(self):
        cleaned, _ = clean(base_scene(objects=[{"type": t} for t in ("lamp", "fan", "speaker")]))
        self.assertEqual([o["size"] for o in cleaned["objects"]], [[0.3, 0.3, 0.5], [0.4, 0.35, 1.1], [0.2, 0.2, 0.3]])

    def test_full_device_and_key_order(self):
        cleaned, w = clean(self.scene([{"id": "Desk Lamp", "kind": "light", "object": "lamp", "label": "Desk lamp",
                                        "state": {"on": False}, "at": [1, 1]}]))
        self.assertEqual(w, [])
        d = cleaned["devices"][0]
        self.assertEqual(list(d), ["id", "kind", "label", "object", "state"])
        self.assertEqual(d["id"], "desk-lamp")
        self.assertEqual(d["state"], {"on": False, "brightness": 100, "color": "#ffd9a0"})
        self.assertEqual(list(cleaned)[:7], ["version", "name", "units", "room", "openings", "objects", "devices"])

    def test_bad_devices(self):
        _, w = clean(self.scene({"kind": "light"}))
        self.assertIn("devices isn't a list, left out", w)
        cleaned, w = clean(self.scene([
            "nope",
            {"kind": "toaster", "label": "Toaster"},
            {"kind": "sensor"},
            {"kind": "sensor", "measures": "smell"},
            {"kind": "blinds", "opening": "door-1"},
            {"kind": "sensor", "measures": "contact"},
            {"kind": "blinds", "opening": "nowhere"},
        ]))
        self.assertEqual(cleaned["devices"], [])
        self.assertEqual(len(w), 7, w)
        self.assertIn('"Toaster": kind \'toaster\' isn\'t one of light, plug, blinds, thermostat, fan, lock, speaker, sensor, left out', w)
        self.assertIn('"Blinds": blinds belong on a window, not on \'door-1\', left out', w)

    def test_references_positions_and_defaults(self):
        cleaned, w = clean(self.scene([
            {"kind": "plug", "object": "ghost", "at": [9, 1]},
            {"kind": "sensor", "measures": "motion"},
            {"kind": "sensor", "measures": "contact", "opening": "door-1", "at": [1, 1], "elevation": 1},
            {"kind": "blinds", "opening": "window-1"},
            {"kind": "light", "label": "Light"},
            {"kind": "light", "label": "Light", "opening": "window-1"},
        ]))
        devs = cleaned["devices"]
        self.assertIn('"Smart plug": object \'ghost\' isn\'t in the room, removed', w)
        self.assertIn('"Smart plug": was outside the room, moved back in', w)
        self.assertEqual(devs[0]["at"], [4, 1])
        self.assertEqual(devs[0]["elevation"], 0.3)
        self.assertEqual(devs[1]["label"], "Motion sensor")
        self.assertEqual(devs[1]["elevation"], 2.2)
        self.assertEqual(devs[1]["at"], [2, 2.5])
        self.assertEqual(devs[2], {"id": "contact-sensor", "kind": "sensor", "measures": "contact",
                                   "label": "Contact sensor", "opening": "door-1", "state": {"open": False}})
        self.assertEqual(devs[3]["state"], {"open": 100})
        self.assertEqual([d["id"] for d in devs[4:]], ["light", "light-2"])
        self.assertEqual(devs[4]["elevation"], 2.3)
        self.assertNotIn("opening", devs[5])

    def test_states_clamped(self):
        cleaned, _ = clean(self.scene([
            {"kind": "light", "state": {"on": "yes", "brightness": 250, "color": "red", "flash": True}},
            {"kind": "thermostat", "state": {"target": 40, "current": 19.96}},
            {"kind": "sensor", "measures": "air", "state": {"value": 120.7}},
            {"kind": "sensor", "measures": "humidity", "state": {"value": 55.55}},
        ]))
        states = [d["state"] for d in cleaned["devices"]]
        self.assertEqual(states[0], {"on": True, "brightness": 100, "color": "#ffd9a0"})
        self.assertEqual(states[1], {"target": 30, "current": 20})
        self.assertEqual(states[2], {"value": 350})
        self.assertEqual(states[3], {"value": 55.5})

    def test_at_most_50(self):
        cleaned, w = clean(self.scene([{"kind": "plug", "at": [1, 1]} for _ in range(60)]))
        self.assertEqual(len(cleaned["devices"]), 50)
        self.assertIn("there were 60 devices, kept the first 50", w)

    def test_cleaned_is_stable(self):
        cleaned, _ = clean(self.scene([{"kind": "sensor", "measures": "temperature", "state": {"value": 21.25}}]))
        again, w = clean(copy.deepcopy(cleaned))
        self.assertEqual(again, cleaned)
        self.assertEqual(w, [])

    def test_fan_and_lock(self):
        out, w = clean(self.scene([{"kind": "fan", "at": [1, 1]}, {"kind": "lock", "opening": "door-1"},
                             {"kind": "lock", "label": "Window lock", "opening": "window-1"}, {"kind": "lock"}]))
        devs = out["devices"]
        self.assertEqual([d["kind"] for d in devs], ["fan", "lock"])
        self.assertEqual(devs[0]["state"], {"on": False, "speed": 2})
        self.assertEqual(devs[0]["elevation"], 2.3)
        self.assertEqual(devs[1]["state"], {"locked": True})
        self.assertIn('"Window lock": a lock belongs on a door, not on \'window-1\', left out', w)
        self.assertIn('"Smart lock": needs the door it belongs to ("opening"), left out', w)


class LibraryTests(TempSpaces):
    def test_bundle_puts_the_library_in_the_file(self):
        self.write_scene("room", json.loads(SAMPLE.read_text()))
        code, out = run("bundle", "room")
        self.assertEqual(code, 0, out)
        text = (self.spaces / "room" / "twin.html").read_text(encoding="utf-8")
        self.assertNotIn("__TWIN_LIBRARY__", text)
        modules = re.findall(r'<script type="module">(.*?)</script>', text, re.S)
        self.assertEqual(len(modules), len(twin.LIBRARY) + 1)  # the library files, then the viewer
        for code_text in modules[:-1]:
            self.assertIsNone(re.search(r"^\s*(import|export)\b", code_text, re.M))
            self.assertIn("window.__twinLib", code_text)
        self.assertIn("WebGLRenderer: ", modules[0])
        self.assertIn("OrbitControls: OrbitControls", modules[1])
        self.assertIn("const {", modules[1])

    def test_import_and_export_lists(self):
        src = "import {\n\tA,\n\tB as C\n} from 'three';\nconst x = A + C;\nexport { x as Y, A };\n"
        out = twin.library_module(src, "addons")
        self.assertIn("const {A, B: C} = window.__twinLib.three;", out)
        self.assertIn("Object.assign(window.__twinLib.addons, {Y: x, A: A});", out)

    def test_damaged_library(self):
        for bad in ["const a = 1;", "export {a}; export {b};", "var s = '</script>'; export {s};", "<!-- x --> export {x};"]:
            with self.assertRaises(twin.Fail):
                twin.library_module(bad, "three")
        empty = Path(self.tmp) / "vendor"
        empty.mkdir()
        self.write_scene("room", json.loads(SAMPLE.read_text()))
        with mock.patch.object(twin, "VENDOR", empty):
            code, out = run("bundle", "room")
        self.assertEqual(code, 1)
        self.assertIn("The 3D library in viewer/vendor/ is missing or damaged", out)

    def test_look_without_a_browser(self):
        self.write_scene("room", json.loads(SAMPLE.read_text()))
        with mock.patch.object(twin, "find_browser", return_value=None):
            code, out = run("look", "room")
        self.assertEqual(code, 1)
        self.assertIn("To take pictures I need Google Chrome", out)
        self.assertFalse((self.spaces / "room" / "look").exists())
        self.assertFalse((self.spaces / "room" / "twin.html").exists())


class BundleTests(TempSpaces):
    def html_scene(self, html_text):
        m = re.search(r'<script id="twin-scene" type="application/json">(.*?)</script>', html_text, re.S)
        return m.group(1)

    def test_bundle_inserts_scene(self):
        self.write_scene("room", json.loads(SAMPLE.read_text()))
        code, out = run("bundle", "room")
        self.assertEqual(code, 0, out)
        html_text = (self.spaces / "room" / "twin.html").read_text(encoding="utf-8")
        self.assertNotIn("__TWIN_SCENE__", html_text)
        self.assertNotIn("__TWIN_TITLE__", html_text)
        self.assertEqual(json.loads(self.html_scene(html_text)), json.loads(SAMPLE.read_text()))
        self.assertIn("'__TWIN_' + 'SCENE__'", html_text)  # the viewer's empty-template check survives
        self.assertIn("<title>Sample room Twin</title>", html_text)

    def test_script_breaking_text_round_trips(self):
        nasty = 'Shelf </script><script>alert(1)</script> <!-- <b>'
        self.write_scene("room", base_scene(name="Tom & Jerry <3", objects=[obj(label=nasty, notes=nasty)]))
        code, out = run("bundle", "room")
        self.assertEqual(code, 0, out)
        html_text = (self.spaces / "room" / "twin.html").read_text(encoding="utf-8")
        inside = self.html_scene(html_text)
        self.assertNotIn("</", inside)
        self.assertNotIn("<", inside)
        data = json.loads(inside)
        self.assertEqual(data["objects"][0]["label"], nasty[:60])
        self.assertEqual(data["objects"][0]["notes"], nasty)
        self.assertIn("<title>Tom &amp; Jerry &lt;3 Twin</title>", html_text)
        self.assertEqual(html_text.count('<script id="twin-scene"'), 1)

    def test_bundle_stops_on_errors(self):
        self.write_scene("room", base_scene())
        code, out = run("bundle", "room")
        self.assertEqual(code, 1)
        self.assertFalse((self.spaces / "room" / "twin.html").exists())

    def test_damaged_template(self):
        with self.assertRaises(twin.Fail):
            twin.render("<html>no markers</html>", base_scene(objects=[obj()]))
        tpl = (ROOT / "viewer" / "template.html").read_text(encoding="utf-8")
        with self.assertRaises(twin.Fail):
            twin.render(tpl + tpl, base_scene(objects=[obj()]))

    def test_template_has_exactly_one_of_each_marker(self):
        tpl = (ROOT / "viewer" / "template.html").read_text(encoding="utf-8")
        self.assertEqual(tpl.count("__TWIN_SCENE__"), 1)
        self.assertEqual(tpl.count("__TWIN_TITLE__"), 1)


class NewTests(TempSpaces):
    def test_new_creates_folders_and_notes(self):
        code, out = run("new", "my-room")
        self.assertEqual(code, 0)
        d = self.spaces / "my-room"
        self.assertTrue((d / "photos").is_dir())
        self.assertTrue((d / "plan").is_dir())
        self.assertEqual((d / "notes.txt").read_text(encoding="utf-8"), twin.NOTES_TEMPLATE)
        self.assertIn(str(d / "photos"), out)

    def test_new_does_not_overwrite(self):
        run("new", "my-room")
        notes = self.spaces / "my-room" / "notes.txt"
        notes.write_text("The room is 3 m wide.\n", encoding="utf-8")
        code, out = run("new", "my-room")
        self.assertEqual(code, 0)
        self.assertIn("already exists", out)
        self.assertEqual(notes.read_text(encoding="utf-8"), "The room is 3 m wide.\n")


# ---------------------------------------------------------------------------
# prepare
# ---------------------------------------------------------------------------

class PrepareTests(TempSpaces):
    def setUp(self):
        super().setUp()
        run("new", "room")
        self.photos = self.spaces / "room" / "photos"
        self.plan = self.spaces / "room" / "plan"
        self.work = self.spaces / "room" / "work"

    def test_no_photos(self):
        code, out = run("prepare", "room")
        self.assertEqual(code, 1)
        self.assertIn("No photos in", out)

    def test_too_many_photos(self):
        for i in range(21):
            (self.photos / f"p{i:02}.jpg").write_bytes(b"")
        code, out = run("prepare", "room")
        self.assertEqual(code, 1)
        self.assertIn("20 clearest", out)

    def test_too_many_plan_files(self):
        make_png(self.photos / "a.png", 8, 8)
        for i in range(6):
            (self.plan / f"plan{i}.pdf").write_bytes(b"%PDF-1.4")
        code, out = run("prepare", "room")
        self.assertEqual(code, 1)
        self.assertIn("at most 5", out)

    def test_plan_files_do_not_count_towards_photos(self):
        for i in range(20):
            make_png(self.photos / f"p{i:02}.png", 8, 6)
        (self.plan / "flat.pdf").write_bytes(b"%PDF-1.4")
        make_png(self.plan / "drawing.png", 10, 8)
        code, out = run("prepare", "room")
        self.assertEqual(code, 0, out)
        self.assertIn("Prepared 20 photos", out)
        self.assertIn("Floor plan:", out)
        self.assertIn("spaces/room/plan/flat.pdf", out.replace("\\", "/"))
        self.assertFalse((self.work / "plan" / "flat.pdf").exists())  # PDFs are listed, not copied
        self.assertEqual(len(list((self.work / "plan").iterdir())), 1)

    def test_originals_untouched_and_lines_listed(self):
        make_png(self.photos / "IMG_1.png", 12, 8)
        before = (self.photos / "IMG_1.png").read_bytes()
        code, out = run("prepare", "room")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.photos / "IMG_1.png").read_bytes(), before)
        listed = [line for line in out.splitlines() if "/work/" in line.replace("\\", "/")]
        self.assertEqual(len(listed), 1)
        shown = Path(listed[0])
        self.assertTrue(shown.exists() if shown.is_absolute() else (twin.ROOT / shown).exists())

    def test_without_sips_copies_and_asks_for_jpg(self):
        make_png(self.photos / "a.png", 8, 8)
        (self.photos / "b.HEIC").write_bytes(b"heic")
        with mock.patch.object(twin, "have_sips", return_value=False):
            code, out = run("prepare", "room")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.work / "a.png").exists())
        self.assertIn("b.HEIC: please export this photo as JPG", out)

    def test_without_sips_only_heic_fails(self):
        (self.photos / "b.heic").write_bytes(b"heic")
        with mock.patch.object(twin, "have_sips", return_value=False):
            code, out = run("prepare", "room")
        self.assertEqual(code, 1)

    @unittest.skipUnless(HAVE_SIPS, "needs macOS sips")
    def test_rotated_photo_comes_out_upright(self):
        # Pixels are 40 wide × 20 high, left half red; the tag says "turn 90° clockwise to view".
        make_rotated_jpeg(self.photos / "phone.jpg", 40, 20, 6)
        code, out = run("prepare", "room")
        self.assertEqual(code, 0, out)
        result = self.work / "phone.jpg"
        w, h, pixel = bmp_pixel_rows(result, self.tmp)
        self.assertEqual((w, h), (20, 40))
        r, g, b = pixel(10, 5)    # top: the old left half (red)
        self.assertGreater(r, 150); self.assertLess(b, 100)
        r, g, b = pixel(10, 35)   # bottom: the old right half (blue)
        self.assertGreater(b, 150); self.assertLess(r, 100)
        self.assertIn(twin.jpeg_orientation(result.read_bytes())[0], (1,))

    @unittest.skipUnless(HAVE_SIPS, "needs macOS sips")
    def test_large_photo_resized_and_plan_kept_larger(self):
        make_png(self.photos / "big.png", 2000, 1000)
        make_png(self.photos / "small.png", 300, 200)
        make_png(self.plan / "plan.png", 3000, 1500)
        code, out = run("prepare", "room")
        self.assertEqual(code, 0, out)
        self.assertEqual(twin.pixel_size(self.work / "big.jpg"), (1568, 784))
        self.assertEqual(twin.pixel_size(self.work / "small.jpg"), (300, 200))  # never enlarged
        self.assertEqual(twin.pixel_size(self.work / "plan" / "plan.jpg"), (2576, 1288))

    @unittest.skipUnless(HAVE_SIPS, "needs macOS sips")
    def test_same_base_name_kept_apart_and_old_copies_cleared(self):
        make_png(self.photos / "IMG_1.png", 8, 8)
        make_rotated_jpeg(self.photos / "IMG_1.jpeg", 8, 8, 1)  # same base name, other format
        self.work.mkdir(exist_ok=True)
        (self.work / "stale.jpg").write_bytes(b"old")
        code, out = run("prepare", "room")
        self.assertEqual(code, 0, out)
        self.assertFalse((self.work / "stale.jpg").exists())
        names = sorted(p.name for p in self.work.iterdir() if p.is_file())
        self.assertEqual(names, ["IMG_1-2.jpg", "IMG_1.jpg"])


class OrientationParser(unittest.TestCase):
    def test_no_exif(self):
        self.assertEqual(twin.jpeg_orientation(b"\xff\xd8\xff\xd9"), (1, None))
        self.assertEqual(twin.jpeg_orientation(b"not a jpeg"), (1, None))

# ---------------------------------------------------------------------------
# the Playground (SPEC §4)
# ---------------------------------------------------------------------------

class WallColour(unittest.TestCase):
    def test_wall_colour_kept_and_bad_one_dropped(self):
        s, w = clean(base_scene(room={"width": 4, "length": 5, "height": 2.6, "wall": "#ABCDEF"}, objects=[obj()]))
        self.assertEqual(s["room"]["wall"], "#abcdef")
        self.assertEqual(list(s["room"]), ["width", "length", "height", "wall"])
        s, w = clean(base_scene(room={"width": 4, "length": 5, "height": 2.6, "wall": "white"}, objects=[obj()]))
        self.assertNotIn("wall", s["room"])
        self.assertTrue(any("wall colour" in x for x in w))


class PlaygroundTests(TempSpaces):
    def room(self):
        return base_scene(
            openings=[{"id": "door-1", "kind": "door", "wall": "south", "from": 1, "to": 1.9}],
            objects=[obj(id="desk", type="desk", label="Desk", at=[1, 0.35], size=[1.4, 0.7, 0.75]),
                     obj(id="box", label="Box", at=[3, 3]),
                     obj(id="tv", type="tv", label="TV", at=[3.4, 0.05], size=[1, 0.1, 0.6], elevation=1)],
            devices=[{"id": "tv", "kind": "plug", "label": "TV", "object": "tv"}])

    def setUp(self):
        super().setUp()
        self.write_scene("room", self.room())
        self.dir = self.spaces / "room"

    def load(self, f):
        return json.loads((self.dir / f).read_text(encoding="utf-8"))

    def edit_play(self, change):
        play = self.load("playground.json")
        change(play)
        (self.dir / "playground.json").write_text(json.dumps(play), encoding="utf-8")

    def test_playground_made_and_reset(self):
        code, out = run("playground", "room")
        self.assertEqual(code, 0, out)
        self.assertIn("Playground made from My room.", out)
        self.assertEqual(self.load("playground.json"), self.load("scene.json"))
        self.assertIn('"__TWIN_PLAYGROUND__"' if False else '<script id="twin-playground" type="application/json">{',
                      (self.dir / "twin.html").read_text(encoding="utf-8"))
        self.edit_play(lambda p: p["objects"].pop())
        code, out = run("playground", "room")
        self.assertIn("exists already", out)
        self.assertNotEqual(self.load("playground.json"), self.load("scene.json"))
        code, out = run("playground", "room", "--reset")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.load("playground.json"), self.load("scene.json"))
        self.assertEqual(run("playground", "room", "--other")[0], 1)

    def test_bundle_without_playground_writes_null(self):
        code, out = run("bundle", "room")
        self.assertEqual(code, 0, out)
        self.assertIn('<script id="twin-playground" type="application/json">null</script>',
                      (self.dir / "twin.html").read_text(encoding="utf-8"))

    def test_changes(self):
        run("playground", "room")
        code, out = run("changes", "room")
        self.assertIn("The Playground is the same as My room.", out)
        def change(p):
            p["room"]["width"] = 4.5
            p["objects"][0]["at"] = [1.5, 0.35]
            p["objects"][0]["rot"] = 90
            p["objects"] = [o for o in p["objects"] if o["id"] != "box"]
            p["objects"].append(obj(id="sofa", type="sofa", label="Sofa", at=[2, 4], size=[2, 0.9, 0.85]))
            p["devices"][0]["state"] = {"on": False}  # using a device isn't a change
            p["devices"].append({"id": "sofa-lamp", "kind": "light", "label": "Lamp", "at": [2, 3]})
            p["openings"][0]["hinge"] = "left"
        self.edit_play(change)
        code, out = run("changes", "room")
        self.assertEqual(code, 0, out)
        lines = [l.strip() for l in out.splitlines() if l.startswith("  ")]
        self.assertEqual(lines, ["room  Changed: the room (size)", "opening:door-1  Changed: Door door-1 (hinge)",
                                 "desk  Changed: Desk (moved, turned)", "sofa  Added: Sofa", "box  Removed: Box",
                                 "device:sofa-lamp  Added: Lamp (light)"])

    def test_accept_one_and_all(self):
        run("playground", "room")
        def change(p):
            p["objects"][0]["at"] = [1.5, 0.35]
            p["objects"] = [o for o in p["objects"] if o["id"] != "box"]
        self.edit_play(change)
        code, out = run("accept", "room", "desk")
        self.assertEqual(code, 0, out)
        self.assertIn("Kept in your room: Desk (moved)", out)
        self.assertIn("1 change left in the Playground.", out)
        mine = self.load("scene.json")
        self.assertEqual(mine["objects"][0]["at"], [1.5, 0.35])
        self.assertTrue(any(o["id"] == "box" for o in mine["objects"]))
        code, out = run("accept", "room", "all")
        self.assertEqual(code, 0, out)
        self.assertIn("same now", out)
        self.assertEqual(self.load("scene.json"), self.load("playground.json"))

    def test_accept_unknown_writes_nothing(self):
        run("playground", "room")
        before = (self.dir / "scene.json").read_text(encoding="utf-8")
        code, out = run("accept", "room", "nothing-here")
        self.assertEqual(code, 1)
        self.assertIn("Not a change: nothing-here", out)
        self.assertEqual((self.dir / "scene.json").read_text(encoding="utf-8"), before)
        self.assertEqual(run("accept", "room")[0], 1)

    def test_accept_device_brings_its_furniture(self):
        run("playground", "room")
        def change(p):
            p["objects"].append(obj(id="lamp", type="floor-lamp", label="Reading lamp", at=[3.6, 4.5], size=[0.35, 0.35, 1.6]))
            p["devices"].append({"id": "lamp", "kind": "light", "label": "Reading lamp", "object": "lamp"})
        self.edit_play(change)
        code, out = run("accept", "room", "device:lamp")
        self.assertEqual(code, 0, out)
        self.assertIn("also kept, because Reading lamp (light) is on it: Reading lamp", out)
        mine = self.load("scene.json")
        self.assertTrue(any(o["id"] == "lamp" for o in mine["objects"]))
        self.assertEqual(mine["devices"][-1]["object"], "lamp")

    def test_removing_furniture_removes_its_devices(self):
        run("playground", "room")
        self.edit_play(lambda p: p.update(objects=[o for o in p["objects"] if o["id"] != "tv"]))
        code, out = run("accept", "room", "tv")
        self.assertEqual(code, 0, out)
        self.assertIn("also removed from your room: TV (smart plug)", out)
        self.assertEqual(self.load("scene.json")["devices"], [])

    def edits_file(self, edits, keep=(), raw=None):
        f = self.dir / "edits.txt"
        block = raw if raw is not None else json.dumps({"twinspace": "edits", "version": 1, "scene": "Test room",
                                                        "edits": edits, "keep": list(keep)})
        f.write_text("Here are changes from my twin's Playground.\n<twinspace-edits>" + block + "</twinspace-edits>\n",
                     encoding="utf-8")
        return str(f)

    def test_edits_apply_and_keep(self):
        desk = obj(id="desk", type="desk", label="Desk", at=[2, 0.35], size=[1.4, 0.7, 0.75])
        sofa = obj(id="sofa", type="sofa", label="Sofa", at=[2, 4], size=[2, 0.9, 0.85])
        ghost = obj(id="ghost", label="Ghost", at=[1, 1])
        f = self.edits_file([{"op": "set", "item": "object", "value": desk},
                             {"op": "set", "item": "object", "added": True, "value": sofa},
                             {"op": "set", "item": "object", "value": ghost},
                             {"op": "remove", "item": "object", "id": "box"},
                             {"op": "jump", "item": "object"}], keep=["sofa", "gone"])
        code, out = run("edits", "room", f)
        self.assertEqual(code, 0, out)
        self.assertIn("Playground made from My room.", out)
        self.assertIn('Skipped an edit for "Ghost": it isn\'t in the Playground any more.', out)
        self.assertIn("Skipped an edit I don't understand.", out)
        self.assertIn("3 edits put into the Playground.", out)
        self.assertIn("Skipped keeping gone", out)
        self.assertIn("Kept in your room: Sofa (added)", out)
        mine, play = self.load("scene.json"), self.load("playground.json")
        self.assertTrue(any(o["id"] == "sofa" for o in mine["objects"]))
        self.assertEqual(next(o for o in mine["objects"] if o["id"] == "desk")["at"], [1, 0.35])
        self.assertEqual(next(o for o in play["objects"] if o["id"] == "desk")["at"], [2, 0.35])
        self.assertFalse(any(o["id"] == "box" for o in play["objects"]))
        self.assertTrue(any(o["id"] == "box" for o in mine["objects"]))

    def test_edits_room_and_openings(self):
        room = dict(self.room()["room"], wall="#dde4ea", width=4.5)
        window = {"id": "window-9", "kind": "window", "wall": "north", "from": 1, "to": 2.2}
        f = self.edits_file([{"op": "set", "item": "room", "value": room},
                             {"op": "set", "item": "opening", "added": True, "value": window},
                             {"op": "set", "item": "device", "added": True,
                              "value": {"id": "blinds", "kind": "blinds", "label": "Blinds", "opening": "window-9"}},
                             {"op": "remove", "item": "opening", "id": "door-1"},
                             {"op": "set", "item": "room", "value": "nope"}], keep=["room"])
        code, out = run("edits", "room", f)
        self.assertEqual(code, 0, out)
        self.assertIn("4 edits put into the Playground.", out)
        self.assertIn("Skipped an edit I don't understand.", out)
        self.assertIn("Kept in your room: the room (size, wall colour)", out)
        mine, play = self.load("scene.json"), self.load("playground.json")
        self.assertEqual((mine["room"]["wall"], mine["room"]["width"]), ("#dde4ea", 4.5))
        self.assertEqual([o["id"] for o in play["openings"]], ["window-9"])
        self.assertEqual([o["id"] for o in mine["openings"]], ["door-1"])
        self.assertEqual([d["id"] for d in play["devices"]], ["tv", "blinds"])
        code, out = run("changes", "room")
        self.assertIn("opening:window-9  Added: Window window-9", out)
        self.assertIn("opening:door-1  Removed: Door door-1", out)

    def test_removing_an_opening_by_edit_removes_its_devices(self):
        run("playground", "room")
        self.edit_play(lambda p: p["devices"].append({"id": "lock", "kind": "lock", "label": "Lock", "opening": "door-1"}))
        f = self.edits_file([{"op": "remove", "item": "opening", "id": "door-1"}])
        code, out = run("edits", "room", f)
        self.assertEqual(code, 0, out)
        self.assertNotIn("warning", out)
        self.assertEqual([d["id"] for d in self.load("playground.json")["devices"]], ["tv"])

    def test_edits_nothing_ticked(self):
        f = self.edits_file([{"op": "remove", "item": "object", "id": "box"}])
        code, out = run("edits", "room", f)
        self.assertEqual(code, 0, out)
        self.assertIn("Nothing was ticked, so My room stays as it is.", out)

    def test_edits_without_block_fail(self):
        f = self.dir / "edits.txt"
        f.write_text("hello", encoding="utf-8")
        code, out = run("edits", "room", str(f))
        self.assertEqual(code, 1)
        self.assertIn("Copy changes", out)
        code, out = run("edits", "room", self.edits_file([], raw="{broken"))
        self.assertEqual(code, 1)
        self.assertEqual(run("edits", "room")[0], 1)

    def test_check_cleans_playground(self):
        run("playground", "room")
        self.edit_play(lambda p: p["objects"].append({"type": "lava-lamp", "label": "Lava"}))
        code, out = run("check", "room")
        self.assertEqual(code, 0, out)
        self.assertIn("playground: warning:", out)
        self.assertEqual(self.load("playground.json")["objects"][-1]["type"], "other")
        self.edit_play(lambda p: p.update(objects=[], openings=[]))
        code, out = run("check", "room")
        self.assertEqual(code, 1)
        self.assertIn("playground.json:", out)

    def test_extra_arguments_refused(self):
        self.assertEqual(run("check", "room", "x")[0], 1)


if __name__ == "__main__":
    unittest.main()


# ---------------------------------------------------------------------------
# scan: a phone's 3D scan (SPEC §4 scan)
# ---------------------------------------------------------------------------

def fake_scan(W=3.5, L=4.2, H=2.5, turn=20, off=(5, -3), step=0.06, z_up=False, scale=1.0, ceiling=True):
    """An OBJ like a LiDAR scan: floor, walls, ceiling, a bed and a wardrobe, turned and moved, slightly noisy."""
    rnd = random.Random(1)
    pts = []
    def rng(a, b):
        n = max(1, int((b - a) / step))
        return [a + (b - a) * i / n for i in range(n + 1)]
    def box(x0, x1, y0, y1, z0, z1):
        for x in rng(x0, x1):
            pts.extend((x, y1, z) for z in rng(z0, z1))
            for y in rng(y0, y1):
                pts.extend(((x, y, z0), (x, y, z1)))
        for z in rng(z0, z1):
            for y in rng(y0, y1):
                pts.extend(((x0, y, z), (x1, y, z)))
    for x in rng(0, W):
        for z in rng(0, L):
            pts.append((x, 0, z))
            if ceiling:
                pts.append((x, H, z))
    for y in rng(0, H):
        for x in rng(0, W):
            pts.extend(((x, y, 0), (x, y, L)))
        for z in rng(0, L):
            pts.extend(((0, y, z), (W, y, z)))
    box(W - 1.65, W - 0.05, 0, 0.5, L - 2.1, L - 0.05)
    box(0.05, 0.65, 0, 2.0, 0.3, 1.5)
    a = math.radians(turn)
    c, s = math.cos(a), math.sin(a)
    lines = ["# fake scan", "mtllib room.mtl"]
    for x, y, z in pts:
        x, z = x * c - z * s + off[0], x * s + z * c + off[1]
        x, y, z = [(v + rnd.uniform(-0.005, 0.005)) * scale for v in (x, y, z)]
        lines.append(f"v {x:.4f} {-z:.4f} {y:.4f}" if z_up else f"v {x:.4f} {y:.4f} {z:.4f}")
    lines += ["vt 0 0", "vn 0 1 0", "f 1/1/1 2/1/1 3/1/1"]
    return "\n".join(lines) + "\n"


class TidyTests(TempSpaces):
    """prepare first moves misplaced photos, plans and scans into the right folders (SPEC §4 prepare, step 0)."""

    def setUp(self):
        super().setUp()
        run("new", "room")
        self.space = self.spaces / "room"

    def names(self, folder):
        return sorted(p.name for p in (self.space / folder).iterdir() if p.is_file())

    def test_everything_dropped_in_the_room_folder(self):
        make_png(self.space / "IMG_1.png", 8, 6)
        make_png(self.space / "IMG_2.png", 8, 6)
        make_png(self.space / "Grundriss Wohnung.png", 8, 6)
        (self.space / "contract plan.pdf").write_bytes(b"%PDF-1.4")
        (self.space / "room.obj").write_text("v 0 0 0\n")
        code, out = run("prepare", "room")
        self.assertEqual(code, 0, out)
        self.assertIn("Moved 2 photos into photos: IMG_1.png, IMG_2.png", out)
        self.assertIn("Moved 2 floor plan files into plan:", out)
        self.assertIn("Moved 1 scan file into scan: room.obj", out)
        self.assertEqual(self.names("photos"), ["IMG_1.png", "IMG_2.png"])
        self.assertEqual(self.names("plan"), ["Grundriss Wohnung.png", "contract plan.pdf"])
        self.assertEqual(self.names("scan"), ["room.obj"])
        self.assertIn("Prepared 2 photos", out)
        # The room folder's own files stay.
        self.assertTrue((self.space / "notes.txt").exists())

    def test_subfolders_and_wrong_folders(self):
        (self.space / "photos" / "From phone").mkdir()
        make_png(self.space / "photos" / "From phone" / "a.png", 8, 6)
        make_png(self.space / "photos" / "b.png", 8, 6)
        (self.space / "photos" / "flat.pdf").write_bytes(b"%PDF-1.4")
        (self.space / "photos" / "scan.obj").write_text("v 0 0 0\n")
        make_png(self.space / "scan" / "IMG_3.png", 8, 6)  # a photo put in the scan folder
        (self.space / "Fotos").mkdir()
        make_png(self.space / "Fotos" / "c.png", 8, 6)
        run("prepare", "room")
        self.assertEqual(self.names("photos"), ["IMG_3.png", "a.png", "b.png", "c.png"])
        self.assertEqual(self.names("plan"), ["flat.pdf"])
        self.assertEqual(self.names("scan"), ["scan.obj"])

    def test_scan_textures_stay_with_the_scan(self):
        (self.space / "Scan 3").mkdir()
        (self.space / "Scan 3" / "textured_output.obj").write_text("v 0 0 0\nmtllib textured_output.mtl\n")
        (self.space / "Scan 3" / "textured_output.mtl").write_text("newmtl a\nmap_Kd textured_output.jpg\n")
        make_png(self.space / "Scan 3" / "textured_output.jpg", 8, 6)
        make_png(self.space / "photos" / "p.png", 8, 6)
        run("prepare", "room")
        self.assertEqual(self.names("photos"), ["p.png"])
        self.assertEqual(self.names("scan"), ["textured_output.jpg", "textured_output.mtl", "textured_output.obj"])

    def test_scan_zip_is_unpacked(self):
        import zipfile
        with zipfile.ZipFile(self.space / "Room scan.zip", "w") as z:
            z.writestr("export/textured_output.obj", "v 0 0 0\n")
            z.writestr("export/textured_output.jpg", "x")
        with zipfile.ZipFile(self.space / "holiday.zip", "w") as z:
            z.writestr("a.txt", "x")
        make_png(self.space / "photos" / "p.png", 8, 6)
        code, out = run("prepare", "room")
        self.assertIn("Unpacked the 3D scan from Room scan.zip: Room scan.obj", out)
        self.assertEqual(self.names("scan"), ["Room scan.obj", "Room scan.zip"])
        self.assertEqual((self.space / "scan" / "Room scan.obj").read_text(), "v 0 0 0\n")
        self.assertTrue((self.space / "holiday.zip").exists())  # not a scan: left alone

    def test_same_name_and_videos(self):
        make_png(self.space / "photos" / "a.png", 8, 6)
        make_png(self.space / "a.png", 8, 6)          # the same file again: left where it is
        (self.space / "Fotos").mkdir()
        make_png(self.space / "Fotos" / "a.png", 9, 6)  # a different picture with the same name: renamed
        (self.space / "tour.MOV").write_bytes(b"x")
        code, out = run("prepare", "room")
        self.assertEqual(self.names("photos"), ["a (2).png", "a.png"])
        self.assertTrue((self.space / "a.png").exists())
        self.assertTrue((self.space / "tour.MOV").exists())
        self.assertIn("videos can't be used, only photos: tour.MOV", out)

    def test_tidy_folder_stays_untouched(self):
        make_png(self.space / "photos" / "a.png", 8, 6)
        make_png(self.space / "plan" / "plan.png", 8, 6)
        code, out = run("prepare", "room")
        self.assertNotIn("Moved", out)
        self.assertNotIn("Unpacked", out)


class ScanTests(TempSpaces):
    def setUp(self):
        super().setUp()
        run("new", "room")
        self.space = self.spaces / "room"
        self.scan = self.space / "scan"

    def measured(self, out):
        m = re.search(r"Measured: ([\d.]+) × ([\d.]+) m", out)
        self.assertIsNotNone(m, out)
        return sorted((float(m.group(1)), float(m.group(2))))

    def check_png(self):
        data = (self.space / "work" / "scan" / "top.png").read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        w, h = struct.unpack(">II", data[16:24])
        return w, h

    def test_new_makes_the_scan_folder(self):
        self.assertTrue(self.scan.is_dir())

    def test_turned_room_is_measured_straight(self):
        for turn in (20, 37, 0):
            with self.subTest(turn=turn):
                (self.scan / "room.obj").write_text(fake_scan(turn=turn))
                code, out = run("scan", "room")
                self.assertEqual(code, 0, out)
                w, l = self.measured(out)
                self.assertAlmostEqual(w, 3.5, delta=0.04)
                self.assertAlmostEqual(l, 4.2, delta=0.04)
                self.assertIn("Ceiling: 2.5", out)
                self.assertIn("darker = higher", out)
                self.assertNotIn("warning", out)
                pw, ph = self.check_png()
                self.assertTrue(350 < pw < 500 and 350 < ph < 520, (pw, ph))  # 1 px per cm, plus a margin

    def test_z_up(self):
        (self.scan / "room.obj").write_text(fake_scan(z_up=True))
        code, out = run("scan", "room")
        self.assertEqual(code, 0, out)
        self.assertEqual([round(v, 1) for v in self.measured(out)], [3.5, 4.2])
        self.assertIn("Ceiling: 2.5", out)

    def test_no_ceiling(self):
        (self.scan / "room.obj").write_text(fake_scan(ceiling=False))
        code, out = run("scan", "room")
        self.assertEqual(code, 0, out)
        self.assertIn("Ceiling: not in the scan (the highest point is 2.5", out)

    def test_not_in_metres(self):
        (self.scan / "room.obj").write_text(fake_scan(scale=0.1, step=0.08))
        code, out = run("scan", "room")
        self.assertEqual(code, 0, out)
        self.assertEqual([round(v, 2) for v in self.measured(out)], [0.35, 0.42])
        self.assertIn("may not be in metres", out)

    def test_other_formats_and_nothing(self):
        code, out = run("scan", "room")
        self.assertEqual(code, 1)
        self.assertIn("No 3D scan in", out)
        (self.scan / "room.usdz").write_bytes(b"PK")
        code, out = run("scan", "room")
        self.assertEqual(code, 1)
        self.assertIn("room.usdz can't be read here", out)
        self.assertIn("export the scan as OBJ", out)

    def test_too_few_points(self):
        (self.scan / "room.obj").write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\n")
        code, out = run("scan", "room")
        self.assertEqual(code, 1)
        self.assertIn("almost no points", out)

    def test_prepare_includes_the_scan(self):
        make_png(self.space / "photos" / "a.png", 8, 8)
        (self.scan / "room.obj").write_text(fake_scan())
        code, out = run("prepare", "room")
        self.assertEqual(code, 0, out)
        self.assertIn("3D scan:", out)
        self.assertIn("Measured:", out)
        self.check_png()

    def test_prepare_still_works_with_an_unreadable_scan(self):
        make_png(self.space / "photos" / "a.png", 8, 8)
        (self.scan / "room.usdz").write_bytes(b"PK")
        code, out = run("prepare", "room")
        self.assertEqual(code, 0, out)
        self.assertIn("warning: room.usdz can't be read here", out)
        self.assertIn("The photos still work without it.", out)

    def test_prepare_without_a_scan_says_nothing(self):
        make_png(self.space / "photos" / "a.png", 8, 8)
        code, out = run("prepare", "room")
        self.assertEqual(code, 0, out)
        self.assertNotIn("scan", out.lower())

    def test_big_scans_are_thinned_at_random(self):
        # The fake lists floor and ceiling points in turn: taking every 2nd point would lose the ceiling.
        (self.scan / "room.obj").write_text(fake_scan(turn=33))
        with mock.patch.object(twin, "SCAN_MAX_POINTS", 4000):
            code, out = run("scan", "room")
        self.assertEqual(code, 0, out)
        w, l = self.measured(out)
        self.assertAlmostEqual(w, 3.5, delta=0.06)
        self.assertAlmostEqual(l, 4.2, delta=0.06)
        self.assertIn("Ceiling: 2.5", out)
