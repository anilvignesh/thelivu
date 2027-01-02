# Bloodshot trial (not wired into the live pipeline)

A remake of 4.58 s to 16.74 s of the paddy audit reel in [Bloodshot](https://github.com/anomalyco/bloodshot) 0.1.0, to compare it with HyperFrames (`../collage`).

- `make_assets.py` makes the fonts and pictures. It needs the reel's `scene-files` folder copied to `s/` (pip `fonttools brotli pillow numpy`) and writes to `assets/`.
- Copy `assets/` to `assets/paddy_count/` and `paddy_count.blood` to `src/examples/flagship/` in a Bloodshot checkout, then run `./scripts/bloodshot build paddy_count`. Ubuntu 24.04 needs `clang-19` (`BLOOD_CC`), because its default clang 18 lacks `#embed`.
- Render with `--no-verify`. The checker's remaining warnings are captions that appear suddenly on purpose, and one fast slide.

Learned on Linux: shapes (`fill_polygon`, `DisplayLine`) get no edge smoothing, so draw lettering with `draw_text`. Each layer is costly: one per falling sack took about 13 s a frame on a software renderer, all in one layer under 1 s. A frame holds at most 64 images and 64 layers.
