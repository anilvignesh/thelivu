# Paper-collage reel (sample, not wired into the live pipeline)

One continuous camera move across a desk of paper cut-outs, all drawn in code. First sample: the Kerala paddy audit story (article 601).

- `art.js` draws the cut-outs and paper (SVG to PNG). `tpl.html` holds the scenes and camera (GSAP). `build.mjs` times every scene
  to the spoken words (`voice/words.json`, `voice/dur.json`; estimated when missing). `audio.py` synthesises music and effects from
  the scene cues and mixes the voice. `shot.cjs` takes stills and writes `cues.json`.
- Order: `art.js`, `build.mjs`, `shot.cjs 0`, `audio.py`, then `npx hyperframes render paddy`. A 61 s reel took 4 min 45 s on 4 cores.
- The scripts still use the sample's working folder (`/tmp/hf`) and need npm `hyperframes gsap @svg-maps/india playwright`, pip `numpy scipy`.
- Set `HYPERFRAMES_NO_TELEMETRY=1`. The Kerala outline comes from @svg-maps/india (CC BY 4.0), so a published reel must credit it.
- Every figure was typed from the published article, not run through the reel fact check yet.

## Flat version (`tpl.html`, January 2027)

`tpl.html` is now the flat, full-bleed version that follows the redesign mock-up (not approved yet); the paper collage is kept as `collage.html`.
Areas are drawn to scale: red stripes mean missing. It needs Archivo with the width axis and Anek Malayalam (both OFL, from Fontsource), and
`a/page41.png`, the last paragraph of page 41 of CAG Report No. 5 of 2026, which is not stored here. `chk.cjs` lists text that leaves the frame
or sits under the captions (entrances that slide in from the side are listed too, and are fine). Its figures were checked against the report's text;
the 64.5 kg yield is a claim from the article, not from the audit.

## Version 3 (photos, new opening and music)

`audio2.py` replaces `audio.py`: plucked strings, a low drone and drums, with an energy level per section taken from `build.mjs`. `credits.json` holds
the photo credits. The photos (`a/sacks.jpg`, `a/harvest.jpg`, `a/rice.jpg`, from Wikimedia Commons: Adat_Ombathumuri_Paadam_Thrissur_Photo1706.jpg,
Koythu-vayal.JPG, Boiled_Matta_Rice.jpg) and all voice recordings stay out of this public repository. `flat_v1.html` is the version before this one.

## Version 4 sound (recorded instruments)

`score.py` replaces `audio2.py`. It writes the score as MIDI per instrument, plays it with FluidSynth and the MuseScore General soundfont (recorded
instruments, MIT; `apt install fluidsynth musescore-general-soundfont`, `pip install mido`), adds small paper, grain and air effects, cleans the voice,
and sets the music a fixed distance under each spoken line. The picture is unchanged, so the new `mix.wav` is put onto the existing video with ffmpeg.
Loudness uses plain gain and a peak limiter, so quiet moments stay quiet.
