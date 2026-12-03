"""Viewer smoke test: open bundled twins of unusual rooms in headless Chrome and fail on any JavaScript error.

Optional, because it needs Google Chrome and takes about half a minute. No internet needed: the library is in the file.
Run it with:  TWIN_VIEWER_TESTS=1 python3 -m unittest tests.test_viewer
"""
import contextlib
import io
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

SAMPLE_PATH = twin.SPACES / "example-room" / "scene.json"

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
window.__deviceEvents = 0;
addEventListener('twin:device', () => { __deviceEvents++; });
addEventListener('error', (e) => __errors.push(String(e.message || e)));
addEventListener('unhandledrejection', (e) => __errors.push('promise: ' + String(e.reason)));
setTimeout(() => {
  try {
    for (const id of ['plan', 'sizes', 'inside', 'plan', 'reset', 'sizes', 'inside', 'reset']) document.getElementById(id).click();
    document.querySelectorAll('#object-list button').forEach((b) => { b.click(); b.click(); });
    // Every device control: switches twice, sliders to both ends, a device picked by name and by badge.
    document.querySelectorAll('[role="switch"][data-dev]').forEach((b) => { b.click(); b.click(); });
    document.querySelectorAll('input[data-dev]').forEach((r) => {
      for (const v of [r.min, r.max]) { r.value = v; r.dispatchEvent(new Event('input', { bubbles: true })); r.dispatchEvent(new Event('change', { bubbles: true })); }
    });
    const auto = document.getElementById('auto-lights');
    if (auto && !auto.closest('[hidden]')) { auto.click(); auto.click(); }
    document.querySelectorAll('[data-routine]').forEach((b) => b.click());
    document.querySelectorAll('[data-pick]').forEach((b) => { b.click(); document.querySelectorAll('#device-list .dev.open [data-tone]').forEach((t) => t.click()); b.click(); });
    document.querySelectorAll('.dev-badge').forEach((b) => b.click());
    const ev = document.getElementById('evening');
    if (!ev.hidden) { ev.click(); ev.click(); }
    const reset = document.getElementById('reset-devices');
    if (reset) reset.click();
    document.querySelectorAll('#panel [role="tab"]').forEach((t) => { if (!t.hidden) t.click(); });
    for (const t of document.querySelectorAll('#panel [role="tab"]')) {
      if (!t.hidden && document.getElementById(t.getAttribute('aria-controls')).hidden !== (t.getAttribute('aria-selected') !== 'true')) __errors.push('tab panel out of step: ' + t.id);
    }
    const search = document.getElementById('object-search');
    search.value = 'zzzz'; search.dispatchEvent(new Event('input'));
    window.__searchNone = !document.getElementById('object-none').hidden;
    search.value = ''; search.dispatchEvent(new Event('input'));
    if ([...document.querySelectorAll('#object-list li')].some((li) => li.hidden)) __errors.push('search did not clear');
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
    room: document.querySelector('#room-info').textContent, deviceEvents: __deviceEvents,
    devices: document.querySelectorAll('#device-list .dev').length, searchNone: window.__searchNone,
    tourShown: !document.getElementById('tour').hidden });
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
        "new types": {"name": "Lamps and fans", "room": {"width": 4, "length": 4, "height": 2.6},
                      "objects": [obj(id="desk", type="desk", at=[1, 0.35], size=[1.4, 0.7, 0.75]),
                                  obj(id="lamp", type="lamp", at=[0.5, 0.35], size=[0.25, 0.25, 0.45], elevation=0.75),
                                  obj(id="cfan", type="fan", at=[2, 2], size=[1.1, 1.1, 0.4], elevation=2.2),
                                  obj(id="sfan", type="fan", at=[3.5, 0.4], size=[0.4, 0.35, 1.1]),
                                  obj(id="spk", type="speaker", at=[1.4, 0.35], size=[0.2, 0.2, 0.3], elevation=0.75)]},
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
        "every device": {"name": "Smart", "room": {"width": 4, "length": 4},
                         "openings": [{"id": "w", "kind": "window", "wall": "north", "from": 1, "to": 2},
                                      {"id": "d", "kind": "door", "wall": "west", "from": 1, "to": 1.9, "hinge": "right"}],
                         "objects": [obj(id="tv", type="tv", at=[2, 3.9], size=[1.2, 0.1, 0.7], rot=180, elevation=1),
                                     obj(id="lamp", type="floor-lamp", at=[3.6, 0.4], size=[0.35, 0.35, 1.6]),
                                     obj(id="rad", type="radiator", at=[1.5, 0.1], size=[1, 0.1, 0.6])],
                         "devices": [{"kind": "light", "object": "lamp"}, {"kind": "light", "at": [2, 2]},
                                     {"kind": "plug", "object": "tv"}, {"kind": "blinds", "opening": "w"},
                                     {"kind": "thermostat", "object": "rad", "state": {"target": 25}},
                                     {"kind": "sensor", "measures": "contact", "opening": "d"},
                                     {"kind": "sensor", "measures": "contact", "opening": "w"},
                                     {"kind": "sensor", "measures": "temperature"}, {"kind": "sensor", "measures": "humidity"},
                                     {"kind": "sensor", "measures": "motion"}, {"kind": "sensor", "measures": "air"},
                                     {"kind": "fan", "at": [2, 2.5], "elevation": 2.3, "state": {"on": True}},
                                     {"kind": "fan", "object": "tv", "state": {"on": True, "speed": 3}},
                                     {"kind": "lock", "opening": "d"},
                                     {"kind": "light", "label": "</script><b>x", "at": [1, 1]}]},
        "nasty text": {"name": "</script><!-- \"quotes\" & <b>", "room": {"width": 3, "length": 3},
                       "objects": [obj(label="</script><img src=x onerror=alert(1)>", notes="<!--")],
                       "confidence": {"notes": ["</script>"]}},
        "no door, no window, overlapping holes": {"name": "Odd", "room": {"width": 3, "length": 4}, "objects": [obj()],
            "openings": [{"kind": "window", "wall": "north", "from": 0.5, "to": 2}, {"kind": "door", "wall": "north", "from": 1.5, "to": 2.5}]},
    }


