# Eight-piece part cards

One card is one pose: a single image, 2048x1152, plain white or transparent background,
blank face, with the eight pieces laid out apart and never touching.

    head   torso   near upper arm   near forearm with hand
    far upper arm   far forearm with hand   near whole leg   far whole leg

## Cut a card

    python3 rig/partcard.py cut --card path/to/card.png --character kai

Writes `characters/<character>/parts/<card-file-stem>/`:

    head.png  torso.png  near_upper_arm.png  near_forearm.png
    far_upper_arm.png  far_forearm.png  near_leg.png  far_leg.png
    manifest.json    the boxes, areas, how each name was chosen, any problem
    labelled.png     the card with each piece boxed and named, for eyeballing
    card.png         a copy of the source card

That folder is the entire input to the assembler. Mira and Lina need no new code: point
`--character` at them and drop their cards in the same shape under
`characters/mira/parts/` and `characters/lina/parts/`.

## What the cutter decides, and what it refuses

Background is the alpha channel when the card has one, otherwise anything darker than
246 in any channel. Specks under 200 px are dropped, and boxes that overlap outright are
merged back into one piece. The card must resolve into exactly eight pieces.

Names come from area and shape, in this order:

1. `torso` is the largest piece.
2. `near_leg` and `far_leg` are the two longest pieces (height/width), provided both are
   at least 1.8. They are ordered by x, left first.
3. `head` is the largest piece left, provided its width/height is between 0.55 and 1.7.
4. The four remaining pieces are arms: the two with the higher height/width are the
   forearms, the other two the upper arms. That split must be clear (the forearm pair at
   least 1.25x the upper-arm pair), or it is reported.
5. Within each arm pair, `near` is the larger piece.

If any of that fails, the cutter writes the folder anyway, marks `resolved: false` in the
manifest, prints the reason, and exits 3. It never invents a name. The assembler refuses
an unresolved manifest unless you pass `--force`.

## A card carries its own pose

Each card is one drawn pose, so `cut --pose seated` records the pose in the manifest and
`assemble` uses it by default. Pieces are placed at their joints and are **never rotated**:
the sleeve's own angle is the pose, and only the joint placement is the assembler's. A card
whose legs are drawn bent is a seated card and assembles as seated. Angles still exist in
poses.json for a deliberate retake; they default to zero.

Joints are measured on the pieces: the head joins at the torso's neck opening (the hole
nearest the torso's top and closest to its centre, never the biggest hole, since a hood
cavity is bigger than a neck), falling back to the largest patch of neck skin when the
collar is drawn open; the head's own anchor is its chin, the lowest skin on the piece; arms
join at the torso's silhouette edge, the forearm at the upper arm's own lower end; legs join
at the torso's bottom edge.

## Assemble a still

    python3 rig/partcard.py assemble --parts characters/kai/parts/<card> --pose stand --out still.png

Poses live in `characters/<character>/parts/poses.json` (created on first use): an angle
per joint, in degrees, plus `torso` and `head`. Add a pose by adding a line of angles; no
code changes. The joints are fractions of each piece's own box (`ANCHORS` and `JOINTS` in
`rig/partcard.py`), so a card from another character works without retuning.

## Scale

One character, one scale. The first `assemble` fits the scale on the **stand** pose and writes
`characters/<character>/parts/scale.json`; every later pose of that character reuses it and
never re-fits, so a stand shot and a point shot are the same size on screen. When a pose is
wider or taller than the frame at that scale, the canvas grows around the figure and the run
prints the canvas size it used. The figure is never shrunk to fit, and the sole line stays put.
`--relock-scale` re-fits on stand and overwrites the file, for when a character's card changes.

This is a still-pose tool. Animation still comes from the pose sequences and the walk rig.
