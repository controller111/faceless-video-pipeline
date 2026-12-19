# Frames

One directory per frame set, named exactly as the set is named in the brief:
`characters/kai/frames/<frame-name>/`. Each holds the jpgs as sent, a `manifest.json` of
measurements taken off those jpgs, and later the shot line that uses them.

    characters/kai/frames/
      README.md
      walk_side/   01-08.jpg + manifest.json
      walk_back/   01-08.jpg + manifest.json
      arm_raise/   01-08.jpg + manifest.json
      point/       01-08.jpg + manifest.json
      talk_point/  01-04.jpg + manifest.json
      _unsorted/   batch2_01-10, batch3_01-09  (sent without names, stored as they came)

`_unsorted` is the batch from the frame zip that arrived with no frame name. It is stored
under the name the zip gave it and nothing in it is named: naming is the artist's. Four of
its drawings (batch2_01-04) are the descent that makes the sitting shot read as movement,
so the film spec points at them there.

## What the manifest records

Per frame, measured off the sent jpg: the ink box, the head box (biggest hair mass plus the
face skin it touches) and the head width and height in the drawing's own pixels. Then the
two scales the renderer can use: `scale_to_head_255` and the figure height that falls out
of it, and `head_px_at_figure_960`, the head that falls out of holding the figure height.

## Which scale the film uses

Every frame in these batches is drawn at the same ink height, 952-971 px, and the head is
not: the head measures 225-281 px wide across the sets, so head-matching each set would
make the back-view walk figure 19% taller than the side walk one, and head-matching each
frame would make a single walk frame pop 10% against its neighbours. The film therefore
holds the figure at 960 px for upright drawings and matches the head at 255 px only for
bent and lying ones, where figure height is not comparable anyway. The numbers are in each
manifest so the trade is visible rather than hidden.

## The film

`characters/kai/films/test-film.json` is the film: sections of cues, each cue a drawing or
a sequence of drawings held across a window with size and position interpolated. Render it
with `python3 rig/wholefigure.py film --shots characters/kai/films/test-film.json --out
out/test-film.mp4`. The mp4 is a build artifact and is not committed.