PLAY_PROBE = """<script>
window.__errors = [];
addEventListener('error', (e) => __errors.push(String(e.message || e)));
addEventListener('unhandledrejection', (e) => __errors.push('promise: ' + String(e.reason)));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// Catch what Copy changes copies, so it can be checked and handed to twin.py edits.
try { Object.defineProperty(navigator, 'clipboard', { value: { writeText: (t) => { window.__copied = t; return Promise.resolve(); } } }); } catch (e) { /* the page shows it in a box instead */ }
const objButton = (text) => [...document.querySelectorAll('#object-list button')].find((b) => b.textContent.includes(text));
setTimeout(async () => {
  const R = {};
  try {
    document.getElementById('mode-play').click(); await sleep(600);
    R.playOn = document.getElementById('mode-play').getAttribute('aria-pressed');
    R.noteShown = !document.getElementById('play-note').hidden;
    objButton('Desk on').click(); await sleep(100);
    document.querySelector('[data-ed="turn-right"]').click(); await sleep(700);
    R.stillSelected = (document.querySelector('#selected .sel-label') || {}).textContent;
    const w = document.querySelector('#selected [data-f="w"]');
    w.value = '1.2'; w.dispatchEvent(new Event('change', { bubbles: true })); await sleep(700);
    objButton('Plant').click(); await sleep(100);
    document.querySelector('[data-ed="remove"]').click(); await sleep(700);
    const add = document.getElementById('add-what');
    add.value = 'obj:sofa'; document.getElementById('add-btn').click(); await sleep(700);
    R.added = (document.querySelector('#selected .sel-label') || {}).textContent;
    add.value = 'dev:speaker'; document.getElementById('add-btn').click(); await sleep(700);
    // Drag the bed: find where the cursor turns into "move", then drag 60 px to the left.
    objButton('Bed').click(); await sleep(100);
    const c = document.querySelector('#stage canvas'), r = c.getBoundingClientRect();
    let spot = null;
    for (let y = r.top + 10; y < r.bottom && !spot; y += 15) for (let x = r.left + 10; x < r.right; x += 15) {
      c.dispatchEvent(new PointerEvent('pointermove', { clientX: x, clientY: y, bubbles: true, pointerId: 1 }));
      if (c.style.cursor === 'move') { spot = [x, y]; break; }
    }
    R.foundBed = !!spot;
    if (spot) {
      const o = { bubbles: true, pointerId: 1, button: 0, buttons: 1 };
      c.dispatchEvent(new PointerEvent('pointerdown', { ...o, clientX: spot[0], clientY: spot[1] }));
      for (let k = 1; k <= 6; k++) c.dispatchEvent(new PointerEvent('pointermove', { ...o, clientX: spot[0] - 10 * k, clientY: spot[1] }));
      c.dispatchEvent(new PointerEvent('pointerup', { ...o, buttons: 0, clientX: spot[0] - 60, clientY: spot[1] }));
      await sleep(700);
    }
    R.changes = [...document.querySelectorAll('#changes li')].map((l) => l.textContent.trim());
    for (const id of ['sofa', 'desk']) { const b = document.querySelector('#changes [data-change="' + id + '"]'); if (b) b.click(); }
    document.getElementById('copy-changes').click(); await sleep(300);
    R.copyNote = document.getElementById('copy-note').textContent;
    R.copyText = window.__copied || document.getElementById('copy-box').value;
    document.getElementById('mode-room').click(); await sleep(600);
    R.hint = document.getElementById('play-hint').hidden ? '' : document.getElementById('play-hint').textContent;
    R.roomObjects = document.querySelectorAll('#object-list button').length;
    document.getElementById('mode-play').click(); await sleep(600);
    R.playObjects = document.querySelectorAll('#object-list button').length;
    document.getElementById('reset-play').click(); document.getElementById('reset-yes').click(); await sleep(700);
    R.afterReset = document.querySelectorAll('#changes [data-change]').length;
    R.ready = window.__twinReady === true;
  } catch (e) { __errors.push('probe: ' + e.stack); }
  R.errors = __errors;
  const p = document.createElement('pre'); p.id = 'twin-test'; p.textContent = JSON.stringify(R); document.body.appendChild(p);
}, 3000);
</script>"""


TAP_PROBE = """<script>
window.__errors = [];
addEventListener('error', (e) => __errors.push(String(e.message || e)));
addEventListener('unhandledrejection', (e) => __errors.push('promise: ' + String(e.reason)));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const badge = (label) => [...document.querySelectorAll('.dev-badge')].find((b) => b.getAttribute('aria-label').startsWith(label + ':'));
const rowState = (j) => document.querySelector('#device-list [data-dev-state="' + j + '"]').textContent;
const row = (j) => document.querySelector('#device-list [data-row="' + j + '"]');
const visibleIn = (el, box) => { const a = el.getBoundingClientRect(), b = box.getBoundingClientRect(); return a.top >= b.top && a.bottom <= b.bottom; };
setTimeout(async () => {
  const R = {};
  try {
    const light = badge('Ceiling light'), j = +light.dataset.badge;
    R.before = rowState(j);
    R.title = light.title;
    R.tabBefore = document.getElementById('tab-room').getAttribute('aria-selected');
    light.click(); await sleep(100);
    R.after = rowState(j);
    R.tab = document.getElementById('tab-devices').getAttribute('aria-selected');
    R.flash = row(j).classList.contains('flash');
    R.rowShown = visibleIn(row(j), document.getElementById('panel'));
    R.bar = !document.getElementById('stage-bar').hidden;
    R.overStage = [...document.querySelectorAll('#stage .quick, #quick')].length;
    R.activity = document.querySelector('#activity li').textContent;
    R.selected = document.querySelector('#selected').textContent;
    light.click(); await sleep(100);
    R.again = rowState(j);
    const blinds = badge('Window blinds'), b = +blinds.dataset.badge;
    blinds.click(); await sleep(100);
    R.blinds = rowState(b);
    R.flashMoved = [row(b).classList.contains('flash'), row(j).classList.contains('flash')];
    await sleep(3500);
    R.flashFaded = row(b).classList.contains('flash');
    const thermo = badge('Radiator thermostat'), th = +thermo.dataset.badge;
    const t0 = rowState(th);
    thermo.click(); await sleep(100);
    R.thermoSame = rowState(th) === t0;
    R.thermoFlash = row(th).classList.contains('flash');
    const door = badge('Door sensor');
    door.click(); await sleep(100);
    R.door = rowState(+door.dataset.badge);
    // Every row fits its words: nothing wider than the panel.
    const panel = document.getElementById('device-list').getBoundingClientRect();
    R.overflow = [...document.querySelectorAll('#device-list .dev, #device-list .dev *')].filter((el) => el.getBoundingClientRect().right > panel.right + 1).length;
  } catch (e) { __errors.push('probe: ' + e.stack); }
  R.errors = __errors;
  const p = document.createElement('pre'); p.id = 'twin-test'; p.textContent = JSON.stringify(R); document.body.appendChild(p);
}, 3000);
</script>"""

