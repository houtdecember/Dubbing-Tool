"""
export_video.py

Optional final step: replace the original video's audio track with the
generated Khmer track using FFmpeg, producing dubbed_video.mp4.
"""

from __future__ import annotations

import subprocess
from pathlib import Path


def replace_audio(video_path: str, new_audio_path: str, output_path: str) -> str:
    """
    Mux new_audio_path into video_path, replacing the original audio stream.
    Uses '-shortest' so the output length matches the shorter of the two
    streams (video and audio should already match in duration by this point).
    """
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        "ffmpeg",
        "-y",
        "-i", video_path,
        "-i", new_audio_path,
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c:v", "copy",     # don't re-encode video -- fast, lossless
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        output_path,
    ]

    result = subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg audio replacement failed:\n{result.stderr}")

    return output_path
