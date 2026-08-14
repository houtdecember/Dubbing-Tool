"""
transcribe.py

Chinese speech recognition using Faster-Whisper.

Extracting audio from the source video and running it through Faster-Whisper
produces a list of timed segments, which we convert into Subtitle objects
(and can serialize to SRT via utils.write_srt).
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import List

from utils import Subtitle

# faster-whisper is loaded lazily (it's a fairly heavy import that pulls in
# ctranslate2 / torch) so that the rest of the app can be imported/tested
# without the model dependencies installed.
_model = None


def _get_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        import config

        _model = WhisperModel(
            config.WHISPER_MODEL_SIZE,
            device=config.WHISPER_DEVICE,
            compute_type=config.WHISPER_COMPUTE_TYPE,
        )
    return _model


def extract_audio(video_path: str, output_wav_path: str) -> str:
    """
    Use FFmpeg to extract a mono 16kHz WAV track from the video -- the format
    Whisper expects. Raises RuntimeError with FFmpeg's stderr on failure.
    """
    Path(output_wav_path).parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        "ffmpeg",
        "-y",  # overwrite
        "-i", video_path,
        "-vn",  # no video
        "-acodec", "pcm_s16le",
        "-ar", "16000",  # 16kHz
        "-ac", "1",  # mono
        output_wav_path,
    ]

    result = subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg audio extraction failed:\n{result.stderr}")

    return output_wav_path


def transcribe_chinese(audio_path: str) -> List[Subtitle]:
    """
    Run Faster-Whisper on the given audio file, forcing Chinese ("zh") as the
    source language, and return a list of Subtitle cues with millisecond
    timestamps.
    """
    model = _get_model()

    segments, _info = model.transcribe(
        audio_path,
        language="zh",
        vad_filter=True,  # trims long silences, improves segment boundaries
        vad_parameters={"min_silence_duration_ms": 500},
    )

    subtitles: List[Subtitle] = []
    for i, seg in enumerate(segments, start=1):
        text = seg.text.strip()
        if not text:
            continue
        subtitles.append(
            Subtitle(
                index=i,
                start_ms=int(seg.start * 1000),
                end_ms=int(seg.end * 1000),
                text=text,
            )
        )

    # Re-number sequentially in case any empty segments were skipped
    for i, sub in enumerate(subtitles, start=1):
        sub.index = i

    return subtitles