PLANT_PROBE = """<script>
window.__errors = [];
addEventListener('error', (e) => __errors.push(String(e.message || e)));
addEventListener('unhandledrejection', (e) => __errors.push('promise: ' + String(e.reason)));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const rows = () => [...document.querySelectorAll('#device-list .dev-name')].map((b) => b.textContent);
const badges = () => [...document.querySelectorAll('.dev-badge')].map((b) => b.getAttribute('aria-label').split(':')[0]);
const add = async (v) => { document.getElementById('add-what').value = v; document.getElementById('add-btn').click(); await sleep(700); };
setTimeout(async () => {
  const R = {};
  try {
    // The sample's plant has a plant sensor.
    const pj = [...document.querySelectorAll('#device-list .dev-name')].findIndex((b) => b.textContent === 'Plant in the corner');
    R.plantRow = pj >= 0 ? document.querySelector('[data-dev-state="' + pj + '"]').textContent : null;
    R.routine = [...document.querySelectorAll('#routines button')].map((b) => b.textContent);
    // Make it thirsty: the notice, the note, the red badge.
    const wb = document.querySelector('input[data-dev="' + pj + '"][data-key="water_below"]');
    wb.value = '80'; wb.dispatchEvent(new Event('change', { bubbles: true })); await sleep(100);
    R.bar = document.getElementById('stage-bar').hidden ? null : document.getElementById('stage-bar').textContent;
    R.note = document.getElementById('plant-note').hidden ? null : document.getElementById('plant-note').textContent;
    R.badge = document.querySelector('.dev-badge[data-badge="' + pj + '"]').className;
    R.state = document.querySelector('[data-dev-state="' + pj + '"]').textContent;
    R.activity = [...document.querySelectorAll('#activity li')].map((l) => l.textContent).join(' | ');
    [...document.querySelectorAll('#stage-bar button')].find((b) => b.textContent === 'Watered').click(); await sleep(100);
    R.watered = [document.querySelector('[data-dev-state="' + pj + '"]').textContent, document.getElementById('stage-bar').hidden, document.getElementById('plant-note').hidden];
    await sleep(3200);
    R.dried = document.querySelector('[data-dev-state="' + pj + '"]').textContent;
    // The Playground: added furniture brings its device.
    document.getElementById('mode-play').click(); await sleep(800);
    const n0 = rows().length;
    await add('obj:lamp');
    await add('obj:floor-lamp');
    await add('obj:plant');
    await add('obj:desk');
    R.added = rows().slice(n0);
    R.addedBadges = badges().filter((x) => ['Lamp', 'Floor lamp', 'Plant'].includes(x));
    // The new lamp's symbol switches it.
    const lamp = [...document.querySelectorAll('.dev-badge')].find((b) => b.getAttribute('aria-label').startsWith('Lamp:'));
    lamp.click(); await sleep(100);
    R.lampTapped = lamp.getAttribute('aria-label');
    // Duplicate the lamp: its light comes along.
    [...document.querySelectorAll('#object-list button')].find((b) => b.textContent.startsWith('Lamp')).click(); await sleep(100);
    document.querySelector('#selected [data-ed="duplicate"]').click(); await sleep(800);
    R.afterDuplicate = rows().slice(n0);
    // The desk becomes a lamp: it gets a light; the lamp copy becomes a desk: its light goes.
    const setType = async (name, type) => {
      [...document.querySelectorAll('#object-list button')].reverse().find((b) => b.textContent.startsWith(name)).click(); await sleep(100); // the newest
      const s = document.querySelector('#selected [data-f="type"]'); s.value = type; s.dispatchEvent(new Event('change', { bubbles: true })); await sleep(800);
    };
    await setType('Desk', 'lamp');
    await setType('Lamp (copy)', 'desk');
    R.afterTypes = rows().slice(n0);
    // One undo takes back the last type change and its device.
    document.getElementById('t-undo').click(); await sleep(800);
    R.afterUndo = rows().slice(n0);
    R.changes = [...document.querySelectorAll('#changes li')].map((l) => l.textContent.trim());
  } catch (e) { __errors.push('probe: ' + e.stack); }
  R.errors = __errors;
  const p = document.createElement('pre'); p.id = 'twin-test'; p.textContent = JSON.stringify(R); document.body.appendChild(p);
}, 3000);
</script>"""


