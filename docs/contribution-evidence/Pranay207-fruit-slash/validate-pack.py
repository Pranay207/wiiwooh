"""Check the exported asset contract, alpha geometry, PCM quality and provenance."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--pack', type=Path, required=True)
    parser.add_argument('--sources', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--ffmpeg', required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    pack = args.pack.resolve()
    manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
    required = {f'sprites/fruit-{i}{suffix}.png' for i in range(1, 6) for suffix in ('', '-left', '-right')}
    required |= {'sprites/bomb.png', 'sprites/explosion.png', 'sprites/slash-trail.png', 'background.png', 'LICENSE-ASSETS.md'}
    required |= {f'audio/{name}.ogg' for name in ('slice', 'bomb', 'miss', 'tick', 'round-end')}
    actual = {p.relative_to(pack).as_posix() for p in pack.rglob('*') if p.is_file()}
    assert actual == required, {'missing': sorted(required - actual), 'extra': sorted(actual - required)}
    assert sum((pack / path).stat().st_size for path in actual) < 3_000_000
    license_text = (pack / 'LICENSE-ASSETS.md').read_text(encoding='utf-8')
    records = {item['path']: item for item in manifest['files']}
    assert set(records) == required - {'LICENSE-ASSETS.md'}
    images = {}
    report = {'issue': 54, 'file_count': len(actual), 'pack_bytes': sum((pack / path).stat().st_size for path in actual), 'sprites': [], 'fruit_pairs': [], 'audio': [], 'all_files_credited': True}
    for relative in sorted(required - {'LICENSE-ASSETS.md'}):
        path = pack / relative
        assert f'`{relative}`' in license_text
        assert records[relative]['author'] and records[relative]['license'] == 'CC0-1.0'
        assert hashlib.sha256(path.read_bytes()).hexdigest() == records[relative]['sha256']
        if path.suffix == '.png':
            with Image.open(path) as im:
                assert im.format == 'PNG'
                rgba = np.asarray(im.convert('RGBA'))
                if relative == 'background.png':
                    assert im.size == (1920, 1080) and np.all(rgba[:, :, 3] == 255)
                    report['background'] = {'path': relative, 'size': list(im.size), 'opaque': True, 'bytes': path.stat().st_size}
                else:
                    assert im.mode == 'RGBA' and im.size == (160, 160)
                    assert max(im.size) <= 512
                    alpha = rgba[:, :, 3]
                    assert np.any(alpha == 255) and np.any(alpha == 0)
                    assert np.all(alpha[:16] == 0) and np.all(alpha[-16:] == 0)
                    assert np.all(alpha[:, :16] == 0) and np.all(alpha[:, -16:] == 0)
                    assert np.all(rgba[:, :, :3][alpha == 0] == 0), 'Transparent RGB fringe'
                    images[relative] = rgba
                    report['sprites'].append({'path': relative, 'size': list(im.size), 'transparent': True, 'clear_gutter_px': 16, 'bytes': path.stat().st_size})
    face_cells = [(0, 0), (0, 32), (0, 64), (64, 64), (32, 192)]
    with Image.open(args.sources / 'Slices.png') as im:
        original_slices = np.asarray(im.convert('RGBA'))
    for index, (x, y) in enumerate(face_cells, 1):
        left = images[f'sprites/fruit-{index}-left.png']
        right = images[f'sprites/fruit-{index}-right.png']
        assert not np.any((left[:, :, 3] > 0) & (right[:, :, 3] > 0))
        assert not np.any(left[:, 80:, 3]) and not np.any(right[:, :80, 3])
        # Independently compare the union against the original source cut face.
        source_cell = original_slices[y:y + 32, x:x + 32]
        expected = np.pad(source_cell, ((4, 4), (4, 4), (0, 0)))
        expected = np.repeat(np.repeat(expected, 4, axis=0), 4, axis=1)
        combined = np.where(left[:, :, 3:4] > 0, left, right)
        assert np.array_equal(combined[:, :, 3], expected[:, :, 3])
        opaque = expected[:, :, 3] > 0
        assert np.array_equal(combined[:, :, :3][opaque], expected[:, :, :3][opaque])
        report['fruit_pairs'].append({'fruit_id': index, 'non_overlapping': True, 'aligned_cut_face_matches_source': True})
    decoded_hashes = []
    for name in ('slice', 'bomb', 'miss', 'tick', 'round-end'):
        relative = f'audio/{name}.ogg'
        path = pack / relative
        assert path.stat().st_size < 200_000 and path.read_bytes().startswith(b'OggS')
        decoded = subprocess.run([args.ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error', '-i', str(path), '-ac', '1', '-ar', '48000', '-f', 'f32le', '-'], capture_output=True, check=True)
        samples = np.frombuffer(decoded.stdout, dtype='<f4')
        assert len(samples) > 1000 and np.isfinite(samples).all()
        peak = float(np.max(np.abs(samples)))
        assert 0.05 < peak < 0.9
        clipped = int(np.sum(np.abs(samples) >= 1.0))
        assert clipped == 0
        active = np.flatnonzero(np.abs(samples) >= 0.001)
        assert active.size > 0
        leading_ms = float(active[0] / 48)
        trailing_ms = float((len(samples) - 1 - active[-1]) / 48)
        assert leading_ms < 10 and trailing_ms < 15
        decoded_sha = hashlib.sha256(decoded.stdout).hexdigest()
        decoded_hashes.append(decoded_sha)
        report['audio'].append({'path': relative, 'bytes': path.stat().st_size, 'decoded_duration_seconds': round(len(samples) / 48000, 5), 'sample_rate': 48000, 'channels': 1, 'decoded_peak_dbfs': round(20 * np.log10(peak), 3), 'clipped_samples': clipped, 'leading_silence_ms_at_minus60db': round(leading_ms, 3), 'trailing_silence_ms_at_minus60db': round(trailing_ms, 3), 'decoded_sha256': decoded_sha})
    assert len(set(decoded_hashes)) == 5
    assert len({records[path]['sha256'] for path in records if path.startswith('sprites/')}) == 18
    report['all_required_checks_passed'] = True
    args.report.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report), flush=True)


if __name__ == '__main__':
    main()
