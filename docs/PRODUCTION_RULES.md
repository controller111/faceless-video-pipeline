# Production rules - The Calm Balance

Permanent rules for every video in this pipeline. Source: Muse's visual review of Video 1
(forwarded by Mohamed, 2026-11-27), plus Mohamed's own instruction on that day to carry the
fixes out and fix them into the whole production line. When a rule here conflicts with an older
note, this file wins.

## 1. Runtime is calculated, never estimated
- Runtime = words / words-per-minute. Plan at 140-150 wpm.
- 8:45 needs about 1,250 words. Run `python3 src/check_script.py inputs/video1/script.txt`
  before recording and read the expected runtime it prints.
- If the script cannot support the target runtime, write more script. Never speed the voice up
  to hit a runtime: the read stays calm at -10% (about 124 wpm).

## 2. Hook
- The shock total ($22,887 on Video 1) is on screen inside the first 30 seconds, on the cue
  where the voice says it.
- The opening balance number is on screen in the first 2 seconds.

## 3. On-screen numbers
- Every money number the voice says is on screen at the cue where it is said. If the voice says
  it, the screen shows it.
- Never an arrow between two different things: "$2,727 -> $7,091" reads as one turning into the
  other. Use separate labeled lines: "Paid in year 1: $2,727" / "Balance left: $7,091".
- When a payment splits, show all three parts: the payment, the interest, the principal.
- Years carry the decimal when the math has one: 23.4 years, 3.2 years, 6.8 years.
- Rounded in speech, exact on screen: the voice may say "about $6,600"; the screen shows $6,632.

## 4. Disclaimer (exact string, em dash)
`Education only — not financial advice`
End card and description also carry: `Example: $8,000 at 24% APR. Your card's terms may differ.`

## 5. Footage
- Never a dated calendar or planner (2024, 2025...) in a current video. Undated month pages or
  grids only.
- No real card brands: no Mastercard circles, no Amex, no Visa marks. Generic cards only, and
  check the frame at full size before a clip is committed.
- No comic clips, no faces in distress played for a joke.
- Free sources only (Pexels, Pixabay).
- A new shot every 3-5 seconds; the whole video averages 4.5 seconds or less. Two to four
  thematically matched clips per beat, and the same clip never repeats within 60 seconds.

## 6. Music (chosen by Muse, 2026-11-27)
- Signature track, one per series, never changed between videos: **"Falling Snow" by Aakash Gandhi**,
  from the official YouTube Audio Library (free, cleared for monetized YouTube, no attribution required).
- Backups only if it does not fit a video: "Kiss The Sky" (Aakash Gandhi), "A Stroll Alone" (Everet Almond).
- Where it comes from: studio.youtube.com -> Audio Library -> search "Falling Snow" -> download MP3.
  It needs a signed-in Google account that has a YouTube channel; without one the MP3 cannot be fetched.
- Mix: looped across the whole video, volume 0.06 (about -24 dB, Muse's 10-15%), fade in 1.5s at the
  start and fade out 2s at the end, and never above about 20% under the end card. The voice always
  stays clearly on top; check with `volumedetect` that the mix's mean volume is within 1 dB of the
  voice-only mix and that max_volume stays below 0 dB.
- Optional description line: `Music: Falling Snow by Aakash Gandhi (YouTube Audio Library)`.
- Never a commercial or copyrighted track: it risks a claim and demonetization.
- Implementation: `src/build_pro3.py` mixes it per chunk from `assets/music.mp3` (env `MUSIC_FILE`,
  `MUSIC_VOL`). If the file is missing the build still renders, voice only, and says so.

## 7. Channel name
- The channel name is not hard-coded anywhere until Mohamed confirms it and the YouTube handle
  is verified available. It lives in `config.json` as `channel_name`; drafts he has not confirmed
  use `[CHANNEL NAME]`.

## 8. Delivery checklist (before anything goes to Mohamed)
- [ ] script word count vs target runtime checked with `src/check_script.py`
- [ ] every number the voice says appears on screen at its cue
- [ ] frames inspected at the hook, each money card and the end card; screenshots kept
- [ ] no dated calendar, no real card brand
- [ ] disclaimer exact, em dash
- [ ] audio levels measured (voice vs music)
- [ ] nothing uploaded or published - Mohamed approves publishing himself
