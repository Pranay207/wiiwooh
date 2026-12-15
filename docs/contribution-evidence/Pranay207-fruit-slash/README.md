# Fruit Slash asset evidence — Pranay207

This evidence bundle is separate from the asset-only PR for wiiwooh issue #54.
The PR adds 25 files solely under `apps/web/public/assets/fruit-slash/`.

- `preview.jpg` is a genuine browser capture of all eighteen exported sprites.
- `review-sheet.jpg` also shows the backdrop and five audio controls.
- `audition.mp3` plays slice, bomb, miss, tick, and round-end, with short gaps.
- `asset-validation.json` records dimensions, alpha gutters, exact cut-face
  reconstruction, file sizes, decoded PCM peaks and clipping checks.
- `browser-validation.json` records actual image loads and muted browser
  playback ending without media errors. It is not a subjective listening claim.
- `pack-manifest.json` lists exported files and hashes.
- `source-provenance.json` lists the actual source URLs and downloaded hashes.
- `build-pack.py` and `validate-pack.py` contain the preparation and checks.

## Reproduction

Use Python 3.11+, NumPy, Pillow for validation, and FFmpeg with libopus.
Download the source files named in `source-provenance.json`. Unzip the bomb
archive into `explosive-thekingphoenix/` and the particle archive into `Pix/`.
Keep `Fruits_1.png`, `Slices.png`, and `spr_wood_texture_0.png` beside those folders.

Run `build-pack.py` with `--sources`, `--out`, `--scratch`, and `--ffmpeg` paths.
The output path must end in `public/assets/fruit-slash`. Run `validate-pack.py`
with `--pack`, `--sources`, `--manifest`, `--ffmpeg`, and `--report` paths.
See `LICENSE-ASSETS.md` in the asset pack for file-by-file credits and CC0 terms.

The artwork is curated from credited CC0 sources. The five sounds are original
procedural synthesis using seeded noise and sine/chirp envelopes. No game
integration or live gameplay demonstration is claimed by this asset review.
