# Whole figures

One drawing per pose, drawn complete by the artist. Nothing is assembled: the drawing
is cut off its white background, scaled so its head matches the character's reference
head, planted on the clip frame, and the camera moves over it. This is the route the videos are made
with. The parts rig in `rig/partcard.py` stays as a capability and is not extended.

## Scale: by the head

Every drawing is scaled so its **head** matches the character's reference head, and the
figure height that falls out is whatever it is. The head is what the eye reads as the
character and what the camera goes close to; a body a little short in one shot is
invisible next to a head the wrong size.

`characters/<character>/figure.json` holds it:

- `head_px`: the reference head, hair included, as it sits on the frame. For Kai 255,
  which is what the drawing nearest the spec gives at the spec figure height 960.
- `figure_px`: the nominal figure height, 960. It is a sanity check on the result, not
  the scale.
- `canvas`, `top_of_hair_y`, `sole_y`, `centre_x`, `head_px`-related spec values: what
  the artist is drawing to, used by `spec` to report deltas.

The head is measured as the biggest hair mass plus the face skin it touches, so it does
not depend on the pose, on where the figure sits in the drawing, or on which way up it
is. A lying figure measures the same way as a standing one.

A drawing is then rendered at `figure_px * head_px / head_drawn`, printed as: head drawn,
scale, head on the frame, figure height on the frame. Both numbers go in every report so
the spread across drawings is visible.

## Commands

    python3 rig/wholefigure.py still --drawing pose.png --out still.png
    python3 rig/wholefigure.py still --drawing pose.png --out still.png --camera 1.55,0.5,0.46
    python3 rig/wholefigure.py still --drawing card.png --region 995,0,1450,830 --drop-small 0.005
    python3 rig/wholefigure.py face  --drawing talk.png --figure characters/kai/figure.json
    python3 rig/wholefigure.py spec  --drawing pose.png
    python3 rig/wholefigure.py still --drawing pose.png --head-px 255 --out still.png
    python3 rig/wholefigure.py clip  --shots shots.json --out clip.mp4

- `--region x0,y0,x1,y1` cuts one figure out of a sheet first.
- `--drop-small F` drops ink masses under that fraction of the largest, for a cell label.
- `--margin N` keeps N px of white either side of the figure. That margin is what a pan
  travels through: at zoom 1.0 the camera can move by (canvas width - frame width) px.
- `--camera zoom,cx,cy` is a static framing: zoom 1.0 is the whole frame, 1.3 is a
  third closer, cx/cy is the crop's centre as fractions of the frame.
- `--figure-height` defaults to the character's `figure_px` (960).

## Cutting

The background is white that reaches the border, not white anywhere: interior white (a
tee, a shoe, an eye white) stays part of the figure. The ink's own bounding box is the
figure, so the cut never depends on a card's layout or on the drawing being centred. The
figure is scaled so its ink is `figure_px` tall and planted with its lowest ink on the
sole line (0.955 of the frame height), centred horizontally. The frame grows rather than
the figure shrinking.

## Where the figure sits

An upright figure stands on the sole line, so every standing shot shares a floor and the
figure keeps the same relationship to the bottom of the frame. A figure wider than it is
tall is a lying or horizontal pose; pinning that to the sole line would leave most of a
vertical frame empty above it, so it is centred in the canvas instead. The anchor and the
`cy` it produced are printed and stored in the report, the same way the scale is: upright
poses report `anchor sole`, a lying pose reports `anchor centre, cy 0.500`.

## Camera and the shot list

The frame is fixed at 942x1672, the vertical video format. The figure is planted at its
figure height and the camera is what frames the shot.

A shot is a line of data: a pose, a camera start and end, and seconds. Nothing in the
renderer knows a pose by name.

    {"frame": [942, 1672], "fps": 24, "figure_height": 960,
     "poses": {
       "stand":  {"drawing": "poses/stand.png"},
       "walk_a": {"drawing": "strip.png", "region": [995, 0, 1450, 830],
                  "drop_small": 0.005, "native": true}
     },
     "shots": [
       {"pose": "stand",  "seconds": 2.0, "from": [1.0, 0.5, 0.5], "to": [1.15, 0.5, 0.42]},
       {"pose": "walk_a", "seconds": 1.5, "from": [1.0, 0.5, 0.5]}
     ]}