CUSTOM_PROBE = """<script>
window.__errors = [];
addEventListener('error', (e) => __errors.push(String(e.message || e)));
addEventListener('unhandledrejection', (e) => __errors.push('promise: ' + String(e.reason)));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
try { Object.defineProperty(navigator, 'clipboard', { value: { writeText: (t) => { window.__copied = t; return Promise.resolve(); } } }); } catch (e) { /* box instead */ }
const objButton = (text) => [...document.querySelectorAll('#object-list button')].find((b) => b.textContent.includes(text));
const opButton = (text) => [...document.querySelectorAll('#opening-list button')].find((b) => b.textContent.startsWith(text));
const field = (sel, v) => { const f = document.querySelector(sel); f.value = v; f.dispatchEvent(new Event('change', { bubbles: true })); };
const key = (k, o = {}) => dispatchEvent(new KeyboardEvent('keydown', Object.assign({ key: k, bubbles: true }, o)));
const changes = () => [...document.querySelectorAll('#changes li')].map((l) => l.textContent.trim());
setTimeout(async () => {
  const R = {};
  try {
    document.getElementById('mode-play').click(); await sleep(600);
    R.editTab = document.getElementById('tab-edit').getAttribute('aria-selected');
    objButton('Desk on').click(); await sleep(100);
    document.querySelector('#selected .swatch[aria-label="Colour: Navy"]').click(); await sleep(600);
    objButton('Plant').click(); await sleep(100);
    field('#selected [data-f="type"]', 'box'); await sleep(600);
    objButton('Nightstand').click(); await sleep(100);
    document.querySelector('[data-ed="duplicate"]').click(); await sleep(600);
    R.duplicate = document.querySelector('#selected .sel-label').textContent;
    field('#room-editor [data-f="width"]', '4'); await sleep(600);
    document.querySelector('#room-editor .swatch[aria-label="Wall colour: Sage"]').click(); await sleep(600);
    const add = document.getElementById('add-what');
    add.value = 'op:window'; document.getElementById('add-btn').click(); await sleep(600);
    R.addedWindow = document.querySelector('#selected .sel-label').textContent;
    opButton('Door').click(); await sleep(100);
    R.doorCard = document.querySelector('#selected').textContent;
    field('#selected [data-f="width"]', '1'); await sleep(600);
    field('#selected [data-f="hinge"]', 'right'); await sleep(600);
    R.beforeUndo = changes();
    document.getElementById('t-undo').click(); await sleep(600);
    R.afterUndo = changes();
    document.getElementById('t-redo').click(); await sleep(600);
    R.afterRedo = changes();
    objButton('Bed').click(); await sleep(100);
    document.activeElement.blur();
    key('ArrowRight'); key('ArrowRight'); await sleep(1100);
    R.bedSelected = document.querySelector('#selected .sel-label').textContent;
    key('Delete'); await sleep(600);
    R.bedGone = !objButton('Bed');
    key('z', { ctrlKey: true }); await sleep(600);
    R.bedBack = !!objButton('Bed');
    opButton('Window 1').click(); await sleep(100);
    key('Backspace'); await sleep(600);
    [...document.querySelectorAll('#device-list [data-pick]')].find((b) => b.textContent === 'Desk plug').click(); await sleep(100);
    field('#selected [data-f="attach"]', ''); await sleep(600);
    R.plugCard = document.querySelector('#selected').textContent;
    R.changes = changes();
    document.querySelectorAll('#changes [data-change]').forEach((b) => b.click());
    document.getElementById('copy-changes').click(); await sleep(300);
    R.copyText = window.__copied || document.getElementById('copy-box').value;
    R.ready = window.__twinReady === true;
  } catch (e) { __errors.push('probe: ' + e.stack); }
  R.errors = __errors;
  const p = document.createElement('pre'); p.id = 'twin-test'; p.textContent = JSON.stringify(R); document.body.appendChild(p);
}, 3000);
</script>"""


SETTINGS_PROBE = """<script>
window.__errors = [];
addEventListener('error', (e) => __errors.push(String(e.message || e)));
addEventListener('unhandledrejection', (e) => __errors.push('promise: ' + String(e.reason)));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const radio = (name, v) => { const r = document.querySelector('#pane-settings input[name="' + name + '"][value="' + v + '"]'); r.checked = true; r.dispatchEvent(new Event('change', { bubbles: true })); };
const objButton = (text) => [...document.querySelectorAll('#object-list button')].find((b) => b.textContent.includes(text));
setTimeout(async () => {
  const R = {};
  try {
    document.getElementById('settings-btn').click();
    R.settingsOpen = [!document.getElementById('pane-settings').hidden, document.getElementById('settings-btn').getAttribute('aria-expanded')];
    R.toolsShown = !document.getElementById('tools').hidden;
    radio('units', 'cm'); await sleep(700);
    R.roomCm = document.getElementById('room-info').textContent;
    objButton('Desk on').click(); await sleep(100);
    R.deskCm = document.getElementById('selected').textContent;
    // The card closes with Escape and opens again; the Edit tab is only there in the Playground.
    dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    R.settingsEscape = document.getElementById('pane-settings').hidden;
    R.editTabRoom = document.getElementById('tab-edit').hidden;
    document.getElementById('mode-play').click(); await sleep(700);
    R.editTabPlay = [document.getElementById('tab-edit').hidden, document.getElementById('tab-edit').getAttribute('aria-selected')];
    objButton('Desk on').click(); await sleep(100);
    const w = document.querySelector('#selected [data-f="w"]');
    R.widthField = [w.closest('label').textContent.trim(), w.value];
    w.value = '150'; w.dispatchEvent(new Event('change', { bubbles: true })); await sleep(700);
    R.changes = [...document.querySelectorAll('#changes li')].map((l) => l.textContent.trim());
    R.newWidth = document.getElementById('selected').textContent;
    radio('units', 'ft'); await sleep(700);
    R.roomFt = document.getElementById('room-info').textContent;
    document.getElementById('settings-btn').click();
    radio('theme', 'dark');
    R.theme = document.documentElement.dataset.theme;
    document.querySelector('[data-setting="symbols"]').click();
    document.querySelector('[data-setting="names"]').click();
    R.stage = document.getElementById('stage').className;
    R.names = document.querySelectorAll('.obj-label').length;
    document.querySelector('[data-setting="shadows"]').click(); await sleep(700);
    R.saved = JSON.parse(localStorage.getItem('twinspace:settings'));
    document.getElementById('reset-settings').click(); await sleep(700);
    R.afterReset = [document.getElementById('room-info').textContent, document.documentElement.dataset.theme || 'auto', document.getElementById('stage').className];
    dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })); // close the Settings card
    // Measure: two points near the middle of the view.
    document.getElementById('t-measure').click();
    R.measureOn = [document.getElementById('t-measure').getAttribute('aria-pressed'), !document.getElementById('measure-hint').hidden];
    const c = document.querySelector('#stage canvas').getBoundingClientRect();
    R.p1 = window.__twinMeasureAt(c.left + c.width * 0.45, c.top + c.height * 0.6);
    R.p2 = window.__twinMeasureAt(c.left + c.width * 0.6, c.top + c.height * 0.7);
    await sleep(200);
    dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })); await sleep(200);
    R.measureOff = [document.getElementById('t-measure').getAttribute('aria-pressed'), document.querySelectorAll('.measure-label').length];
    document.getElementById('t-picture').click(); await sleep(300);
    R.picture = [!document.getElementById('picture-card').hidden, document.getElementById('picture-img').src.slice(0, 22),
                 document.getElementById('picture-link').getAttribute('download')];
    dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    R.pictureClosed = document.getElementById('picture-card').hidden;
    // Back to My room: Edit goes away and the Room tab opens.
    document.getElementById('mode-room').click(); await sleep(700);
    R.editBack = [document.getElementById('tab-edit').hidden, document.getElementById('tab-room').getAttribute('aria-selected')];
    // The view buttons: one of 3D, From above and Inside is pressed.
    const pressed = () => ['reset', 'plan', 'inside'].filter((id) => document.getElementById(id).getAttribute('aria-pressed') === 'true');
    R.views = [pressed()];
    document.getElementById('plan').click(); R.views.push(pressed());
    document.getElementById('reset').click(); R.views.push(pressed());
    R.viewsLeft = document.getElementById('views').getBoundingClientRect().left < 40;
    // A click outside the Settings card closes it.
    document.getElementById('settings-btn').click();
    document.querySelector('#panel h2').dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }));
    R.settingsOutside = document.getElementById('pane-settings').hidden;
    R.ready = window.__twinReady === true;
  } catch (e) { __errors.push('probe: ' + e.stack); }
  R.errors = __errors;
  const p = document.createElement('pre'); p.id = 'twin-test'; p.textContent = JSON.stringify(R); document.body.appendChild(p);
}, 3000);
</script>"""


