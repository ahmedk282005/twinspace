#!/usr/bin/env python3
"""TwinSpace tool: turns a scene.json into a 3D twin (SPEC §4).

Run from the repo root:  python3 tools/twin.py <command> <name>
Commands: bundle
Python 3.9+ standard library only.
"""

import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPACES = ROOT / "spaces"
TEMPLATE = ROOT / "viewer" / "template.html"

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
SCENE_TAG_RE = re.compile(
    r'(<script id="twin-scene" type="application/json">)\s*__TWIN_SCENE__\s*(</script>)'
)
TITLE_RE = re.compile(r"(<title>)__TWIN_TITLE__(</title>)")


class Fail(Exception):
    """A problem to report to the person in plain words (exit code 1)."""


def say(line=""):
    print(line)


def space_dir(name):
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise Fail(
            f'"{name}" can\'t be used as a space name. Use 1 to 40 lowercase letters, '
            "digits and hyphens, starting with a letter or digit, for example my-room."
        )
    return SPACES / name


def read_scene(name):
    path = space_dir(name) / "scene.json"
    if not path.is_file():
        raise Fail(f"There is no scene yet: {path} doesn't exist.")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise Fail(f"{path} isn't valid JSON: {e.msg} (line {e.lineno}, column {e.colno}).")
    except UnicodeDecodeError:
        raise Fail(f"{path} isn't a UTF-8 text file.")


def scene_for_html(scene):
    """The scene as JSON that can sit safely inside a <script> tag (SPEC §4 bundle)."""
    text = json.dumps(scene, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c")


def render(template, scene):
    """Insert the scene and the title into the viewer template."""
    if len(SCENE_TAG_RE.findall(template)) != 1 or len(TITLE_RE.findall(template)) != 1:
        raise Fail("The viewer template is damaged (viewer/template.html). Get a fresh copy of TwinSpace.")
    name = scene.get("name") if isinstance(scene, dict) else None
    title = html.escape(f"{name if isinstance(name, str) and name else 'My space'} Twin")
    data = scene_for_html(scene)
    out = SCENE_TAG_RE.sub(lambda m: m.group(1) + data + m.group(2), template, count=1)
    out = TITLE_RE.sub(lambda m: m.group(1) + title + m.group(2), out, count=1)
    return out


def cmd_bundle(name):
    scene = read_scene(name)
    if not TEMPLATE.is_file():
        raise Fail(f"The viewer template is missing: {TEMPLATE}")
    out = render(TEMPLATE.read_text(encoding="utf-8"), scene)
    target = space_dir(name) / "twin.html"
    target.write_text(out, encoding="utf-8")
    say(f"Twin written: {target}")
    return 0


COMMANDS = {"bundle": cmd_bundle}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or argv[0] not in COMMANDS:
        say("Usage: python3 tools/twin.py <command> <name>")
        say("Commands: " + ", ".join(COMMANDS))
        return 1
    try:
        return COMMANDS[argv[0]](argv[1])
    except Fail as e:
        say(f"error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
