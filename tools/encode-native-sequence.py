"""Losslessly package native PNGs with request-clock PTS and verify every decoded pixel."""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import av
import numpy as np


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    directory = args.directory
    manifest_bytes = (directory / 'sequence.json').read_bytes()
    source = json.loads(manifest_bytes)
    if source['schema'] != 'ba-native-png-sequence-probe-v1':
        raise ValueError('Unsupported sequence')
    destination = directory / 'battle.request-clock.mkv'
    if destination.exists():
        raise FileExistsError(destination)
    rows = source['rows']
    start = rows[0]['qpcBefore']
    rate = source['qpcFrequency']
    pts = [round(Fraction(row['qpcBefore'] - start, rate) * 1000) for row in rows]
    if any(b <= a for a, b in zip(pts, pts[1:])):
        raise ValueError('Request PTS not strictly increasing')
    pixel_hashes = []
    with av.open(str(destination), 'w') as video:
        stream = video.add_stream('ffv1', rate=60)
        stream.width, stream.height = source['width'], source['height']
        stream.pix_fmt = 'bgr0'
        stream.time_base = Fraction(1, 1000)
        stream.codec_context.time_base = Fraction(1, 1000)
        stream.codec_context.thread_count = 4
        for index, row in enumerate(rows):
            raw = (directory / row['file']).read_bytes()
            if digest(raw) != row['sha256']:
                raise ValueError(f'PNG changed: {row["file"]}')
            with av.open(str(directory / row['file'])) as png:
                rgb = next(png.decode(video=0)).to_ndarray(format='rgb24')
            if rgb.shape != (source['height'], source['width'], 3):
                raise ValueError('Decoded PNG dimensions differ')
            pixel_hashes.append(digest(rgb.tobytes()))
            frame = av.VideoFrame.from_ndarray(rgb, format='rgb24')
            frame.pts, frame.time_base = pts[index], Fraction(1, 1000)
            for packet in stream.encode(frame):
                video.mux(packet)
        for packet in stream.encode():
            video.mux(packet)
    count = 0
    with av.open(str(destination)) as video:
        for index, frame in enumerate(video.decode(video=0)):
            if digest(frame.to_ndarray(format='rgb24').tobytes()) != pixel_hashes[index]:
                raise ValueError(f'Decoded pixels differ: frame {index}')
            if frame.pts * frame.time_base != Fraction(pts[index], 1000):
                raise ValueError(f'Decoded request PTS differs: frame {index}')
            count += 1
    if count != len(rows):
        raise ValueError('Decoded frame count differs')
    receipt = {'schema': 'ba-native-sequence-video-v1', 'source': 'private-server-native-render',
               'split': source['split'], 'context': source.get('context'), 'review_status': 'unreviewed', 'video_sha256': digest(destination.read_bytes()),
               'sequence_sha256': digest(manifest_bytes), 'frames': count, 'width': source['width'],
               'height': source['height'], 'clock_scope': source['clockScope'],
               'pixel_roundtrip_all_frames': True, 'request_pts_roundtrip_all_frames': True,
               'original_frame_basis': 'zero-based PNG ordinal, identical to decoded video frame order',
               'frames_to_source': [{'original_frame': i, 'png_file': row['file'], 'png_sha256': row['sha256'],
                                    'request_pts_ms': pts[i], 'requested_unity_frame': row['requestedUnityFrame']}
                                   for i, row in enumerate(rows)]}
    (directory / 'video-verification.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    print(json.dumps({key: value for key, value in receipt.items() if key != 'frames_to_source'}), flush=True)


if __name__ == '__main__':
    main()