CALM_PROBE = """<script>
window.__errors = [];
addEventListener('error', (e) => __errors.push(String(e.message || e)));
addEventListener('unhandledrejection', (e) => __errors.push('promise: ' + String(e.reason)));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// Words a person sees in the panel; a list's hidden choices don't count (SPEC §7 A calm panel).
const count = (s) => s.split(/\\s+/).filter(Boolean).length;
const words = () => {
  const el = document.getElementById('panel');
  let n = count(el.innerText);
  el.querySelectorAll('select').forEach((s) => { if (s.offsetParent) n -= count(s.innerText) - count(s.selectedOptions[0] ? s.selectedOptions[0].text : ''); });
  return n;
};
const pick = (list, text) => [...document.querySelectorAll(list + ' button')].find((b) => b.textContent.startsWith(text));
setTimeout(async () => {
  const R = {};
  try {
    R.selectedHidden = document.getElementById('selected').hidden;
    R.words = { room: words() };
    document.getElementById('tab-devices').click(); await sleep(50);
    R.words.devices = words();
    R.activityHidden = document.getElementById('activity-fold').hidden;
    R.openRows = document.querySelectorAll('#device-list .dev.open').length;
    // Clicking a device's name opens its row (one at a time); the slider is only visible then.
    const light = [...document.querySelectorAll('#device-list [data-pick]')].find((b) => b.textContent === 'Ceiling light');
    const slider = () => light.closest('.dev').querySelector('input[type="range"]');
    R.sliderBefore = slider().offsetParent !== null;
    light.click(); await sleep(50);
    R.sliderAfter = slider().offsetParent !== null;
    [...document.querySelectorAll('#device-list [data-pick]')].find((b) => b.textContent === 'Window blinds').click(); await sleep(50);
    R.openRowsAfter = [...document.querySelectorAll('#device-list .dev.open')].map((r) => r.querySelector('.dev-name').textContent);
    // A switch fills Activity, which then shows folded with its count.
    document.querySelector('#device-list [role="switch"][data-dev]').click(); await sleep(50);
    const fold = document.getElementById('activity-fold');
    R.activity = [fold.hidden, fold.open, document.getElementById('activity-count').textContent];
    // × clears the selection and hides the card.
    document.querySelector('#selected [data-unselect]').click(); await sleep(50);
    R.selectedAfterClose = document.getElementById('selected').hidden;
    // The list filter.
    document.getElementById('tab-room').click(); await sleep(50);
    document.querySelector('#list-filter [data-list="openings"]').click();
    R.filterOpenings = [document.getElementById('object-list').hidden, document.querySelectorAll('#opening-list li:not([hidden])').length];
    document.querySelector('#list-filter [data-list="all"]').click();
    // The Playground: Edit tab within budget; the Selected card folds Size and Position, and remembers an opened fold.
    document.getElementById('mode-play').click(); await sleep(800);
    R.words.edit = words();
    pick('#object-list', 'Desk').click(); await sleep(50);
    const size = () => document.querySelector('#selected details[data-fold="size"]');
    R.sizeFolded = !size().open && !!document.querySelector('#selected details[data-fold="position"]');
    R.iconButtons = [...document.querySelectorAll('#selected .icon-row [data-ed]')].map((b) => b.getAttribute('aria-label'));
    size().querySelector('summary').click(); await sleep(50);
    pick('#object-list', 'Bed').click(); await sleep(50);
    R.sizeRemembered = size().open;
    R.kept = JSON.parse(localStorage.getItem('twinspace:open-sections'));
    R.ready = window.__twinReady === true;
  } catch (e) { __errors.push('probe: ' + e.stack); }
  R.errors = __errors;
  const p = document.createElement('pre'); p.id = 'twin-test'; p.textContent = JSON.stringify(R); document.body.appendChild(p);
}, 3000);
</script>"""


