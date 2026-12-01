# TwinSpace

**Drop photos of your room into a folder, ask Claude, and get a 3D twin you can turn, click and share as one file.**

> **Status:** being built with Claude Code. This repo currently holds the plan, the specification and a sample scene. The step-by-step build is in [PROMPTS.md](PROMPTS.md).

![The look we're aiming for](docs/target-look.png)

*The target look, from an earlier prototype, showing the hand-written sample room.*

## How it will work

1. Download this folder.
2. Open it in Claude Code (or another coding agent whose model can look at images).
3. Say **"make a twin of my room"**. Claude asks for 4–12 photos and, optionally, one measurement. Then it looks at the photos, writes the twin, and opens it in your browser.

No API key, no sign-up and no server. Your own Claude does the work, so it runs on the Claude plan you already have.

You can turn the room, click any piece of furniture to see its size and position, and tell Claude what's wrong ("the bed is against the other wall"). The result, `twin.html`, is a single file you can keep or send to a friend.

**Privacy:** your photos stay in your folder. The only place they go is your own Claude conversation, just as when you show Claude any picture. TwinSpace has no server of its own, and git ignores your photos.

## The files

| File | What it is |
|---|---|
| [CLAUDE.md](CLAUDE.md) | Project context Claude Code reads automatically |
| [SPEC.md](SPEC.md) | The contract: folders, the scene format, the tool, the viewer, the twin-making steps |
| [PROMPTS.md](PROMPTS.md) | The phases to build it, as prompts for Claude Code |
| `spaces/example-room/scene.json` | A hand-written sample room for testing the viewer |
