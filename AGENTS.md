# TwinSpace – for coding agents

TwinSpace turns photos of a room into an interactive 3D twin: one `twin.html` file the person can turn, click and share. The person's own agent does the seeing, so there's no API key, no server and no sign-up.

**To make a twin** (the person says something like "make a twin of my room"): read `.claude/skills/build-twin/SKILL.md` and follow it step by step. It's written for Claude Code but works for any agent that can run shell commands and read files.

**You must be able to look at image files.** The twin is built from what you see in the photos. If you can't view images, tell the person plainly: "To make a twin I need to see your photos, and the model I'm running on can't. Please switch to a model that can look at images." Don't guess a room without seeing it.

Rules while making a twin:
- Only create or change files in `spaces/`. Don't edit `tools/`, `viewer/` or the docs. If a tool is broken, say so plainly instead of working around it.
- The person may not be a developer: short messages in plain language, no jargon.
- Never commit or upload a person's photos, floor plan, 3D scan or room. They stay in `spaces/<name>/`.
- A 3D scan from a phone (`spaces/<name>/scan/*.obj`) is measured by `python3 tools/twin.py scan <name>` (also part of `prepare`); you look at the picture it draws, never at the raw file.
- `prepare` moves photos, plans and scans that are in the wrong place inside the room's folder and says so; tell the person in one line. If they saved files elsewhere (Desktop, Downloads), ask where and copy them into `spaces/<name>/photos/` (or `plan/`, `scan/`), never move or delete their originals.
- The "make it an app" step needs Claude's Artifact tool. Other agents skip that step and say `twin.html` works with a double-click.

**To work on TwinSpace itself**, read `CLAUDE.md` and `SPEC.md` (the contract). Tests: `python3 -m unittest`; after viewer changes also `TWIN_VIEWER_TESTS=1 python3 -m unittest tests.test_viewer` (needs Chrome).
