# TwinSpace

**Drop photos of your room into a folder, ask Claude, and get a 3D twin you can turn, click and share as one file.**

![The sample room in TwinSpace, in the evening with its smart devices](docs/sample-room.png)

*The sample room that comes with TwinSpace, in the evening, after tapping the ceiling light's symbol. Your twin looks like this, but it's your room.*

## What you need

- **Claude Code** (or another coding agent), running a model that can look at images. See [Which model?](#which-model) below.
- **Python 3**. Macs usually have it: if not, type `python3` once in Terminal and your Mac offers to install it. Nothing else to install, no API key, no sign-up.

## Make your twin

1. **Download** this folder: on GitHub click **Code → Download ZIP** and unzip it, or run `git clone https://github.com/ahmedk282005/twinspace.git`.
2. **Open it in Claude Code:** open Terminal, go into the folder (`cd twinspace`) and run `claude`.
3. **Say "make a twin of my room"** (or "of my office", "of the kitchen"). Claude opens a folder for your photos.
4. **Add your photos** to that folder (see the tips below) and tell Claude they're in. If you have a floor plan, add it too. With an iPhone Pro you can also [add a 3D scan](#got-an-iphone-pro-scan-the-room).
5. **Answer one question** about a measurement, if you know one. "I don't know" is fine.
6. Claude looks at the photos, builds the twin, takes pictures of it to check its own work against your photos, and **opens it in your browser**. A short tour shows you around (see [How to use your twin](#how-to-use-your-twin)).
7. **Use your room in the twin:** Claude makes every lamp, screen, radiator, fan and speaker it sees usable, smart or not. **Tap a device's round symbol** in 3D to switch it: the lamp goes on, the TV lights up, the blinds close. Every plant gets a plant sensor, and the twin tells you when a plant needs water. *For now this is pretend: it changes the twin, not your real devices.*
8. **Try changes in the Playground:** click **Playground** at the top. Move, turn, resize, recolour, duplicate, add or remove anything, even doors, windows and the walls' colour. Your room stays as it is. Tick the changes you like, press **Copy changes** and paste them to Claude: the ticked ones go into your room.
9. **Or ask Claude** in plain words ("the bed is against the other wall", "add a lamp next to the bed"). Claude puts the change into the Playground first, shows you, and only puts it into your room when you say yes.
10. **Optional:** Claude can put the twin into your Claude account as a private page. Open it in the Claude desktop app, click **Share → Install as app**, and your room opens from the Dock like any app.

The twin is one file, `spaces/<your room>/twin.html`. Double-click it any time, keep it, or send it to a friend. It works without internet. Add `#plan` or `#inside` to its address to open it straight in that view. To change it later, open Claude Code in the folder again and say "improve my twin".

Next to it is `floorplan.svg`, a printable floor plan with every wall's length and a numbered list of the furniture:

<img src="docs/sample-floorplan.png" alt="The sample room's floor plan" width="320">

## How to use your twin

- **Turn** the room by dragging, **zoom** with the scroll wheel or two fingers. Pressing **3D** (top left) again puts it back where it started.
- **Click** furniture, a door or a window to see its size and where it is.
- **Tap a round symbol** to use a device. The **Devices** tab opens on that device, with more: brightness for a lamp, the temperature for a radiator, how far the blinds are down. A thermostat or sensor isn't switched, only shown.
- **Plants:** each plant has a plant sensor. When the soil gets dry, its leaves turn yellow, its symbol turns red and the twin says "Monstera needs water". Press **Watered** after watering. You set how dry each plant may get (a cactus wants less than a fern). *Pretend for now:* the soil dries much faster than in real life, so you can see it work.
- **The view buttons** (top left of the 3D view): **3D**, **From above** (a floor plan) and **Inside** (the view from the doorway); **Sizes** writes each wall's length on the floor, so you can check it with a tape measure, and **Evening** turns the sky dark so the lamps light the room.
- The tabs on the right: **Room** (everything in it, with a search), **Devices**, and in the Playground **Edit** (the tools for trying changes). The panel shows the short version first: click a device's name for its slider, colours and the last hour, and open a folded section (›) for more. The twin remembers which ones you keep open.
- **Settings** (the gear, top right): metres, centimetres or feet and inches, light or dark, which labels to show, and soft shadows (turn them off if the twin feels slow).
- The buttons at the top right of the 3D view: **Measure** between any two points, **Picture** saves the view as an image, **Full screen**, and **Help** with the tour and the keyboard shortcuts. The room keeps working during the tour, so you can try each step as you go.
- **In the Playground:** drag furniture, use the arrow keys (Shift for 1 cm steps), R to turn, Delete to remove, Cmd/Ctrl + D to duplicate and Cmd/Ctrl + Z to undo.

![The Playground in the light theme, with the desk selected: turn, duplicate and remove buttons, its colours, and its size and position folded away](docs/sample-playground.png)

## Got an iPhone Pro? Scan the room

iPhone Pros from the **iPhone 12 Pro** on (not the plain, Plus, Air or SE models) and **iPad Pros from 2020** on have a LiDAR scanner: they can measure a whole room in 3D. Check whether yours is one of them in [Apple's list of models with a LiDAR Scanner](https://support.apple.com/guide/iphone/aside/iphc07537a89/ios).

A scan gives Claude the exact size of the room, the ceiling height, and where the doors and windows are along each wall: better than any estimate from photos. You still take the photos, because Claude needs them to see what each thing is.

1. Install a scanning app. **We recommend [3d Scanner App](https://apps.apple.com/app/id1419913995)**: free, no account, and the scan stays on your phone.
   - [Scaniverse](https://apps.apple.com/app/id1541433223) works too: free, also on the phone.
   - [Polycam](https://apps.apple.com/app/id1532482376) makes beautiful scans, but its free version doesn't export OBJ, which TwinSpace needs.
2. Choose its room or LiDAR mode. Turn the lights on, then walk slowly along the walls, pointing at the floor, the walls and a bit of the ceiling. Get close to the door and the windows.
3. **Export the scan as OBJ** (Share or Export → OBJ) and send it to your computer (AirDrop, or email it to yourself).
4. Put the `.obj` file in your room's `scan` folder (Claude tells you where) together with the photos.

TwinSpace reads only the scan's shape, never its colours or photos. It measures the room on your computer and draws a picture of it from above for Claude to look at.

**Android, or an iPhone without "Pro"?** Android phones don't have a LiDAR scanner, and neither do the other iPhones. Apps like Scaniverse can still make a 3D model from photos, but its sizes are often off, so it helps less than one real measurement. Your photos alone work fine. For that one measurement, the iPhone's **Measure** app (on every recent iPhone) is good enough if you have no tape measure.

## Photo tips

- **4 to 12 photos.** Stand in each corner and photograph the opposite corner, then take one photo of each wall.
- **Daylight or the lights on.** Make sure the door is in at least one photo.
- Straight from your phone is fine, including iPhone HEIC photos.
- **A floor plan or a 3D scan helps most.** A drawing, a PDF or a photo of a plan (for example from your rental contract), or a [scan from an iPhone Pro](#got-an-iphone-pro-scan-the-room), gives Claude the exact room size.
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

- Your photos, floor plan and scan stay in your folder. The only place they go is your own Claude conversation, just as when you show Claude any picture. TwinSpace has no server of its own.
- From a 3D scan, Claude only sees a grey picture of the room from above, made on your computer: no colours, no photos.
- Git ignores your rooms, so they're never committed or pushed.
- If you choose to make it an app, only the 3D model (room size and furniture) goes into your Claude account, never your photos or plan. It stays private unless you share it.

## Limits

- **Straight walls only**, one room per twin. L-shaped rooms, niches and chimney breasts work, but angled walls and sloped ceilings (attic rooms) are simplified to the nearest shape with straight walls. A floor plan helps Claude get an unusual shape right.
- **Sizes are estimates** unless you give a measurement, a floor plan or a 3D scan.
- **Smart devices are pretend for now:** switching them in the twin doesn't reach the real ones yet, and the sensor readings are made up. Connecting real devices comes later.
- **Furniture is drawn simply:** a bed looks like a bed and a wardrobe like a wardrobe, but not like *your* bed. Small things (clothes, cables, things on the desk) are left out.

## For developers

How it works: Claude follows the [`build-twin` skill](.claude/skills/build-twin/SKILL.md), writes `scene.json` (the room as data), and [`tools/twin.py`](tools/twin.py) checks it and inserts it into the [viewer](viewer/template.html) to make `twin.html`. [SPEC.md](SPEC.md) is the contract, [CLAUDE.md](CLAUDE.md) the project context, [PROMPTS.md](PROMPTS.md) how it was built step by step, and [docs/progress.md](docs/progress.md) the build log. Tests: `python3 -m unittest` (add `TWIN_VIEWER_TESTS=1` to also open unusual rooms in headless Chrome). Other agents: see [AGENTS.md](AGENTS.md).

## License

MIT, see [LICENSE](LICENSE).
