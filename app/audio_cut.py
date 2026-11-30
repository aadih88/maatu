"""Cut a [start_ms, end_ms) segment from an audio file using PyAV -- no
system ffmpeg binary required. Used to serve chain-drill pairs straight
from the elder's original recording (SPEC F6: no synthesised voice).
"""

import av


def cut_segment(input_path: str, output_path: str, start_ms: int, end_ms: int) -> None:
    start_s = max(0, start_ms) / 1000
    end_s = max(start_s, end_ms / 1000)

    in_container = av.open(input_path)
    in_stream = in_container.streams.audio[0]

    out_container = av.open(output_path, mode="w")
    out_stream = out_container.add_stream("pcm_s16le", rate=in_stream.rate)
    out_stream.layout = in_stream.layout

    start_pts = int(start_s / in_stream.time_base)
    in_container.seek(start_pts, stream=in_stream)

    try:
        for frame in in_container.decode(in_stream):
            if frame.time is None:
                continue
            if frame.time < start_s:
                continue
            if frame.time >= end_s:
                break
            for packet in out_stream.encode(frame):
                out_container.mux(packet)
    except av.error.InvalidDataError:
        # A few source recordings have a handful of bad/truncated bytes at
        # the very end (trailing tag, abrupt stop) -- use whatever decoded
        # cleanly before that rather than failing the whole cut.
        pass

    for packet in out_stream.encode(None):
        out_container.mux(packet)

    out_container.close()
    in_container.close()