TOUR_PROBE = """<script>
window.__errors = [];
addEventListener('error', (e) => __errors.push(String(e.message || e)));
addEventListener('unhandledrejection', (e) => __errors.push('promise: ' + String(e.reason)));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
setTimeout(async () => {
  const R = { steps: [] };
  try {
    R.open = !document.getElementById('tour').hidden;
    for (let k = 0; k < 10 && !document.getElementById('tour').hidden; k++) {
      // Where the card and the spotlight are placed (headless Chrome draws no frames, so their slide never runs).
      const spot = document.getElementById('tour-spot'), card = document.getElementById('tour-card');
      const cl = parseFloat(card.style.left), ct = parseFloat(card.style.top);
      R.steps.push([document.getElementById('tour-count').textContent, document.getElementById('tour-title').textContent,
                    parseFloat(spot.style.width) > 0, cl >= 0 && ct >= 0 && cl + card.offsetWidth <= innerWidth && ct + card.offsetHeight <= innerHeight]);
      if (k === 0) {
        // The twin keeps working: a click on a tab reaches the tab, and trying the step says so.
        const tab = document.getElementById('tab-devices').getBoundingClientRect();
        R.through = document.elementFromPoint(tab.left + tab.width / 2, tab.top + tab.height / 2).id;
        R.niceBefore = document.getElementById('tour-nice').hidden;
        document.querySelector('#stage canvas').dispatchEvent(new WheelEvent('wheel', { bubbles: true, deltaY: 10 })); // zooming counts as trying
        R.nice = !document.getElementById('tour-nice').hidden;
        document.getElementById('tab-devices').click();
        R.tabDuringTour = document.getElementById('tab-devices').getAttribute('aria-selected');
        document.getElementById('tab-room').click();
        // An arrow key outside the card is for the twin, not the tour.
        document.activeElement.blur();
        dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' }));
        R.arrowOutside = document.getElementById('tour-count').textContent;
        document.getElementById('tour-next').focus();
      }
      if (k === 1) { R.niceNext = document.getElementById('tour-nice').hidden;
                     dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft' })); R.back = document.getElementById('tour-count').textContent;
                     dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' })); }
      document.getElementById('tour-next').click();
    }
    R.done = localStorage.getItem('twinspace:tour-done');
    dispatchEvent(new KeyboardEvent('keydown', { key: '?' }));
    R.help = !document.getElementById('help-card').hidden;
    document.getElementById('help-tour').click();
    R.again = [!document.getElementById('tour').hidden, document.getElementById('help-card').hidden];
    dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    R.skipped = document.getElementById('tour').hidden;
  } catch (e) { __errors.push('probe: ' + e.stack); }
  R.errors = __errors;
  const p = document.createElement('pre'); p.id = 'twin-test'; p.textContent = JSON.stringify(R); document.body.appendChild(p);
}, 4000);
</script>"""


@unittest.skipUnless(ENABLED, "set TWIN_VIEWER_TESTS=1 (needs Google Chrome)")

