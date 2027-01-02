# Paper-collage reel (sample, not wired into the live pipeline)

One continuous camera move across a desk of paper cut-outs, all drawn in code. First sample: the Kerala paddy audit story (article 601).

- `art.js` draws the cut-outs and paper (SVG to PNG). `tpl.html` holds the scenes and camera (GSAP). `build.mjs` times every scene
  to the spoken words (`voice/words.json`, `voice/dur.json`; estimated when missing). `audio.py` synthesises music and effects from
  the scene cues and mixes the voice. `shot.cjs` takes stills and writes `cues.json`.
- Order: `art.js`, `build.mjs`, `shot.cjs 0`, `audio.py`, then `npx hyperframes render paddy`. A 61 s reel took 4 min 45 s on 4 cores.
- The scripts still use the sample's working folder (`/tmp/hf`) and need npm `hyperframes gsap @svg-maps/india playwright`, pip `numpy scipy`.
- Set `HYPERFRAMES_NO_TELEMETRY=1`. The Kerala outline comes from @svg-maps/india (CC BY 4.0), so a published reel must credit it.
- Every figure was typed from the published article, not run through the reel fact check yet.
