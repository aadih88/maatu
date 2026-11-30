"""One-off helper: cut a [start_s, end_s) segment from a source audio file using
PyAV (no system ffmpeg binary required). Used to pull a SPEC-sized (30-90s)
sample out of a longer source recording during seed-data prep.

Usage: python tools/trim_clip.py <input_path> <output_path> <start_s> <end_s>
"""

import sys

import av


def trim(input_path: str, output_path: str, start_s: float, end_s: float) -> None:
    in_container = av.open(input_path)
    in_stream = in_container.streams.audio[0]

    out_container = av.open(output_path, mode="w")
    out_stream = out_container.add_stream("pcm_s16le", rate=in_stream.rate)
    out_stream.layout = in_stream.layout

    start_pts = int(start_s / in_stream.time_base)
    in_container.seek(start_pts, stream=in_stream)

    for frame in in_container.decode(in_stream):
        if frame.time is None:
            continue
        if frame.time < start_s:
            continue
        if frame.time >= end_s:
            break
        for packet in out_stream.encode(frame):
            out_container.mux(packet)

    for packet in out_stream.encode(None):
        out_container.mux(packet)

    out_container.close()
    in_container.close()


if __name__ == "__main__":
    trim(sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]))
    print(f"wrote {sys.argv[2]} ({sys.argv[3]}s-{sys.argv[4]}s)")