class ViewerSmoke(unittest.TestCase):
    def run_page(self, scene, hash="", probe=None):
        cleaned, _ = twin.clean_scene(scene)
        page = twin.render(twin.TEMPLATE.read_text(encoding="utf-8"), cleaned).replace("</body>", (probe or PROBE) + "</body>")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "twin.html"
            path.write_text(page, encoding="utf-8")
            # A fresh browser profile each time, so nothing saved in the browser leaks from one test to the next.
            out = subprocess.run([CHROME, "--headless=new", "--disable-gpu-sandbox", "--use-angle=swiftshader",
                                  "--enable-unsafe-swiftshader", "--window-size=1200,800", "--virtual-time-budget=15000",
                                  f"--user-data-dir={tmp}/profile", "--dump-dom", path.as_uri() + hash],
                                 capture_output=True, text=True, timeout=120).stdout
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
                self.assertFalse(report["tourShown"], "the tour started by itself in a headless browser")
                if cleaned["objects"]:
                    self.assertTrue(report["searchNone"], "search didn't say nothing matches")
                n = len(cleaned.get("devices", []))
                self.assertEqual(report["devices"], n)
                if n:
                    self.assertGreater(report["deviceEvents"], n, "device changes weren't announced")


    def test_playground(self):
        """Use the Playground like a person: turn, resize, remove, add, drag, tick, copy, switch, reset (SPEC §7)."""
        sample = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
        report = self.run_page(sample, probe=PLAY_PROBE)
        self.assertEqual(report["errors"], [])
        self.assertEqual((report["playOn"], report["noteShown"]), ("true", True))
        self.assertEqual(report["stillSelected"], "Desk on the west wall")
        self.assertEqual(report["added"], "Sofa")
        self.assertTrue(report["foundBed"], "couldn't find the bed to drag")
        changes = report["changes"]
        self.assertIn("Changed: Desk on the west wall (moved, turned, resized)", changes)
        self.assertIn("Removed: Plant in the corner", changes)
        self.assertIn("Added: Sofa", changes)
        self.assertIn("Added: Speaker", changes)
        self.assertTrue(any(c.startswith("Changed: Bed") and "moved" in c for c in changes), changes)
        self.assertTrue(any(c.startswith("Removed: Plant") for c in changes))
        self.assertIn("The Playground has", report["hint"])
        self.assertEqual(report["roomObjects"], len(sample["objects"]))       # My room didn't change
        self.assertEqual(report["playObjects"], len(sample["objects"]))       # one removed, one added
        self.assertEqual(report["afterReset"], 0)
        self.assertTrue(report["ready"])
        # What Copy changes gives Claude works with twin.py edits: the ticked ones go into My room.
        text = report["copyText"]
        if not text:
            self.skipTest("the clipboard took the text, so it can't be read back here: " + report["copyNote"])
        self.assertIn("Please put these into my room: Desk on the west wall (moved, turned, resized), Sofa (added).", text)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(twin, "SPACES", Path(tmp)):
            (Path(tmp) / "room").mkdir()
            (Path(tmp) / "room" / "scene.json").write_text(json.dumps(sample), encoding="utf-8")
            (Path(tmp) / "edits.txt").write_text(text, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = twin.main(["edits", "room", str(Path(tmp) / "edits.txt")])
            self.assertEqual(code, 0, out.getvalue())
            mine = json.loads((Path(tmp) / "room" / "scene.json").read_text(encoding="utf-8"))
            play = json.loads((Path(tmp) / "room" / "playground.json").read_text(encoding="utf-8"))
            ids = lambda sc: {o["id"] for o in sc["objects"]}
            self.assertIn("sofa", ids(mine))
            self.assertIn("plant", ids(mine))
            self.assertNotIn("plant", ids(play))
            self.assertEqual(next(o for o in mine["objects"] if o["id"] == "desk")["rot"], 180)
            self.assertIn("speaker", {d["id"] for d in play["devices"]})
            self.assertNotIn("speaker", {d["id"] for d in mine["devices"]})


    def test_tap_symbols(self):
        """Tapping a symbol uses the device and shows it in the Devices tab, nothing over the room (SPEC §7 Symbols in 3D)."""
        sample = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
        R = self.run_page(sample, probe=TAP_PROBE)
        self.assertEqual(R["errors"], [])
        self.assertEqual(R["title"], "Ceiling light: On · 80%. Tap to switch off")
        self.assertEqual(R["tabBefore"], "true")
        self.assertEqual((R["before"], R["after"], R["again"]), ("On · 80%", "Off", "On · 80%"))
        self.assertEqual(R["tab"], "true")
        self.assertTrue(R["flash"])
        self.assertTrue(R["rowShown"])
        self.assertFalse(R["bar"])  # wide screen: the row is on screen, so no bar
        self.assertEqual(R["overStage"], 0)
        self.assertIn("Ceiling light: Off", R["activity"])
        self.assertEqual(R["selected"], "")  # a tap doesn't select: the Selected card stays empty
        self.assertEqual(R["blinds"], "Closed")
        self.assertEqual(R["flashMoved"], [True, False])
        self.assertFalse(R["flashFaded"])
        self.assertTrue(R["thermoSame"])
        self.assertTrue(R["thermoFlash"])
        self.assertEqual(R["door"], "Open")
        self.assertEqual(R["overflow"], 0)
        # Long names wrap inside the panel instead of running out of it.
        long = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
        for d in long["devices"]:
            d["label"] = d["label"] + " by the big window on the north side"
        R = self.run_page(long, probe=TAP_PROBE.replace("badge('Ceiling light')", "badge('Ceiling light by the big window on the north side')")
                          .replace("badge('Window blinds')", "badge('Window blinds by the big window on the north side')")
                          .replace("badge('Radiator thermostat')", "badge('Radiator thermostat by the big window on the north side')")
                          .replace("badge('Door sensor')", "badge('Door sensor by the big window on the north side')"))
        self.assertEqual(R["errors"], [])
        self.assertEqual(R["overflow"], 0)

    def test_plants_and_furniture_devices(self):
        """Plant sensors (SPEC §7 Plant sensors) and furniture that brings its device in the Playground (SPEC §7 Add)."""
        sample = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
        R = self.run_page(sample, probe=PLANT_PROBE)
        self.assertEqual(R["errors"], [])
        self.assertEqual(R["plantRow"], "Soil 60% · Fine")
        self.assertIn("Water the plants", R["routine"])
        self.assertIn("Plant in the corner needs water", R["bar"])
        self.assertEqual(R["note"], "Needs water: Plant in the corner")
        self.assertIn("alert", R["badge"])
        self.assertEqual(R["state"], "Soil 60% · Needs water")
        self.assertIn("Plant in the corner: needs water", R["activity"])
        self.assertIn("Plant in the corner: water below 80%", R["activity"])
        self.assertEqual(R["watered"], ["Soil 100% · Fine", True, True])
        self.assertRegex(R["dried"], r"^Soil (99|99\.5|100)% · Fine$")
        self.assertEqual(R["added"], ["Lamp", "Floor lamp", "Plant"])
        self.assertEqual(sorted(R["addedBadges"]), ["Floor lamp", "Lamp", "Plant"])
        self.assertTrue(R["lampTapped"].startswith("Lamp: Off"), R["lampTapped"])
        self.assertEqual(R["afterDuplicate"], ["Lamp", "Floor lamp", "Plant", "Lamp (copy)"])
        self.assertEqual(R["afterTypes"], ["Lamp", "Floor lamp", "Plant", "Desk"])
        self.assertEqual(R["afterUndo"], ["Lamp", "Floor lamp", "Plant", "Lamp (copy)", "Desk"])
        self.assertIn("Added: Lamp (light)", R["changes"])
        self.assertIn("Added: Plant (plant sensor)", R["changes"])

    def test_customise(self):
        """Colour, type, duplicate, room, doors and windows, attach, undo/redo, keys; then into My room (SPEC §7)."""
        sample = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
        R = self.run_page(sample, probe=CUSTOM_PROBE)
        self.assertEqual(R["errors"], [])
        self.assertEqual(R["editTab"], "true")
        self.assertEqual(R["duplicate"], "Nightstand (copy)")
        self.assertEqual(R["addedWindow"], "Window 2")
        self.assertIn("In the south wall (door wall)", R["doorCard"])
        self.assertIn("Changed: Door door-1 (moved, hinge)", R["beforeUndo"])
        self.assertIn("Changed: Door door-1 (moved)", R["afterUndo"])
        self.assertEqual(R["afterRedo"], R["beforeUndo"])
        self.assertTrue(R["bedSelected"].startswith("Bed"))
        self.assertTrue(R["bedGone"])
        self.assertTrue(R["bedBack"])
        self.assertIn("Nothing, it stands on its own", R["plugCard"])
        c = R["changes"]
        for line in ("Changed: the room (size, wall colour)", "Removed: Window window-1", "Added: Window window-2",
                     "Changed: Plant in the corner (type)", "Added: Nightstand (copy)", "Removed: Window blinds (blinds)",
                     "Changed: Desk plug (smart plug) (moved)"):
            self.assertIn(line, c)
        self.assertTrue(any(x.startswith("Changed: Desk on the west wall") and "recoloured" in x for x in c), c)
        self.assertTrue(any(x.startswith("Changed: Bed") and "moved" in x for x in c), c)
        text = R["copyText"]
        if not text:
            self.skipTest("the clipboard took the text")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(twin, "SPACES", Path(tmp)):
            (Path(tmp) / "room").mkdir()
            (Path(tmp) / "room" / "scene.json").write_text(json.dumps(sample), encoding="utf-8")
            (Path(tmp) / "edits.txt").write_text(text, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = twin.main(["edits", "room", str(Path(tmp) / "edits.txt")])
            self.assertEqual(code, 0, out.getvalue())
            self.assertIn("My room and the Playground are the same now.", out.getvalue())
            mine = json.loads((Path(tmp) / "room" / "scene.json").read_text(encoding="utf-8"))
            self.assertEqual((mine["room"]["width"], mine["room"]["wall"]), (4, "#c9d3c0"))
            door = next(o for o in mine["openings"] if o["id"] == "door-1")
            self.assertEqual((round(door["to"] - door["from"], 3), door["hinge"]), (1, "right"))
            self.assertEqual([o["id"] for o in mine["openings"] if o["kind"] == "window"], ["window-2"])
            self.assertEqual(next(o for o in mine["objects"] if o["id"] == "plant")["type"], "box")
            self.assertEqual(next(o for o in mine["objects"] if o["id"] == "desk")["color"], "#2f3e5c")
            self.assertIn("Nightstand (copy)", [o["label"] for o in mine["objects"]])
            self.assertNotIn("blinds", [d["id"] for d in mine["devices"]])
            self.assertIn("at", next(d for d in mine["devices"] if d["id"] == "monitor-plug"))


    def test_calm_panel(self):
        """Word budget per tab, folding sections remembered, one device row open at a time (SPEC §7 A calm panel)."""
        sample = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
        R = self.run_page(sample, probe=CALM_PROBE)
        self.assertEqual(R["errors"], [])
        self.assertTrue(R["ready"])
        self.assertTrue(R["selectedHidden"])
        self.assertLessEqual(R["words"]["room"], 90, R["words"])
        self.assertLessEqual(R["words"]["devices"], 80, R["words"])
        self.assertLessEqual(R["words"]["edit"], 40, R["words"])
        self.assertTrue(R["activityHidden"])
        self.assertEqual(R["openRows"], 0)
        self.assertFalse(R["sliderBefore"])
        self.assertTrue(R["sliderAfter"])
        self.assertEqual(R["openRowsAfter"], ["Window blinds"])
        self.assertEqual(R["activity"], [False, False, "(1)"])
        self.assertTrue(R["selectedAfterClose"])
        self.assertEqual(R["filterOpenings"], [True, 2])
        self.assertTrue(R["sizeFolded"])
        self.assertEqual(R["iconButtons"], ["Turn left (Shift+R)", "Turn right (R)", "Duplicate (Cmd/Ctrl+D)", "Remove (Delete)"])
        self.assertTrue(R["sizeRemembered"])
        self.assertIn("size", R["kept"])

    def test_settings_and_tools(self):
        """Units, theme, what's shown, shadows, Reset settings; Measure and Picture (SPEC §7 Settings, Toolbar)."""
        sample = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
        R = self.run_page(sample, probe=SETTINGS_PROBE)
        self.assertEqual(R["errors"], [])
        self.assertTrue(R["toolsShown"])
        self.assertEqual(R["settingsOpen"], [True, "true"])
        self.assertTrue(R["settingsEscape"])
        self.assertTrue(R["editTabRoom"])
        self.assertEqual(R["editTabPlay"], [False, "true"])
        self.assertEqual(R["editBack"], [True, "true"])
        self.assertEqual(R["views"], [["reset"], ["plan"], ["reset"]])
        self.assertTrue(R["viewsLeft"])
        self.assertTrue(R["settingsOutside"])
        self.assertIn("360 × 420 cm, ceiling 260 cm", R["roomCm"])
        self.assertIn("140 × 70 × 75 cm", R["deskCm"])
        self.assertEqual(R["widthField"], ["Width (cm)", "140"])
        self.assertTrue(any(x.startswith("Changed: Desk on the west wall") and "resized" in x for x in R["changes"]), R["changes"])
        self.assertIn("150 × 70 × 75 cm", R["newWidth"])
        self.assertIn("11′ 10″ × 13′ 9″", R["roomFt"])
        self.assertIn("sq ft", R["roomFt"])
        self.assertEqual(R["theme"], "dark")
        self.assertIn("hide-symbols", R["stage"])
        self.assertIn("show-names", R["stage"])
        self.assertGreater(R["names"], 5)
        self.assertEqual(R["saved"], {"units": "ft", "theme": "dark", "symbols": False, "walls": True, "names": True, "shadows": False})
        self.assertIn("3.6 × 4.2 m", R["afterReset"][0])
        self.assertEqual(R["afterReset"][1], "auto")
        self.assertNotIn("hide-symbols", R["afterReset"][2])
        self.assertEqual(R["measureOn"], ["true", True])
        self.assertEqual(R["p1"], "point")
        self.assertRegex(R["p2"] or "", r"^\d+\.\d\d m$")
        self.assertEqual(R["measureOff"], ["false", 0])
        self.assertEqual(R["picture"], [True, "data:image/png;base64,", "Sample room twin.png"])
        self.assertTrue(R["pictureClosed"])


    def test_tour_and_help(self):
        """#tour starts the tour; it walks through every step and is remembered; ? opens Help (SPEC §7 Help and tour)."""
        sample = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
        R = self.run_page(sample, hash="#tour", probe=TOUR_PROBE)
        self.assertEqual(R["errors"], [])
        self.assertTrue(R["open"])
        titles = [s[1] for s in R["steps"]]
        self.assertEqual(titles, ["This is your room in 3D", "Tap a symbol to use it", "Ways to look", "Everything about the room",
                                  "Try changes in the Playground", "Tools and settings", "Your room, your words"])
        self.assertEqual([s[0] for s in R["steps"]], [f"{k} of 7" for k in range(1, 8)])
        self.assertTrue(all(s[2] for s in R["steps"][:-1]), "a step had no spotlight")
        self.assertTrue(all(s[3] for s in R["steps"]), "a tour card was off screen")
        self.assertEqual(R["back"], "1 of 7")
        self.assertEqual(R["through"], "tab-devices")
        self.assertTrue(R["niceBefore"])
        self.assertTrue(R["nice"])
        self.assertEqual(R["tabDuringTour"], "true")
        self.assertEqual(R["arrowOutside"], "1 of 7")
        self.assertTrue(R["niceNext"])
        self.assertEqual(R["done"], "1")
        self.assertTrue(R["help"])
        self.assertEqual(R["again"], [True, True])
        self.assertTrue(R["skipped"])
        # Without devices the symbol step is left out.
        R = self.run_page({"name": "Plain", "room": {"width": 3, "length": 3}, "objects": [obj()]}, hash="#tour", probe=TOUR_PROBE)
        self.assertEqual(R["errors"], [])
        self.assertNotIn("Tap a symbol to use it", [s[1] for s in R["steps"]])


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
