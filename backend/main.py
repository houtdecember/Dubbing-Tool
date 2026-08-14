"""
main.py

FastAPI application entrypoint. Wires together the pipeline modules
(transcribe -> translate -> tts -> merge -> export) behind a small REST API,
plus static file serving so the frontend can preview/download generated
audio, subtitles, and video.

Run with:
    uvicorn main:app --reload --port 8000
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

import config
import export_video
import merge_audio
import transcribe
import translate
import tts
from job_manager import job_manager
from models import (
    ExportRequest,
    ExportResponse,
    JobStage,
    JobStatus,
    MergeRequest,
    MergeResponse,
    SubtitleItem,
    TranscribeResponse,
    TranslateRequest,
    TranslateResponse,
    TTSRequest,
    TTSResponse,
    UploadResponse,
)
from utils import ensure_dirs, new_job_id, parse_srt, safe_filename, write_srt

app = FastAPI(title="Chinese-to-Khmer Dubbing API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve generated files (audio previews, downloadable SRT/MP3/MP4) directly.
app.mount("/files/uploads", StaticFiles(directory=str(config.UPLOAD_DIR)), name="uploads")
app.mount("/files/output", StaticFiles(directory=str(config.OUTPUT_DIR)), name="output")

ALLOWED_VIDEO_EXT = {".mp4", ".mov", ".mkv"}


def _job_dirs(job_id: str) -> dict:
    job_upload_dir = config.UPLOAD_DIR / job_id
    job_output_dir = config.OUTPUT_DIR / job_id
    job_temp_dir = config.TEMP_DIR / job_id
    ensure_dirs(str(job_upload_dir), str(job_output_dir), str(job_temp_dir))
    return {"upload": job_upload_dir, "output": job_output_dir, "temp": job_temp_dir}


def _to_subtitle_items(subs, url_prefix: str | None = None) -> list[SubtitleItem]:
    items = []
    for s in subs:
        audio_url = None
        if url_prefix and s.audio_path:
            fname = os.path.basename(s.audio_path)
            audio_url = f"{url_prefix}/{fname}"
        items.append(
            SubtitleItem(
                index=s.index,
                start_ms=s.start_ms,
                end_ms=s.end_ms,
                text=s.text,
                audio_url=audio_url,
                speed_factor=getattr(s, "speed_factor", None),
            )
        )
    return items


# --------------------------------------------------------------------------- #
# 1. Upload
# --------------------------------------------------------------------------- #

@app.post("/upload", response_model=UploadResponse)
async def upload_video(file: UploadFile = File(...)):
    filename = safe_filename(file.filename or "video.mp4")
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXT:
        raise HTTPException(
            400, f"Unsupported file type '{ext}'. Allowed: {sorted(ALLOWED_VIDEO_EXT)}"
        )

    job_id = new_job_id()
    dirs = _job_dirs(job_id)
    video_path = dirs["upload"] / filename

    with open(video_path, "wb") as out:
        shutil.copyfileobj(file.file, out)

    job = job_manager.create(job_id, filename, str(video_path))
    job.set_stage(JobStage.UPLOADED, 100, f"Uploaded {filename}")

    return UploadResponse(job_id=job_id, filename=filename, stage=job.stage)


# --------------------------------------------------------------------------- #
# 2 + 3. Extract audio + Chinese transcription
# --------------------------------------------------------------------------- #

@app.post("/transcribe", response_model=TranscribeResponse)
async def transcribe_video(job_id: str):
    job = _get_job_or_404(job_id)
    dirs = _job_dirs(job_id)

    try:
        job.set_stage(JobStage.EXTRACTING_AUDIO, 10, "Extracting audio with FFmpeg")
        audio_path = dirs["temp"] / "audio.wav"
        transcribe.extract_audio(job.video_path, str(audio_path))
        job.audio_path = str(audio_path)

        job.set_stage(JobStage.TRANSCRIBING, 30, "Running Chinese speech recognition")
        subtitles = transcribe.transcribe_chinese(str(audio_path))
        job.chinese_subtitles = subtitles

        srt_path = dirs["output"] / "video.srt"
        srt_text = write_srt(subtitles)
        srt_path.write_text(srt_text, encoding="utf-8")
        job.chinese_srt_path = str(srt_path)

        job.set_stage(JobStage.TRANSCRIBED, 100, f"Transcribed {len(subtitles)} cues")

        return TranscribeResponse(
            job_id=job_id, srt=srt_text, subtitles=_to_subtitle_items(subtitles)
        )
    except Exception as exc:  # noqa: BLE001
        job.fail(str(exc))
        raise HTTPException(500, f"Transcription failed: {exc}") from exc


# --------------------------------------------------------------------------- #
# 4. Translation (Chinese SRT -> Khmer SRT)
# --------------------------------------------------------------------------- #

@app.post("/translate", response_model=TranslateResponse)
async def translate_subtitles(req: TranslateRequest):
    job = _get_job_or_404(req.job_id)
    dirs = _job_dirs(req.job_id)

    try:
        if req.srt_override:
            source_subs = parse_srt(req.srt_override)
        else:
            if not job.chinese_subtitles:
                raise HTTPException(400, "No Chinese subtitles available. Run /transcribe first.")
            source_subs = job.chinese_subtitles

        job.set_stage(JobStage.TRANSLATING, 50, "Translating subtitles with Gemini")
        khmer_subs = translate.translate_batch(source_subs)
        job.khmer_subtitles = khmer_subs

        srt_path = dirs["output"] / "khmer.srt"
        srt_text = write_srt(khmer_subs)
        srt_path.write_text(srt_text, encoding="utf-8")
        job.khmer_srt_path = str(srt_path)

        job.set_stage(JobStage.TRANSLATED, 100, f"Translated {len(khmer_subs)} cues")

        return TranslateResponse(
            job_id=req.job_id, srt=srt_text, subtitles=_to_subtitle_items(khmer_subs)
        )
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        job.fail(str(exc))
        raise HTTPException(500, f"Translation failed: {exc}") from exc


# --------------------------------------------------------------------------- #
# 5 + 6. Khmer TTS generation with timing fit
# --------------------------------------------------------------------------- #

@app.post("/tts", response_model=TTSResponse)
async def generate_tts(req: TTSRequest):
    job = _get_job_or_404(req.job_id)
    dirs = _job_dirs(req.job_id)

    try:
        if req.srt_override:
            job.khmer_subtitles = parse_srt(req.srt_override)

        if not job.khmer_subtitles:
            raise HTTPException(400, "No Khmer subtitles available. Run /translate first.")

        job.set_stage(JobStage.GENERATING_TTS, 60, "Generating Khmer speech clips")

        clip_dir = dirs["output"] / "tts_clips"

        def on_shorten_retry(sub, target_seconds: float) -> str:
            return translate.retranslate_shorter(sub, target_seconds)

        results = await tts.generate_all_clips(
            job.khmer_subtitles,
            str(clip_dir),
            on_shorten_retry,
            only_indices=req.indices,
        )
        job.tts_clip_dir = str(clip_dir)

        failed = [r["index"] for r in results if r["status"] == "failed"]
        job.set_stage(
            JobStage.TTS_DONE,
            100,
            f"Generated {len(results) - len(failed)}/{len(results)} clips"
            + (f", {len(failed)} failed" if failed else ""),
        )

        url_prefix = f"/files/output/{req.job_id}/tts_clips"
        return TTSResponse(
            job_id=req.job_id,
            subtitles=_to_subtitle_items(job.khmer_subtitles, url_prefix=url_prefix),
            failed_indices=failed,
        )
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        job.fail(str(exc))
        raise HTTPException(500, f"TTS generation failed: {exc}") from exc


# --------------------------------------------------------------------------- #
# 7. Merge into final khmer.mp3
# --------------------------------------------------------------------------- #

@app.post("/merge", response_model=MergeResponse)
async def merge_audio_track(req: MergeRequest):
    job = _get_job_or_404(req.job_id)
    dirs = _job_dirs(req.job_id)

    try:
        if not job.khmer_subtitles:
            raise HTTPException(400, "No Khmer subtitles/audio available. Run /tts first.")

        job.set_stage(JobStage.MERGING, 80, "Merging clips onto original timeline")

        total_duration_ms = merge_audio.get_media_duration_ms(job.video_path)
        output_path = dirs["output"] / "khmer.mp3"
        final_ms = merge_audio.merge_subtitle_audio(
            job.khmer_subtitles, total_duration_ms, str(output_path)
        )
        job.merged_mp3_path = str(output_path)

        job.set_stage(JobStage.MERGED, 100, "Final Khmer track ready")

        return MergeResponse(
            job_id=req.job_id,
            mp3_url=f"/files/output/{req.job_id}/khmer.mp3",
            duration_ms=final_ms,
        )
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        job.fail(str(exc))
        raise HTTPException(500, f"Audio merge failed: {exc}") from exc


# --------------------------------------------------------------------------- #
# 8. Optional: export dubbed video
# --------------------------------------------------------------------------- #

@app.post("/export", response_model=ExportResponse)
async def export_dubbed_video(req: ExportRequest):
    job = _get_job_or_404(req.job_id)
    dirs = _job_dirs(req.job_id)

    try:
        if not job.merged_mp3_path:
            raise HTTPException(400, "No merged audio available. Run /merge first.")

        job.set_stage(JobStage.EXPORTING_VIDEO, 90, "Muxing Khmer audio into video")

        output_path = dirs["output"] / "dubbed_video.mp4"
        export_video.replace_audio(job.video_path, job.merged_mp3_path, str(output_path))
        job.dubbed_video_path = str(output_path)

        job.set_stage(JobStage.DONE, 100, "Dubbed video ready")

        return ExportResponse(
            job_id=req.job_id,
            video_url=f"/files/output/{req.job_id}/dubbed_video.mp4",
        )
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        job.fail(str(exc))
        raise HTTPException(500, f"Video export failed: {exc}") from exc


# --------------------------------------------------------------------------- #
# Status + logs
# --------------------------------------------------------------------------- #

@app.get("/status", response_model=JobStatus)
async def get_status(job_id: str):
    job = _get_job_or_404(job_id)
    return JobStatus(
        job_id=job.job_id,
        stage=job.stage,
        progress=job.progress,
        message=job.message,
        error=job.error,
    )


@app.get("/logs")
async def get_logs(job_id: str):
    job = _get_job_or_404(job_id)
    return {"job_id": job_id, "logs": job.logs}


@app.get("/health")
async def health():
    return {"status": "ok"}


def _get_job_or_404(job_id: str):
    try:
        return job_manager.get(job_id)
    except KeyError:
        raise HTTPException(404, f"Job not found: {job_id}")
