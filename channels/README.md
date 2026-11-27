# Channels

One JSON file per channel. The renderer reads it with `CHANNEL_CONFIG=channels/<slug>.json`.
Everything a channel needs is here: name, the Google account it lives on, voice, brand colours,
shot cadence, footage folder, music bed, disclaimer and publishing defaults.
All channels share the same rules in `docs/PRODUCTION_RULES.md`.

## Add a channel (about 10 minutes)
1. Copy `_template.json` to `channels/<slug>.json` and fill it in: name, email, niche, voice,
   brand colours, footage folder, music (track + artist from the YouTube Audio Library).
2. Verify the YouTube handle is free before the name goes on any end card.
3. Create `footage/<slug>/` and download the clips for that channel's first video.
4. Render: `CHANNEL_CONFIG=channels/<slug>.json python3 src/build_pro3.py chips|chunk K|final`.
5. Music is per channel: `assets/music-<slug>.mp3`. If the file is missing the build renders
   voice-only and says so; it never silently uses another channel's track.

## Rules that are per channel vs shared
- Per channel: name, email, niche, audience, voice, brand colours, music bed, footage folder,
  publishing defaults.
- Shared (docs/PRODUCTION_RULES.md): runtime maths, hook, on-screen numbers, disclaimer wording,
  footage rules, shot cadence, delivery checklist.

## Current channels
| slug | name | account | niche | status |
|---|---|---|---|---|
| the-calm-balance | The Calm Balance | Mimostafa220@gmail.com | personal_finance | video 1 in production |
