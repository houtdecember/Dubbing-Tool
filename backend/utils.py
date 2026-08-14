"""
utils.py

Shared helper utilities used across the pipeline:
- SRT data model (lightweight, no external "srt" package dependency required,
  though we also support parsing/writing compatible with the `srt` library format)
- Time <-> milliseconds conversion
- Safe file path helpers
"""

from __future__ import annotations

import os
import re
import uuid
from dataclasses import dataclass, field
from typing import List


# --------------------------------------------------------------------------- #
# Subtitle data model
# --------------------------------------------------------------------------- #

@dataclass
class Subtitle:
    """A single subtitle cue."""
    index: int
    start_ms: int
    end_ms: int
    text: str
    # Path to the generated TTS clip for this cue (filled in later stages)
    audio_path: str | None = None
    # Populated after TTS generation: actual duration of generated speech (ms)
    audio_duration_ms: int | None = None
    # Speed multiplier applied to fit the cue's duration (1.0 = no change)
    speed_factor: float = 1.0

    @property
    def duration_ms(self) -> int:
        return max(0, self.end_ms - self.start_ms)


TIMESTAMP_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
)


def srt_timestamp_to_ms(h: str, m: str, s: str, ms: str) -> int:
    return (
        int(h) * 3_600_000
        + int(m) * 60_000
        + int(s) * 1_000
        + int(ms)
    )


def ms_to_srt_timestamp(ms: int) -> str:
    """Convert milliseconds to an SRT timestamp string: HH:MM:SS,mmm"""
    if ms < 0:
        ms = 0
    hours, rem = divmod(ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def parse_srt(content: str) -> List[Subtitle]:
    """
    Parse SRT file content into a list of Subtitle objects.
    Tolerant of \\r\\n, extra blank lines, and BOM.
    """
    content = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n\s*\n", content.strip())

    subtitles: List[Subtitle] = []
    for block in blocks:
        lines = [line for line in block.split("\n") if line.strip() != ""]
        if len(lines) < 2:
            continue

        # First line is usually the index, second the timestamp line.
        # Be tolerant in case the index line is missing.
        idx_line = lines[0].strip()
        ts_line_idx = 1
        if not TIMESTAMP_RE.search(idx_line) and idx_line.isdigit():
            index = int(idx_line)
        else:
            # index line was actually the timestamp line (index missing)
            index = len(subtitles) + 1
            ts_line_idx = 0

        ts_match = TIMESTAMP_RE.search(lines[ts_line_idx])
        if not ts_match:
            continue

        h1, m1, s1, ms1, h2, m2, s2, ms2 = ts_match.groups()
        start_ms = srt_timestamp_to_ms(h1, m1, s1, ms1)
        end_ms = srt_timestamp_to_ms(h2, m2, s2, ms2)

        text = "\n".join(lines[ts_line_idx + 1:]).strip()

        subtitles.append(
            Subtitle(index=index, start_ms=start_ms, end_ms=end_ms, text=text)
        )

    return subtitles


def write_srt(subtitles: List[Subtitle]) -> str:
    """Serialize a list of Subtitle objects back into SRT text."""
    lines = []
    for i, sub in enumerate(subtitles, start=1):
        lines.append(str(i))
        lines.append(
            f"{ms_to_srt_timestamp(sub.start_ms)} --> {ms_to_srt_timestamp(sub.end_ms)}"
        )
        lines.append(sub.text)
        lines.append("")  # blank line separator
    return "\n".join(lines).strip() + "\n"


def new_job_id() -> str:
    return uuid.uuid4().hex[:12]


def ensure_dirs(*paths: str) -> None:
    for p in paths:
        os.makedirs(p, exist_ok=True)


def safe_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from an uploaded filename."""
    filename = os.path.basename(filename)
    filename = re.sub(r"[^\w.\-]", "_", filename)
    return filename or "file"
