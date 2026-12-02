# Model tests

Which model makes a good twin? Each run below started from scratch in headless Claude Code with the same prompt,
the same 9 phone photos of Ahmed's room, and no floor plan or measurement, using the skill as of commit 6729705.

**Reference:** Ahmed's twin after his own corrections (room 2.8 × 4.6 m, 13 objects). It's checked by eye, not
measured with a tape yet, so the room sizes below are compared with a reference that is itself an estimate.
"Facing" counts the 9 main pieces (desk, monitor, chair, sofa, wardrobe, bookcase, bed, pull-up tower,
radiator) whose `rot` matches the reference.

| Model | Room (W × L × H) | Facing right | Mean position error | Missed | Time | Cost |
|---|---|---|---|---|---|---|
| Opus 5.5 | 2.8 × 4.5 × 2.5 | 9 / 9 | 0.12 m | nothing | 97 s | $0.71 |
| Sonnet 5.5 | 2.9 × 5.0 × 2.5 | 8 / 9 (bookcase) | 0.38 m | boxes on furniture | 72 s | $0.30 |
| Haiku 5.5 | 3.2 × 4.6 × 2.5 | 4 / 9 (desk, monitor, chair, bookcase, tower) | 0.38 m | small window by the desk, boxes | 80 s | $0.02 |

All three ran with 0 permission prompts and 0 warnings from `check`.

**So far:** Opus 5.5 recognisably rebuilds the room the first time. Sonnet 5.5 gets the layout right, but the room
is 40 cm too long and one piece is turned the wrong way, so the person needs a round of fixes. Haiku 5.5 turns
half the furniture the wrong way and misses a window: not recommended.

**Still to do (Ahmed, later):** compare with real tape measurements of the room, and test a second room (the kitchen).
