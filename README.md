# TwinSpace

**Drop photos of your room into a folder, ask Claude, and get a 3D twin you can turn, click and share as one file.**

![The sample room in TwinSpace, in the evening with its smart devices](docs/sample-room.png)

*The sample room that comes with TwinSpace, with **Sizes** on and the bed selected. Your twin looks like this, but it's your room.*

## What you need

- **Claude Code** (or another coding agent), running a model that can look at images. See [Which model?](#which-model) below.
- **Python 3**. Macs usually have it: if not, type `python3` once in Terminal and your Mac offers to install it. Nothing else to install, no API key, no sign-up.

## Make your twin

1. **Download** this folder: on GitHub click **Code → Download ZIP** and unzip it, or run `git clone https://github.com/ahmedk282005/twinspace.git`.
2. **Open it in Claude Code:** open Terminal, go into the folder (`cd twinspace`) and run `claude`.
3. **Say "make a twin of my room"** (or "of my office", "of the kitchen"). Claude opens a folder for your photos.
4. **Add your photos** to that folder (see the tips below) and tell Claude they're in. If you have a floor plan, add it too.
5. **Answer one question** about a measurement, if you know one. "I don't know" is fine.
6. Claude looks at the photos, builds the twin, takes pictures of it to check its own work against your photos, and **opens it in your browser**. Drag to turn the room, pinch or scroll to zoom, click any piece of furniture to see its size and where it is. **From above** shows it like a floor plan, **Inside** shows it as if you're standing in the doorway, and **Sizes** writes each wall's length on the floor, so you can check it with a tape measure.
7. **Use your room in the twin:** Claude makes every lamp, screen, radiator, fan and speaker it sees usable, smart or not: switch the lights, close the blinds, open the door, turn up the heating, in the **Devices** panel or by clicking a device's badge in 3D. **Evening** turns the sky dark so the lamps light the room. *For now this is pretend: it changes the twin, not your real devices.*
8. **Try changes in the Playground:** click **Playground** at the top. Move furniture by dragging it, turn it, resize it, add a sofa or a lamp, remove things. Your room stays as it is. Tick the changes you like, press **Copy changes** and paste them to Claude: the ticked ones go into your room.
9. **Or ask Claude** in plain words ("the bed is against the other wall", "add a lamp next to the bed"). Claude puts the change into the Playground first, shows you, and only puts it into your room when you say yes.
10. **Optional:** Claude can put the twin into your Claude account as a private page. Open it in the Claude desktop app, click **Share → Install as app**, and your room opens from the Dock like any app.

The twin is one file, `spaces/<your room>/twin.html`. Double-click it any time, keep it, or send it to a friend. It works without internet. Add `#plan` or `#inside` to its address to open it straight in that view. To change it later, open Claude Code in the folder again and say "improve my twin".

Next to it is `floorplan.svg`, a printable floor plan with every wall's length and a numbered list of the furniture:

<img src="docs/sample-floorplan.png" alt="The sample room's floor plan" width="320">

## Photo tips

- **4 to 12 photos.** Stand in each corner and photograph the opposite corner, then take one photo of each wall.
- **Daylight or the lights on.** Make sure the door is in at least one photo.
- Straight from your phone is fine, including iPhone HEIC photos.
- **A floor plan helps most.** A drawing, a PDF or a photo of one (for example from your rental contract) gives Claude the exact room size.
- **One real measurement** ("the room is 3.6 m wide", "my desk is 1.4 m long") makes every size more accurate. Without one, all sizes are estimates, and the twin says so.

## Which model?

Tested on one real room (a long, narrow bedroom with 13 pieces of furniture), from 9 phone photos, with no measurement. Details in [docs/model-tests.md](docs/model-tests.md).

| Model | Result |
|---|---|
| **Opus 5.5** (recommended) | Everything on the right wall and facing the right way, room size within 10 cm. Recognisable first time. |
| Sonnet 5.5 | Layout right, but the room came out 40 cm too long and one piece was turned the wrong way. Expect a round of fixes. |
| Haiku 5.5 | Half the furniture turned the wrong way and a window missing. Not recommended. |

That's one room so far, so take it as a first impression. In Claude Code you pick the model with `/model`.

## Privacy

- Your photos and floor plan stay in your folder. The only place they go is your own Claude conversation, just as when you show Claude any picture. TwinSpace has no server of its own.
- Git ignores your rooms, so they're never committed or pushed.
- If you choose to make it an app, only the 3D model (room size and furniture) goes into your Claude account, never your photos or plan. It stays private unless you share it.

## Limits

- **Straight walls only**, one room per twin. L-shaped rooms, niches and chimney breasts work, but angled walls and sloped ceilings (attic rooms) are simplified to the nearest shape with straight walls. A floor plan helps Claude get an unusual shape right.
- **Sizes are estimates** unless you give a measurement or a floor plan.
- **Smart devices are pretend for now:** switching them in the twin doesn't reach the real ones yet, and the sensor readings are made up. Connecting real devices comes later.
- **Furniture is drawn simply:** a bed looks like a bed and a wardrobe like a wardrobe, but not like *your* bed. Small things (clothes, cables, things on the desk) are left out.

## For developers

How it works: Claude follows the [`build-twin` skill](.claude/skills/build-twin/SKILL.md), writes `scene.json` (the room as data), and [`tools/twin.py`](tools/twin.py) checks it and inserts it into the [viewer](viewer/template.html) to make `twin.html`. [SPEC.md](SPEC.md) is the contract, [CLAUDE.md](CLAUDE.md) the project context, [PROMPTS.md](PROMPTS.md) how it was built step by step, and [docs/progress.md](docs/progress.md) the build log. Tests: `python3 -m unittest` (add `TWIN_VIEWER_TESTS=1` to also open unusual rooms in headless Chrome). Other agents: see [AGENTS.md](AGENTS.md).

## License

MIT, see [LICENSE](LICENSE).
