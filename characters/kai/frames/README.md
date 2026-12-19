# Frames

One directory per shot composition, named exactly as the frame is named in the brief:
`characters/kai/frames/<frame-name>/`.

A frame directory holds the frame image the artist sends, and later the shot line that
uses it. Nothing is committed here until the frame arrives with its name; the directory
existing is not a placeholder for a guess.

    characters/kai/frames/
      README.md
      <frame-name>/
        <frame-name>.jpg     the composition image, as sent
        shot.json            the shot line that renders it (pose, camera from/to, seconds)

The renderer does not read this directory. A frame is a composition reference for the
shot list; the poses it shows live in `characters/kai/poses/`.