- `from` and `to` are `[zoom, cx, cy]`: zoom 1.0 is the whole frame, 1.3 is a third
  closer, cx/cy is the crop's centre as a fraction of the frame. Omit `to` to hold.
- A pose entry carries the drawing and, if it needs them, `region`, `drop_small`,
  `head_px`, `figure_height`, `native` and the face settings. A shot overrides any of them.
  `head_px` is the normal sizing: the figure is scaled so its head is that tall.
- `"native": true` renders the figure at its own drawn height, so nothing is upscaled.
- Rendering a figure taller than it is drawn prints the upscale factor rather than
  silently softening it. The walk strip is 770 px tall and stays at 770.
- `camera` with explicit `{t, zoom, x, y}` keys is still accepted for a move with more
  than two points. Keys are eased with a smoothstep, and the crop never leaves the canvas.
- cx and cy are fractions of the **canvas**, so a canvas wider than the frame is what
  gives a pan somewhere to go. A lying figure that overruns the frame gets its margin
  from the pose (`"margin": 61` gives 180 px of travel), and the shot pans across it at
  zoom 1.0 so nothing resamples.

## The face on a blank talking drawing

`--face sheet.png` places the character's eye pair and one mouth inside a face box.
Without `--face-box` the box is fitted from the drawing: the largest skin area starting
in the top 45% of the ink, then the parts rig's chin rule on that blob. `face` prints
the box and the derived eye and mouth numbers without rendering, which is the report to
give before rendering. `--face-box x0,y0,x1,y1` overrides it, in the drawing's own pixels.

The fractions default to the parts rig's (`eye_cx 0.48, eye_cy 0.40, eye_w 0.60,
mouth_cx 0.64, mouth_cy 0.71, mouth_w 0.22`) and are per drawing: `mouth_cx 0.64` was
tuned for a head turned to one side and puts the mouth on the cheek on a frontal face.
A patch of sheet pixels always carries the sheet's skin and its own line weight, which
is what shows at close range. Face parts drawn at the size they will be seen is the only
thing that survives a tight close-up.

## Check a drawing against the spec

`spec` prints the drawing's ink box, figure height, hair top, sole row, centre x and the
face skin box, each against `figure.json` with the delta. Nothing is corrected silently.

## Film: sequences of frames

`wholefigure.py film --shots <spec.json> --out <mp4>` renders a film of frame sequences
straight to H.264 through a pipe, silent, on a white canvas. A spec is sections of cues:

    {"canvas": [1920, 1080], "fps": 30, "seconds": 59.5, "ground": 1030,
     "sections": [
       {"name": "walk", "t0": 8.5, "t1": 17.0, "cues": [
         {"seq": ["../frames/walk_side/01.jpg", "..."], "rate": 8, "h": 960,
          "x": -120, "x1": 2040}]},
       {"name": "sit", "t0": 42.5, "t1": 51.0, "cues": [
         {"seq": ["..."], "rate": 2.4, "head": 255, "t1": 45.0},
         {"src": "../poses/03_sit.jpg", "head": 255, "t0": 45.0}]}]}

A cue is a drawing, or a `seq` of drawings shown at `rate` drawings per second, held across
its window. `h` is the figure's ink height in px and `head` is the head height in px (the
same rule `still` uses); both interpolate to `h1` / `head1` across the window, which is how
a push is written. `x` is the centre in px and interpolates to `x1`, which is how a walk
crosses the frame. `alpha` / `alpha1` fade a cue in or out. `ground` is the sole line: every
cue that does not set `ground: false` stands on it, so every drawing in the film shares one
floor. A cue may set its own `t0` / `t1` inside its section.

Nothing in the film command knows which pose it is rendering. A push, a walk across, a
cross-fade and a held drawing are all the same line of data.
