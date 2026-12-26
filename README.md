# dynasty

![dynasty proof sheet](docs/proof-sheet.png)

![dynasty demo](docs/demo.gif)

`dynasty` is a CPU-only engine for animated historical family trees, succession, and parallel dynasty timelines. It is built for history documentary titles: medallion portraits, reign arcs, marriage and rivalry edges, a live year scrubber, and export to H.264 MP4, GIF, PNG, and SVG.

Version **1.0.0** · MIT · Python 3.11+

## Install

```bash
pip install pillow pyyaml numpy
pip install -e .
```

FFmpeg must be on `PATH` for MP4 and GIF export.

## Quick start

```bash
dynasty --preset julio-claudian --mode split --theme dark-doc --aspect 16:9 --output rome.mp4
dynasty --preset tudors --mode tree --theme parchment --export-srt --output tudors.mp4
dynasty --preset tokugawa --mode timeline --theme royal-velvet --aspect 9:16 --output edo.mp4
```

Built-in presets:

| Preset | House | Span |
| --- | --- | --- |
| `julio-claudian` | Roman Empire | 27 BC – AD 68 |
| `tudors` | England | 1485–1603 |
| `tokugawa` | Tokugawa Shogunate | 1603–1868 |

## CLI

```text
dynasty [--preset ID | --file PATH] [--mode tree|timeline|split]
        [--theme parchment|royal-velvet|dark-doc|encyclopedia]
        [--aspect 16:9|9:16] [--fps N] [--duration SEC]
        [--font-scale F] [--grain F] [--audio [PATH]] [--export-srt]
        [--config FILE] [--output PATH]

dynasty preview-html --preset tudors --output preview.html
dynasty poster --preset tokugawa --theme encyclopedia --format png --output poster.png
dynasty poster --preset julio-claudian --format svg --output poster.svg
dynasty studio --host 127.0.0.1 --port 8771 --no-open
dynasty presets
```

`--audio` with no path synthesizes a low documentary bed. `--audio score.wav` muxes an existing file. `--export-srt` writes captions beside the movie.

Render defaults can live in TOML, YAML, or JSON (`dynasty.example.toml`).

## Genealogy format

Documents are YAML or JSON:

```yaml
id: example-house
title: Example House
start_year: 1500
end_year: 1600
people:
  - {id: founder, name: Founder, born: 1470, died: 1530, generation: 0, role: ruler}
  - {id: consort, name: Consort, born: 1475, died: 1540, generation: 0, role: consort}
relations:
  - {type: spouse, from: founder, to: consort, year: 1495}
  - {type: parent, from: founder, to: heir}
successions:
  - {ruler: founder, start: 1500, end: 1530, title: Sovereign}
edges:
  - {type: alliance, from: founder, to: consort, year: 1495}
parallel:
  - id: neighbor
    name: Neighbor Realm
    rulers:
      - {name: Rival, start: 1498, end: 1540}
events:
  - {year: 1500, title: Accession of the founder}
```

Edge types: `marriage`, `alliance`, `rivalry`, `usurpation`. Relation types: `parent`, `spouse`, `adopted`.

## Studio

```bash
dynasty studio --host 127.0.0.1 --port 8771
```

The local dark-mode studio serves a single-page controller: preset, mode, theme, year scrubber, and font scale. `POST /api/preview` returns a PNG still. **Copy CLI Command** writes the matching `dynasty` invocation.

## Animation

Each frame maps documentary time onto the house span. The tree expands as people are born, the active ruler is spotlighted, reign arcs fill, narrative edges appear in their year, parallel dynasties advance on the timeline, and the scrubber tracks the live year.

Themes: `parchment`, `royal-velvet`, `dark-doc`, `encyclopedia`.

Modes: `tree`, `timeline`, `split`.

## Output

- MP4: H.264, `yuv420p`, via FFmpeg
- GIF: FFmpeg `palettegen` / `paletteuse`
- PNG / SVG posters
- Optional SRT captions
- Self-contained HTML scrubber (`dynasty preview-html`)

## Development

```bash
pip install -e ".[dev]"
ruff check src tests
pytest
python scripts/build_docs.py
```

## License

MIT © proofgauge

## Replacing an existing export

For family tree PNG, SVG, SRT and movie files, choose a regular file in a writable directory with enough room for a new copy. The exporter prepares the replacement beside the destination. It only replaces the previous file after a successful write and a nonempty result. An intentionally empty SRT is permitted. Symlinks and directory destinations are rejected for these file outputs. A nonempty file can still contain invalid media.

When a movie requests an SRT, both files are prepared together. A failed movie rename restores the prior subtitle or removes a newly created one. The two renames are separate, so a power loss or simultaneous writer can still leave mismatched files.

Covered entry points include `write_png`, `write_svg`, `write_srt`, `export_mp4`, `export_gif`. Run `python -m pytest -q tests/test_output_commit.py` to exercise interrupted and successful writes.

## Interrupted exports

MP4 writers check frame dimensions and counts before publishing the output. A rendering exception or keyboard interrupt stops the encoder and leaves any existing export in place. Diagnostics go to a temporary file while frames are sent, so a full error pipe cannot block the render. Only the final 2 KiB are included in encoder errors. Allow space on the temporary volume for logs.

The video timeline controls the MP4 length. Short audio is padded with silence. Only the first audio stream is used, even if the input includes cover art or video.

## Rendering small details

Each theme and frame size uses a stable background seed. Separate Python processes now agree on the grain with the same settings, fonts and dependency versions. Short intervals snap to integer pixels when drawn, and compact timeline lanes scale their padding to avoid inverted bars.

### Encoder time limit

The streaming FFmpeg writer allows 300 seconds for each frame write and
another 300 seconds for the final flush and encoder exit. Rendering time
between writes does not consume this allowance. If the encoder stops reading
or fails to exit in time, the writer stops it and preserves the previous
output. The error identifies the frame or finalization step.

Set `DYNASTY_ENCODER_TIMEOUT` to a positive number of seconds up to 86400
before starting the process to change this limit. Slow storage and long
finalization steps may need a larger allowance. This setting applies to
the streaming writer only.
