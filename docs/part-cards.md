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

## Animate a parts figure

    python3 rig/partcard.py animate --parts characters/kai/parts/stand-01 \
        --face characters/kai/source/face_sheet_v3.png \
        --audio characters/kai/source/line.mp3 --out out/stand_motion.mp4 \
        --face-box 120,145,245,292 --eye-cx 0.48 --eye-cy 0.40 --eye-w 0.60 \
        --mouth-cx 0.64 --mouth-cy 0.71 --mouth-w 0.22

A real part card's head is drawn blank, so the face comes from the character's face sheet: the
open eye pair, the closed lid and the mouths are cut from it the same way the drawn-figure rig
cuts them, and nothing is redrawn. `--face-box` is the skin area of that card's head above the
chin, in head-piece pixels; the fractions place the eye pair and the mouth inside it. Omit it and
the tool guesses the box from the head's own skin and prints what it used, which is worth
checking on a new card.

The mouth follows the line's loudness on the clip's own frame grid, with the same thresholds as
`scene_stand` (over 0.55 open, over 0.28 mid, else closed). That is loudness, not phonemes: no
lip sync of any language is claimed. Blinks are two-frame pairs at `--blinks` seconds. The torso,
both arms and the head shift together by `--sway-px`, the head by `--head-px` more; there is no
vertical motion, the legs never move, and the arms have no motion of their own. The figure is
rendered at the character's locked scale on the same frame size as the drawn-figure clips, with
the sole line at 0.955 of the height.
## Naming the pieces

A card's pieces are named by layout, with shape only as a check, because a real card's
proportions break shape alone: a leg carrying shorts, sock and shoe is nearly square while a
sleeve is the longest piece on the card.

- torso = the largest piece; head = the topmost piece above 15% of the torso's area.
- legs = the two pieces reaching lowest.
- arms = the four pieces left. Each forearm is paired with the upper arm whose x-centre is
  nearest, so a forearm goes with the sleeve above its own column. Near = the arm pair with the
  most total ink. Two forearms pairing to the same sleeve, or a sleeve with none, is reported as
  a problem instead of being forced into a name.

## Placing the joints

The elbow is an offset from the shoulder, taken from the upper arm's own top and bottom points
(rotated by that joint's angle), never a point in the piece's own space. A piece-space point puts
the forearm at the sleeve's offset inside its own image, which on a card with a wide layout drops
the forearm away from the cuff. The forearm keeps the angle it was drawn at; pieces are placed,
never rotated to fit.

Depth order per pose comes from `draw` in `poses.json`: far limbs, then the body, then near limbs,
then the head. For a stand that means the far arm behind the torso and the near arm in front of
it, so the near sleeve covers the torso's armhole instead of leaving it as a white hole.

## Six cards, 2026-12-19

| card | pieces | resolved | note |
| --- | --- | --- | --- |
| 3118 | 8 | yes | near sleeve leans inward 67 px, so the near hand lands over the front of the shorts |
| 3119 | 7 | no | shorts, both bent legs and both shoes are one connected piece |
| 3120 | 8 | yes | figure 432x1193 at the locked scale |
| 3121 | 8 | yes | white armhole sliver shows at the near shoulder |
| 3122 | 8 | no | one arm is sleeve+forearm in one piece, the other is sleeve then bare forearm |
| 3123 | 8 | no | jacket alone is smaller than a leg+shorts piece, so it cannot be picked as the torso |
