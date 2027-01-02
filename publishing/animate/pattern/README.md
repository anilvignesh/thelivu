# The simple reel

One presentation for every automatic reel, in the Light look (rules: `../collage/looks/LIGHT.md`). Always five screens:
hook, key number, the document, who it affects, the name. Only words, numbers and pictures change. Status: an example for Vignesh to judge. Not wired to the reel machine.

1. Copy `gujarat.json` and change it. `subject` and `light` are points in a 768 px wide picture; `lines` are boxes in PDF points from `pdftotext -bbox-layout`; `off` is how many of the 100 lights go out on the `cue` word (leave it out when the number is not a share).
2. Put the pictures, the page (`pdftoppm -r 300`) and the fonts in `out/a`, and `gsap.min.js` in `out`.
3. `python3 build.py story.json out`, then `python3 score.py out [voice.wav]`, then `npx hyperframes render out -o reel.mp4`.

Still to do: real narration times (`words`), a version of screen 3 for stories with no PDF, and a converter from `story.json`, whose statements the fact check reads.
