"""
tts.py

Generates Khmer speech audio for each subtitle cue using edge-tts, then fits
each clip to its subtitle's on-screen duration:

  1. Generate speech at normal rate.
  2. If it's longer than the cue duration, increase edge-tts's speaking rate
     (up to MAX_SPEED_FACTOR).
  3. If it's *still* too long, ask Gemini for a shorter translation of that
     line and retry (up to MAX_SHORTEN_RETRIES times).
  4. If still over budget, accept it but cap the reported overrun at
     MAX_OVERRUN_MS so downstream merging knows how much it will bleed into
     the next cue.

Each subtitle's final clip is saved as NNN.mp3 in the job's tts_clip_dir.
"""

from __future__ import annotations

import asyncio
import math
import os
from pathlib import Path
from typing import List, Tuple

import config
from utils import Subtitle

try:
    from pydub import AudioSegment
except ImportError:  # pragma: no cover
    AudioSegment = None


async def _synthesize(text: str, out_path: str, rate_percent: int = 0) -> None:
    """
    Generate a single TTS clip with edge-tts.
    rate_percent: e.g. 20 means +20% speed, -10 means -10% speed.
    """
    import edge_tts

    rate_str = f"{'+' if rate_percent >= 0 else ''}{rate_percent}%"
    communicate = edge_tts.Communicate(
        text=text,
        voice=config.KHMER_TTS_VOICE,
        rate=rate_str,
    )
    await communicate.save(out_path)


def _clip_duration_ms(path: str) -> int:
    if AudioSegment is None:
        raise RuntimeError("pydub is required for TTS timing checks (pip install pydub)")
    audio = AudioSegment.from_file(path)
    return len(audio)  # pydub reports duration in ms


def _speed_percent_for_factor(factor: float) -> int:
    """Convert a playback-speed multiplier (e.g. 1.3x) into edge-tts's rate% param."""
    return int(round((factor - 1.0) * 100))


async def _generate_fitted_clip(
    sub: Subtitle,
    out_path: str,
    on_shorten_retry,
) -> Tuple[str, float, str]:
    """
    Generate and fit a single subtitle's audio clip.
    Returns (status, speed_factor, note) where status is "ok" or "failed".
    """
    target_ms = sub.duration_ms if sub.duration_ms > 0 else 1000

    # 1. Normal-rate pass
    await _synthesize(sub.text, out_path, rate_percent=0)
    actual_ms = _clip_duration_ms(out_path)

    if actual_ms <= target_ms + config.MAX_OVERRUN_MS:
        sub.audio_duration_ms = actual_ms
        sub.speed_factor = 1.0
        return "ok", 1.0, ""

    # 2. Speed up, up to MAX_SPEED_FACTOR
    needed_factor = actual_ms / target_ms
    speed_factor = min(needed_factor, config.MAX_SPEED_FACTOR)
    rate_percent = _speed_percent_for_factor(speed_factor)
    await _synthesize(sub.text, out_path, rate_percent=rate_percent)
    actual_ms = _clip_duration_ms(out_path)

    if actual_ms <= target_ms + config.MAX_OVERRUN_MS:
        sub.audio_duration_ms = actual_ms
        sub.speed_factor = speed_factor
        return "ok", speed_factor, ""

    # 3. Still too long -- ask for a shorter translation and retry
    retries = 0
    while retries < config.MAX_SHORTEN_RETRIES and actual_ms > target_ms + config.MAX_OVERRUN_MS:
        retries += 1
        try:
            new_text = on_shorten_retry(sub, target_ms / 1000.0)
        except Exception as exc:  # noqa: BLE001 - keep the saved clip and report failure instead of dropping it
            sub.audio_duration_ms = actual_ms
            sub.speed_factor = speed_factor
            return (
                "failed",
                speed_factor,
                f"Shorten retry unavailable due to exception: {type(exc).__name__}: {exc}",
            )
        if not new_text:
            break
        sub.text = new_text

        await _synthesize(sub.text, out_path, rate_percent=rate_percent)
        actual_ms = _clip_duration_ms(out_path)

        if actual_ms > target_ms + config.MAX_OVERRUN_MS:
            # try max speed too, in case the shorter text alone isn't enough
            speed_factor = config.MAX_SPEED_FACTOR
            rate_percent = _speed_percent_for_factor(speed_factor)
            await _synthesize(sub.text, out_path, rate_percent=rate_percent)
            actual_ms = _clip_duration_ms(out_path)

    sub.audio_duration_ms = actual_ms
    sub.speed_factor = speed_factor

    if actual_ms <= target_ms + config.MAX_OVERRUN_MS:
        return "ok", speed_factor, ""

    overrun_ms = actual_ms - target_ms
    return "failed", speed_factor, f"Overrun by {overrun_ms}ms after {retries} shorten retries"


async def generate_all_clips(
    subtitles: List[Subtitle],
    clip_dir: str,
    on_shorten_retry,
    only_indices: List[int] | None = None,
) -> List[dict]:
    """
    Generate (or regenerate) TTS clips for the given subtitles.

    on_shorten_retry: callable(subtitle, target_seconds) -> str
        Used to fetch a shorter Khmer translation from Gemini when a clip
        still overruns its cue after max speed-up. Injected as a parameter
        (rather than importing translate.py directly) to keep this module
        easily testable / swappable.

    only_indices: if given, only (re)generate clips for these subtitle indices
        (used by the "retry failed subtitles" frontend feature).

    Returns a list of per-subtitle result dicts:
        {"index": int, "status": "ok"|"failed", "speed_factor": float, "note": str}
    """
    Path(clip_dir).mkdir(parents=True, exist_ok=True)
    results = []

    for sub in subtitles:
        if only_indices is not None and sub.index not in only_indices:
            continue

        out_path = os.path.join(clip_dir, f"{sub.index:03d}.mp3")
        try:
            status, speed_factor, note = await _generate_fitted_clip(
                sub, out_path, on_shorten_retry
            )
            sub.audio_path = out_path
            results.append(
                {
                    "index": sub.index,
                    "status": status,
                    "speed_factor": speed_factor,
                    "note": note,
                }
            )
        except Exception as exc:  # noqa: BLE001 - want to surface any TTS error per-clip
            results.append(
                {
                    "index": sub.index,
                    "status": "failed",
                    "speed_factor": 1.0,
                    "note": str(exc),
                }
            )

    return results


def run_generate_all_clips(*args, **kwargs) -> List[dict]:
    """Synchronous wrapper for use from non-async FastAPI route handlers."""
    return asyncio.run(generate_all_clips(*args, **kwargs))
