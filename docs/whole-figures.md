# Whole figures

One drawing per pose, drawn complete by the artist. Nothing is assembled: the drawing
is cut off its white background, scaled to the character's figure height, planted on
the clip frame, and the camera moves over it. This is the route the videos are made
with. The parts rig in `rig/partcard.py` stays as a capability and is not extended.

## The drawing spec

Per the artist's brief: canvas 2048x1152, plain white, figure 960 px tall, sole line
at y=1090, top of hair at y=130, head 220 px tall and 190 px wide, figure centred at
x=1024, the same body angle in every drawing, identical size in all of them.

`characters/<character>/figure.json` holds that number for the route. It is a second
scale on purpose: `characters/<character>/parts/scale.json` is the parts lock and is
never read or written by this route. A drawing made to the spec renders at 1.0 with no
resampling.

## Commands

    python3 rig/wholefigure.py still --drawing pose.png --out still.png
    python3 rig/wholefigure.py still --drawing pose.png --out still.png --camera 1.55,0.5,0.46
    python3 rig/wholefigure.py still --drawing card.png --region 995,0,1450,830 --drop-small 0.005
    python3 rig/wholefigure.py face  --drawing talk.png --figure characters/kai/figure.json
    python3 rig/wholefigure.py spec  --drawing pose.png
    python3 rig/wholefigure.py clip  --shots shots.json --out clip.mp4

- `--region x0,y0,x1,y1` cuts one figure out of a sheet first.
- `--drop-small F` drops ink masses under that fraction of the largest, for a cell label.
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
  `figure_height`, `native` and the face settings. A shot overrides any of them.
- `"native": true` renders the figure at its own drawn height, so nothing is upscaled.
- Rendering a figure taller than it is drawn prints the upscale factor rather than
  silently softening it. The walk strip is 770 px tall and stays at 770.
- `camera` with explicit `{t, zoom, x, y}` keys is still accepted for a move with more
  than two points. Keys are eased with a smoothstep, and the crop never leaves the frame.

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
