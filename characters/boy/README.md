# Boy character - drawing library and rig

Everything needed to build the boy character: the in-use drawings, the master pose card, and the
scripts that register, scale, composite and render them.

## Folders

- `drawings/` - the 41 in-use drawings, one file each, named `<drawing number>-<what it shows>.<ext>`.
  These are the originals as supplied. Do not edit them in place; a corrected drawing comes in as a
  new file and the old one is removed from this folder.
- `card/boy_master_pose_card.png` - the master pose card: 41 panels in four groups, every drawing at
  the same 216 px head width, on a common ground line.
- `rig/` - the build code.
  - `reg8b.py` - registers the eight walk drawings onto one body and writes the registered frames.
  - `turn3.py` - builds the head-turn clip: pastes head drawings onto a walk body on the collar row.
  - `card5.py` - rebuilds the master pose card from the drawings folder.
  - `eyestate.py` - eye-state variants.
  - `showcase3.py` - the pose table.
  The scripts expect the drawings in `/downloads/` and write rendered frames to `/tmp/`; change
  those two paths at the top of each script to point at this folder before running.

## The 216 px head width rule

Head width is measured across the face inside the head outline, hair excluded: the widest enclosed
white region inside the head, not the ink bounding box. Hair, ears and the nose all move the outer
edge, so the ink box is not used.

Every panel on the card and every frame in a clip is scaled so that measure comes out at 216 px.
That is what makes drawings of different capture sizes line up on the same body.

Two exceptions, both stated on the card itself:
- Turned heads are foreshortened in width, so they are normalised on face height instead, and the
  caption under those panels says "face height".
- A head drawn off-centre is still scaled on its own face width; the panel is then centred on that
  face, not on the ink box.

## Groups on the card

- A. Standard poses - old design, 19 drawings.
- B. Walk cycle - new design, 8 drawings in phase order.
- C. Head turn - new design, head only, 3 drawings, chin line marked.
- D. Face charts - old design, 11 drawings on one body, 2423 is the deadpan base state.

## Notes that are easy to get wrong

- Two designs are mixed on purpose: groups A and D are the old design (1314 x 1840 captures), B and
  C are the new design (1080 x 2268 captures, with the nose and ear). Never mix the two designs
  inside one clip.
- 2423 is the deadpan face state. Every other face is a variant of it.
- The laughing drawing is withdrawn and is not part of the library.
- Head turn ladder is body's own head -> 2552 -> 2544 -> 2532 and back. Drawing 2548 is not used.
- The mouth follows loudness only. No claim of lip sync is made for this character.
- There is no separate run cycle. The run is the walk played faster: the same eight walk
  drawings in the same phase order, with fewer frames held per pose. Do not draw, order or
  keep a separate set of run drawings.
- The walk cycle is eight poses at 3 frames per pose, 24 frames, exactly 1.000 s at 24 fps.
  It wraps cleanly: the pose 7 to pose 0 step is smaller than most of the other steps in the
  cycle, so there is no jump at the wrap.
