"""
merge_audio.py

Builds the final Khmer audio track by overlaying each subtitle's generated
TTS clip onto a silent base track at its original start timestamp, so the
final khmer.mp3 lines up with the original video timeline.
"""

from __future__ import annotations

from typing import List

from pydub import AudioSegment

from utils import Subtitle


def get_media_duration_ms(path: str) -> int:
    """Get the duration of a video/audio file in milliseconds via ffprobe."""
    import subprocess
    import json

    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "json",
        path,
    ]
    result = subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed:\n{result.stderr}")

    data = json.loads(result.stdout)
    duration_s = float(data["format"]["duration"])
    return int(duration_s * 1000)


def merge_subtitle_audio(
    subtitles: List[Subtitle],
    total_duration_ms: int,
    output_path: str,
) -> int:
    """
    Overlay each subtitle's TTS clip onto a silent base track of length
    total_duration_ms, placed at its original sub.start_ms.

    If a clip runs past total_duration_ms (e.g. last subtitle overruns due to
    speed limits), it is truncated to fit rather than extending the track,
    to guarantee the final track matches the source video's duration exactly.

    Returns the final track's duration in ms and writes an MP3 to output_path.
    """
    base = AudioSegment.silent(duration=total_duration_ms)

    for sub in sorted(subtitles, key=lambda s: s.start_ms):
        if not sub.audio_path:
            continue  # no clip generated (failed) -- leave silence for this cue

        clip = AudioSegment.from_file(sub.audio_path)

        # Truncate if the clip would run past the end of the track
        available = total_duration_ms - sub.start_ms
        if available <= 0:
            continue
        if len(clip) > available:
            clip = clip[:available]

        base = base.overlay(clip, position=sub.start_ms)

    base.export(output_path, format="mp3", bitrate="192k")
    return len(base)
