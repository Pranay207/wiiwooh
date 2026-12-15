"""Prepare the CC0 Fruit Slash pack from downloaded source art and synthesized SFX.

Requires Python 3.11+, NumPy, and FFmpeg with libopus. Art is extracted and
exported from CC0 sheets; it is not redrawn. See LICENSE-ASSETS.md for credits.
"""
import argparse
import hashlib
import json
import math
import subprocess
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--sources', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--scratch', type=Path, required=True)
    parser.add_argument('--ffmpeg', required=True)
    args = parser.parse_args()
    source = args.sources.resolve()
    out = args.out.resolve()
    scratch = args.scratch.resolve()
    assert out.parts[-3:] == ('public', 'assets', 'fruit-slash')
    scratch.mkdir(parents=True, exist_ok=True)
    (out / 'sprites').mkdir(parents=True, exist_ok=True)
    (out / 'audio').mkdir(parents=True, exist_ok=True)
    records = []
    jobs = []
    clear_transparent_rgb = (
        "format=gbrap,geq=r='if(gt(alpha(X,Y),0),r(X,Y),0)':"
        "g='if(gt(alpha(X,Y),0),g(X,Y),0)':"
        "b='if(gt(alpha(X,Y),0),b(X,Y),0)':a='alpha(X,Y)',format=rgba"
    )

    def ffmpeg(command):
        result = subprocess.run([args.ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error', '-y', *command], capture_output=True)
        if result.returncode:
            raise RuntimeError(result.stderr.decode('utf-8', errors='replace'))

    def png(relative, source_path, filters, credit, source_page, source_detail):
        target = (out / relative).resolve()
        assert target.is_relative_to(out)
        jobs.append((relative, source_path, filters))
        records.append({'path': relative, 'kind': 'sprite' if relative.startswith('sprites/') else 'background', 'author': credit, 'source_url': source_page, 'source_detail': source_detail, 'license': 'CC0-1.0'})

    fruits_url = 'https://opengameart.org/content/2d-fruits'
    fruit_specs = [
        ('apple', (0, 0), (0, 0)),
        ('pear', (32, 0), (0, 32)),
        ('lemon', (64, 0), (0, 64)),
        ('orange', (96, 0), (64, 64)),
        ('peach', (64, 64), (32, 192)),
    ]
    for index, (name, whole, face) in enumerate(fruit_specs, 1):
        x, y = whole
        png(f'sprites/fruit-{index}.png', source / 'Fruits_1.png', f'format=rgba,crop=32:32:{x}:{y},pad=40:40:4:4:color=black@0,scale=160:160:flags=neighbor', 'ScratchIO', fruits_url, f'Fruits_1.png, cell ({x}, {y}, 32, 32): {name}; 4px padding and 4x nearest-neighbour export')
        x, y = face
        for side, crop_x, pad_x in [('left', 0, 4), ('right', 16, 20)]:
            png(f'sprites/fruit-{index}-{side}.png', source / 'Slices.png', f'format=rgba,crop=32:32:{x}:{y},crop=16:32:{crop_x}:0,pad=40:40:{pad_x}:4:color=black@0,scale=160:160:flags=neighbor', 'ScratchIO', fruits_url, f'Slices.png, cut face ({x}, {y}, 32, 32): {name}, {side} 16px half; original centre retained on padded canvas; 4x nearest-neighbour export')
        reference = scratch / f'fruit-{index}-cut-reference.png'
        ffmpeg(['-i', str(source / 'Slices.png'), '-vf', f'format=rgba,crop=32:32:{x}:{y},pad=40:40:4:4:color=black@0,scale=160:160:flags=neighbor,' + clear_transparent_rgb, '-frames:v', '1', '-pix_fmt', 'rgba', '-compression_level', '9', '-update', '1', str(reference)])

    png('sprites/bomb.png', source / 'explosive-thekingphoenix/32x32/bomb_01.png', 'format=rgba,pad=40:40:4:4:color=black@0,scale=160:160:flags=neighbor', 'thekingphoenix; collected by AntumDeluge', 'https://opengameart.org/content/cc0-explosive-icons', 'explosive-thekingphoenix.zip / 32x32/bomb_01.png; 4px padding and 4x nearest-neighbour export')
    png('sprites/explosion.png', source / 'Pix/nicebang2d-1.png', 'format=rgba,crop=32:32:96:0,pad=40:40:4:4:color=black@0,scale=160:160:flags=neighbor', 'theidiotmachine', 'https://opengameart.org/content/lpc-explosions', 'Pix.zip / nicebang2d-1.png, frame 3 at (96, 0, 32, 32); 4px padding and 4x nearest-neighbour export')
    png('sprites/slash-trail.png', source / 'Pix/sparkles.png', 'format=rgba,crop=32:32:96:0,pad=40:40:4:4:color=black@0,scale=160:160:flags=neighbor', 'theidiotmachine', 'https://opengameart.org/content/lpc-explosions', 'Pix.zip / sparkles.png, frame 3 at (96, 0, 32, 32); used as the permitted hit-spark alternative; 4px padding and 4x nearest-neighbour export')
    png('background.png', source / 'spr_wood_texture_0.png', 'format=rgba,scale=64:64:flags=neighbor,loop=509:1:0,tile=30x17,crop=1920:1080:0:0', 'MystiqMiu', 'https://opengameart.org/content/seamless-wood-textures', 'spr_wood_texture_0.png; 4x nearest-neighbour export, repeated as 30x17 tiles and clipped to 1920x1080')

    def export(job):
        relative, input_path, filters = job
        assert input_path.is_file()
        ffmpeg(['-i', str(input_path), '-vf', filters + ',' + clear_transparent_rgb, '-frames:v', '1', '-pix_fmt', 'rgba', '-compression_level', '9', '-update', '1', str(out / relative)])
        return relative

    with ThreadPoolExecutor(max_workers=4) as pool:
        for relative in pool.map(export, jobs):
            print(json.dumps({'exported': relative}), flush=True)

    sample_rate = 48000
    rng = np.random.default_rng(54)

    def timeline(duration):
        return np.arange(round(duration * sample_rate), dtype=np.float64) / sample_rate

    def lowpass(signal, cutoff):
        coefficient = 1 - math.exp(-2 * math.pi * cutoff / sample_rate)
        result = np.empty_like(signal)
        previous = 0.0
        for i, value in enumerate(signal):
            previous += coefficient * (value - previous)
            result[i] = previous
        return result

    def chirp(t, start, end):
        slope = (end - start) / max(t[-1], 1 / sample_rate)
        return np.sin(2 * math.pi * (start * t + 0.5 * slope * t * t))

    sounds = []
    t = timeline(0.15)
    noise = rng.standard_normal(len(t))
    slice_wave = (noise - lowpass(noise, 1800)) * np.sin(math.pi * t / 0.15) ** 2
    sounds.append(('slice', slice_wave, '0.15s high-passed seeded-noise swish with a sine-squared envelope'))
    t = timeline(0.72)
    noise = lowpass(rng.standard_normal(len(t)), 1400)
    bomb_wave = (0.8 * noise + 0.48 * chirp(t, 105, 32)) * np.exp(-6.0 * t)
    sounds.append(('bomb', bomb_wave, '0.72s low-passed seeded noise plus a 105-to-32Hz downward chirp, exponential decay'))
    t = timeline(0.24)
    miss_wave = chirp(t, 420, 105) * np.exp(-13 * t) + 0.12 * lowpass(rng.standard_normal(len(t)), 800) * np.exp(-25 * t)
    sounds.append(('miss', miss_wave, '0.24s 420-to-105Hz falling chirp with a soft filtered-noise impact'))
    t = timeline(0.065)
    tick_wave = (np.sin(2 * math.pi * 1100 * t) + 0.24 * np.sin(2 * math.pi * 3300 * t)) * np.exp(-80 * t)
    sounds.append(('tick', tick_wave, '0.065s 1100Hz tick plus a 3300Hz harmonic and short exponential decay'))
    t = timeline(0.72)
    end_wave = np.zeros_like(t)
    for start, frequency in [(0.0, 523.251), (0.14, 659.255), (0.28, 783.991), (0.42, 1046.502)]:
        local = t - start
        mask = local >= 0
        part = local[mask]
        end_wave[mask] += (np.sin(2 * math.pi * frequency * part) + 0.2 * np.sin(2 * math.pi * frequency * 2 * part)) * np.exp(-12 * part) * np.minimum(1, part / 0.003)
    sounds.append(('round-end', end_wave, '0.72s original C5-E5-G5-C6 arpeggio, sine tones with a quiet octave harmonic and short decays'))

    audio_source = scratch / 'audio-source'
    audio_source.mkdir(exist_ok=True)
    for name, signal, recipe in sounds:
        signal = signal - signal.mean()
        attack = min(round(0.002 * sample_rate), len(signal) // 2)
        release = min(round(0.008 * sample_rate), len(signal) // 2)
        signal[:attack] *= np.linspace(0, 1, attack)
        signal[-release:] *= np.linspace(1, 0, release)
        peak = float(np.max(np.abs(signal)))
        assert peak > 0
        signal *= 10 ** (-6 / 20) / peak
        pcm = np.round(signal * 32767).astype('<i2')
        wav = audio_source / f'{name}.wav'
        with wave.open(str(wav), 'wb') as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(sample_rate)
            stream.writeframes(pcm.tobytes())
        relative = f'audio/{name}.ogg'
        ffmpeg(['-i', str(wav), '-map_metadata', '-1', '-c:a', 'libopus', '-b:a', '64k', '-vbr', 'on', '-application', 'audio', '-fflags', '+bitexact', '-flags:a', '+bitexact', '-metadata', 'artist=Pranay207', '-metadata', 'license=CC0-1.0', str(out / relative)])
        records.append({'path': relative, 'kind': 'audio', 'author': 'Pranay207', 'source_url': 'Original procedural synthesis for wiiwooh issue #54; no recorded samples', 'source_detail': recipe + '; zero-DC centring, 2ms/8ms edge fades, -6dBFS sample peak, mono 48kHz Ogg Opus at a 64kbps VBR target', 'license': 'CC0-1.0'})
        print(json.dumps({'exported': relative}), flush=True)

    license_text = '''# Fruit Slash asset credits

This pack was curated and prepared by [Pranay207](https://github.com/Pranay207)
for [wiiwooh issue #54](https://github.com/opencodeiiita/wiiwooh/issues/54).
Every distributed image and sound is listed below. Third-party art is CC0;
the original procedural sound effects are also dedicated under
[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).

## File-by-file sources

| File | Creator / source | License | Preparation |
| :--- | :--- | :--- | :--- |
'''
    for record in records:
        source_label = f"{record['author']} — [{record['source_url']}]({record['source_url']})" if record['source_url'].startswith('https://') else f"{record['author']} — {record['source_url']}"
        license_text += f"| `{record['path']}` | {source_label} | CC0-1.0 | {record['source_detail']} |\n"
    license_text += '''
## Dimensions and placement

- Fruit IDs: 1 apple, 2 pear, 3 lemon, 4 orange, 5 peach.
- All eighteen sprite PNGs use a transparent 160×160 canvas. They are exported
  from 32×32 source cells with a four-source-pixel gutter at 4× nearest-neighbour
  scale. Transparent RGB is cleared during export to avoid fringe colours.
- Each fruit's cut face is split at its vertical centre. The left and right
  textures retain the same canvas centre as the whole fruit; placing them at
  the same coordinates reconstructs the cut face before they move apart.
- `slash-trail.png` is a **hit spark**, the alternative allowed by the issue.
  `explosion.png` is a single explosion frame.
- `background.png` is an opaque 1920×1080 tiled pixel-wood backdrop.
- The five sounds are mono 48kHz Ogg Opus. Each filename has the exact stem
  requested by the issue: slice, bomb, miss, tick, and round-end.

## CC0 dedication for the original audio

To the extent permitted by law, Pranay207 waives copyright and related rights
in the original procedural sound effects in this pack under CC0 1.0.
Third-party artwork remains covered by its creators' CC0 dedications linked
in the source table. Credit is retained here for provenance.

The pack contains reusable assets; game code integration is a separate task.
'''
    (out / 'LICENSE-ASSETS.md').write_text(license_text, encoding='utf-8')
    for record in records:
        data = (out / record['path']).read_bytes()
        record.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    expected = {record['path'] for record in records} | {'LICENSE-ASSETS.md'}
    actual = {path.relative_to(out).as_posix() for path in out.rglob('*') if path.is_file()}
    assert actual == expected
    total = sum((out / relative).stat().st_size for relative in expected)
    assert total < 3 * 1024 * 1024
    report = {'issue': 54, 'fruit_names': [item[0] for item in fruit_specs], 'files': records, 'file_count_including_license': len(expected), 'pack_bytes': total, 'budget_bytes': 3 * 1024 * 1024}
    (scratch / 'pack-manifest.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({'file_count': len(expected), 'pack_bytes': total, 'manifest': str(scratch / 'pack-manifest.json')}), flush=True)


if __name__ == '__main__':
    main()
