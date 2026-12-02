"""Viewer smoke test: open bundled twins of unusual rooms in headless Chrome and fail on any JavaScript error.

Optional, because it needs Google Chrome and takes about half a minute. No internet needed: the library is in the file.
Run it with:  TWIN_VIEWER_TESTS=1 python3 -m unittest tests.test_viewer
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import twin  # noqa: E402

CHROME_PATHS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
    shutil.which("chromium-browser") or "",
]
CHROME = next((p for p in CHROME_PATHS if p and Path(p).exists()), None)
ENABLED = os.environ.get("TWIN_VIEWER_TESTS") == "1" and CHROME is not None

# Runs inside the page: collect errors, press every button, select every object, then write a report.
PROBE = """<script>
window.__errors = [];
addEventListener('error', (e) => __errors.push(String(e.message || e)));
addEventListener('unhandledrejection', (e) => __errors.push('promise: ' + String(e.reason)));
setTimeout(() => {
  try {
    for (const id of ['plan', 'sizes', 'inside', 'plan', 'reset', 'sizes', 'inside', 'reset']) document.getElementById(id).click();
    document.querySelectorAll('#object-list button').forEach((b) => { b.click(); b.click(); });
    const first = document.querySelector('#object-list button');
    if (first) {
      first.click();
      dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
      if (first.classList.contains('active')) __errors.push('Escape did not clear the selection');
    }
  } catch (e) { __errors.push('probe: ' + e.message); }
  const pre = document.createElement('pre');
  pre.id = 'twin-test';
  pre.textContent = JSON.stringify({ ready: !!window.__twinReady, errors: __errors,
    selected: document.querySelector('#selected') ? document.querySelector('#selected').textContent.length : -1,
    room: document.querySelector('#room-info').textContent });
  document.body.appendChild(pre);
}, 4000);
</script>"""


def obj(**kw):
    base = {"type": "box", "at": [1, 1], "size": [0.5, 0.5, 0.5], "rot": 0, "elevation": 0}
    base.update(kw)
    return base


def scenes():
    sample = json.loads((twin.SPACES / "example-room" / "scene.json").read_text())
    every_type = [obj(id=t, type=t, label=t, at=[0.6 + (i % 6) * 1.1, 0.8 + (i // 6) * 1.4], size=list(twin.TYPES[t]))
                  for i, t in enumerate(twin.TYPES)]
    many = [obj(id=f"b{i}", label=f"Box {i}", at=[0.3 + (i % 20) * 0.45, 0.3 + (i // 20) * 0.45], size=[0.3, 0.3, 0.3])
            for i in range(200)]
    return {
        "sample": sample,
        "every type": {"name": "Every type", "room": {"width": 7, "length": 6, "height": 2.6}, "objects": every_type,
                       "openings": [{"kind": "door", "wall": "south", "from": 1, "to": 1.9, "hinge": "left"}]},
        "no openings": {"name": "Closed", "room": {"width": 3, "length": 3}, "objects": [obj()]},
        "only openings": {"name": "Empty", "room": {"width": 3, "length": 3},
                          "openings": [{"kind": "window", "wall": "north", "from": 1, "to": 2}]},
        "tiny": {"name": "Cupboard", "room": {"width": 1, "length": 1, "height": 2}, "objects": [obj(at=[0.5, 0.5])]},
        "huge": {"name": "Hall", "room": {"width": 40, "length": 50, "height": 8}, "objects": [obj(at=[20, 25])],
                 "openings": [{"kind": "door", "wall": "west", "from": 10, "to": 12, "hinge": "right"}]},
        "many objects": {"name": "Storage", "room": {"width": 9.5, "length": 5}, "objects": many},
        "L-shape": {"name": "L", "room": {"width": 4, "length": 5, "height": 2.5,
                                         "outline": [[0, 0], [4, 0], [4, 3], [2.5, 3], [2.5, 5], [0, 5]]},
                    "openings": [{"kind": "window", "wall": 2, "from": 3, "to": 3.8, "depth": 0.4},
                                 {"kind": "door", "wall": 3, "from": 3.5, "to": 4.4, "hinge": "left"}],
                    "objects": [obj(at=[1, 1])]},
        "U-shape and niche": {"name": "U", "room": {"width": 6, "length": 5, "height": 2.5, "outline": [
            [0, 0.4], [2, 0.4], [2, 0], [2.8, 0], [2.8, 0.4], [6, 0.4], [6, 5], [3.5, 5], [3.5, 3], [2.5, 3], [2.5, 5], [0, 5]]},
            "openings": [{"kind": "window", "wall": 2, "from": 2, "to": 2.8, "depth": 0.3}], "objects": [obj(at=[1, 2])]},
        "nasty text": {"name": "</script><!-- \"quotes\" & <b>", "room": {"width": 3, "length": 3},
                       "objects": [obj(label="</script><img src=x onerror=alert(1)>", notes="<!--")],
                       "confidence": {"notes": ["</script>"]}},
        "no door, no window, overlapping holes": {"name": "Odd", "room": {"width": 3, "length": 4}, "objects": [obj()],
            "openings": [{"kind": "window", "wall": "north", "from": 0.5, "to": 2}, {"kind": "door", "wall": "north", "from": 1.5, "to": 2.5}]},
    }


@unittest.skipUnless(ENABLED, "set TWIN_VIEWER_TESTS=1 (needs Google Chrome)")
class ViewerSmoke(unittest.TestCase):
    def run_page(self, scene, hash="", probe=None):
        cleaned, _ = twin.clean_scene(scene)
        page = twin.render(twin.TEMPLATE.read_text(encoding="utf-8"), cleaned).replace("</body>", (probe or PROBE) + "</body>")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "twin.html"
            path.write_text(page, encoding="utf-8")
            out = subprocess.run([CHROME, "--headless=new", "--disable-gpu-sandbox", "--use-angle=swiftshader",
                                  "--enable-unsafe-swiftshader", "--window-size=1200,800", "--virtual-time-budget=15000",
                                  "--dump-dom", path.as_uri() + hash], capture_output=True, text=True, timeout=120).stdout
        start = out.find('<pre id="twin-test">')
        self.assertNotEqual(start, -1, "the probe never reported (page hung?)")
        text = out[start + len('<pre id="twin-test">'):out.find("</pre>", start)]
        return json.loads(text.replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))

    def test_scenes(self):
        for name, scene in scenes().items():
            with self.subTest(name):
                report = self.run_page(scene)
                self.assertEqual(report["errors"], [])
                self.assertTrue(report["ready"], "the 3D view didn't finish loading")
                # The viewer's floor area matches twin.py's (SPEC: computed the same way).
                cleaned, _ = twin.clean_scene(scene)
                area, free = twin.floor_area(cleaned["room"], cleaned["objects"])
                self.assertIn(f"Floor {twin.fmt(area)} m², about {twin.fmt(free)} m² free", report["room"])


    def test_link_opens_a_view(self):
        probe = PROBE.replace("for (const id of ['plan', 'sizes', 'inside', 'plan', 'reset', 'sizes', 'inside', 'reset']) document.getElementById(id).click();",
                              "__errors.push(...[document.getElementById('plan').getAttribute('aria-pressed') === 'true' ? [] : ['#plan not opened']].flat());")
        self.assertNotEqual(probe, PROBE)
        report = self.run_page(scenes()["sample"], hash="#plan", probe=probe)
        self.assertEqual(report["errors"], [])


    def test_look_takes_three_pictures(self):
        with tempfile.TemporaryDirectory() as tmp:
            spaces = Path(tmp)
            (spaces / "room").mkdir()
            (spaces / "room" / "scene.json").write_text(json.dumps(scenes()["sample"]), encoding="utf-8")
            with mock.patch.object(twin, "SPACES", spaces):
                self.assertEqual(twin.main(["look", "room"]), 0)
            for name in ("3d.png", "above.png", "inside.png"):
                pic = spaces / "room" / "look" / name
                self.assertGreater(pic.stat().st_size, 20000, name)  # a blank page is far smaller


if __name__ == "__main__":
    unittest.main()
