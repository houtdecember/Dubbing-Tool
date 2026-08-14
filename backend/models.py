"""
models.py

Pydantic models used for API request/response bodies and internal job state.
"""

from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


class JobStage(str, Enum):
    UPLOADED = "uploaded"
    EXTRACTING_AUDIO = "extracting_audio"
    TRANSCRIBING = "transcribing"
    TRANSCRIBED = "transcribed"
    TRANSLATING = "translating"
    TRANSLATED = "translated"
    GENERATING_TTS = "generating_tts"
    TTS_DONE = "tts_done"
    MERGING = "merging"
    MERGED = "merged"
    EXPORTING_VIDEO = "exporting_video"
    DONE = "done"
    FAILED = "failed"


class SubtitleItem(BaseModel):
    index: int
    start_ms: int
    end_ms: int
    text: str
    audio_url: Optional[str] = None
    speed_factor: Optional[float] = None
    status: Optional[str] = None  # "ok" | "retrying" | "failed"


class JobStatus(BaseModel):
    job_id: str
    stage: JobStage
    progress: float = Field(0.0, ge=0.0, le=100.0)
    message: str = ""
    error: Optional[str] = None


class UploadResponse(BaseModel):
    job_id: str
    filename: str
    stage: JobStage


class TranscribeResponse(BaseModel):
    job_id: str
    srt: str
    subtitles: List[SubtitleItem]


class TranslateRequest(BaseModel):
    job_id: str
    # Optional: allow the client to pass edited Chinese SRT text instead of
    # re-reading the previously-transcribed file.
    srt_override: Optional[str] = None


class TranslateResponse(BaseModel):
    job_id: str
    srt: str
    subtitles: List[SubtitleItem]


class TTSRequest(BaseModel):
    job_id: str
    # Optional: allow the client to pass edited Khmer SRT text (from the subtitle editor)
    srt_override: Optional[str] = None
    # Optional: only regenerate specific subtitle indices (for "retry failed subtitles")
    indices: Optional[List[int]] = None


class TTSResponse(BaseModel):
    job_id: str
    subtitles: List[SubtitleItem]
    failed_indices: List[int]


class MergeRequest(BaseModel):
    job_id: str


class MergeResponse(BaseModel):
    job_id: str
    mp3_url: str
    duration_ms: int


class ExportRequest(BaseModel):
    job_id: str
    replace_audio: bool = True


class ExportResponse(BaseModel):
    job_id: str
    video_url: str
