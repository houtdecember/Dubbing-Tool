"""
job_manager.py

Simple in-memory job store. Each "job" corresponds to one uploaded video and
tracks its progress through the pipeline plus the artifacts (paths) produced
at each stage.

NOTE: this is intentionally in-memory for simplicity (single-process dev use).
For a production deployment with multiple workers, swap this out for Redis or
a database-backed store -- see README.md "Scaling notes".
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from models import JobStage
from utils import Subtitle


@dataclass
class Job:
    job_id: str
    original_filename: str = ""
    video_path: str = ""
    audio_path: str = ""
    chinese_srt_path: str = ""
    khmer_srt_path: str = ""
    tts_clip_dir: str = ""
    merged_mp3_path: str = ""
    dubbed_video_path: str = ""

    stage: JobStage = JobStage.UPLOADED
    progress: float = 0.0
    message: str = ""
    error: Optional[str] = None

    chinese_subtitles: List[Subtitle] = field(default_factory=list)
    khmer_subtitles: List[Subtitle] = field(default_factory=list)

    logs: List[str] = field(default_factory=list)

    def log(self, msg: str) -> None:
        self.logs.append(msg)
        if len(self.logs) > 500:
            self.logs = self.logs[-500:]

    def set_stage(self, stage: JobStage, progress: float, message: str = "") -> None:
        self.stage = stage
        self.progress = progress
        self.message = message
        self.log(f"[{stage.value}] {message} ({progress:.0f}%)")

    def fail(self, error: str) -> None:
        self.stage = JobStage.FAILED
        self.error = error
        self.log(f"[failed] {error}")


class JobManager:
    """Thread-safe in-memory job registry."""

    def __init__(self) -> None:
        self._jobs: Dict[str, Job] = {}
        self._lock = threading.Lock()

    def create(self, job_id: str, filename: str, video_path: str) -> Job:
        job = Job(job_id=job_id, original_filename=filename, video_path=video_path)
        with self._lock:
            self._jobs[job_id] = job
        return job

    def get(self, job_id: str) -> Job:
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            raise KeyError(f"Unknown job_id: {job_id}")
        return job

    def exists(self, job_id: str) -> bool:
        with self._lock:
            return job_id in self._jobs


# Singleton instance shared across the FastAPI app
job_manager = JobManager()
