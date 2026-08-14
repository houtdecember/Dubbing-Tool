# Backend Agent Guide — Chinese → Khmer Dubbing Tool

This guide gives an AI agent (or any new contributor) enough context to work
on this codebase safely and idiomatically. Read it before editing code.

## What this project does

A FastAPI backend that takes an uploaded **video with Chinese speech** and
produces a **Khmer-dubbed audio track** (and optionally a fully dubbed video),
preserving the original subtitle timing.

The full pipeline is:

```
Upload video → Extract audio → Chinese ASR (Faster-Whisper) → Chinese SRT
  → Translate (Gemini) → Khmer SRT → Khmer TTS (edge-tts) per cue
  → Fit each clip to its cue's duration → Merge onto original timeline
  → khmer.mp3 → (optional) mux into dubbed_video.mp4
```

The companion frontend lives in `../frontend` (React + Vite + Tailwind) and
talks to this API. Most changes here are backend-only.

## Project layout (backend/)

| File              | Responsibility                                                     |
|-------------------|--------------------------------------------------------------------|
| `main.py`         | FastAPI app, all HTTP routes, static file serving                  |
| `models.py`       | Pydantic request/response models + the `JobStage` enum             |
| `config.py`       | All configuration; reads `.env` via python-dotenv                  |
| `job_manager.py`  | In-memory job store (`Job` dataclass + `JobManager` singleton)     |
| `utils.py`        | `Subtitle` dataclass, SRT parse/write, time conversion, helpers    |
| `transcribe.py`   | FFmpeg audio extraction + Chinese ASR via Faster-Whisper           |
| `translate.py`    | Chinese → Khmer translation via Gemini (batched, JSON-in/out)      |
| `tts.py`          | Per-cue Khmer TTS via edge-tts + timing-fit logic                  |
| `merge_audio.py`  | Overlays clips onto a silent track → `khmer.mp3`                   |
| `export_video.py` | Muxes `khmer.mp3` into the video, replacing its audio              |

Directories created at runtime: `uploads/`, `output/`, `temp/` (see `config.py`).

## Core data model (`utils.py`)

```python
@dataclass
class Subtitle:
    index: int
    start_ms: int
    end_ms: int
    text: str
    audio_path: str | None = None          # filled after TTS
    audio_duration_ms: int | None = None   # filled after TTS
    speed_factor: float = 1.0              # filled after TTS
    @property
    def duration_ms(self) -> int: ...      # end_ms - start_ms
```

Key helpers: `parse_srt(content) -> List[Subtitle]`, `write_srt(subs) -> str`,
`ms_to_srt_timestamp`, `srt_timestamp_to_ms`, `new_job_id()`, `safe_filename()`,
`ensure_dirs()`. **The project's own `Subtitle` type is the canonical model;**
Pydantic `SubtitleItem` (in `models.py`) is only the wire/API representation.

## Job lifecycle (`job_manager.py`, `models.py`)

Each uploaded video becomes a `Job` (in-memory, thread-safe, keyed by a 12-hex
`job_id`). `Job` stores artifact paths, the subtitle lists, and progress state.

The pipeline stages (`JobStage` enum in `models.py`) in order:

`uploaded → extracting_audio → transcribing → transcribed → translating →
translated → generating_tts → tts_done → merging → merged → exporting_video →
done`, plus `failed` at any point.

Conventions when writing a pipeline step:
- Call `job.set_stage(stage, progress, message)` at the start/end to keep
  `/status` and `/logs` meaningful.
- On error, call `job.fail(str(exc))` then raise `HTTPException(500, ...)`.
- Re-raise `HTTPException` uncaught (don't wrap in a 500).
- `job_manager` is a **singleton** imported as `from job_manager import job_manager`.

## API surface (`main.py`)

All stage endpoints are `POST /<stage>` taking `job_id` (body or query), with
optional `srt_override` and `indices` knobs. Full schemas in `models.py`.

| Endpoint    | Method | Notes                                                        |
|-------------|--------|--------------------------------------------------------------|
| `/upload`   | POST   | Accepts `.mp4`/`.mov`/`.mkv`; returns `job_id`               |
| `/transcribe` | POST | Extract audio + Chinese ASR; writes `video.srt`              |
| `/translate` | POST  | Chinese SRT → Khmer SRT via Gemini; writes `khmer.srt`       |
| `/tts`      | POST   | Generate/regenerate per-cue clips into `tts_clips/NNN.mp3`   |
| `/merge`    | POST   | Builds `khmer.mp3` on the original timeline                  |
| `/export`   | POST   | Replaces video audio → `dubbed_video.mp4`                    |
| `/status`   | GET    | Current stage/progress/error                                 |
| `/logs`     | GET    | Recent log lines for a job                                   |
| `/health`   | GET    | Liveness check                                               |

Generated files are served statically: `/files/uploads/...` and
`/files/output/<job_id>/...`.

### Per-stage behavior details

- **Upload** validates extension, sanitizes the filename, creates per-job dirs,
  and registers the job.
- **Transcribe** extracts a mono 16 kHz WAV via `ffmpeg` (in `transcribe.py`),
  runs Faster-Whisper with `language="zh"` and VAD filtering, writes `video.srt`.
  **`srt_override` is not supported here** (unlike translate/tts).
- **Translate** builds a numbered batch (≤40 items) with each cue's
  `duration_seconds`, asks Gemini for JSON `[{"index","text"}, ...]`, and copies
  **timestamps from the source** — the model's timestamps are never trusted.
- **TTS** (`tts.py`) — see timing-fit below. Supports `srt_override` (replace the
  Khmer subtitles) and `indices` (regenerate only those cues).
- **Merge** places each clip at `sub.start_ms` on a silent track the length of
  the source video; clips overrunning the end are truncated. Clips that failed
  TTS are skipped (silence). Returns the final duration.
- **Export** re-encodes nothing (`-c:v copy`); muxes `khmer.mp3` in, `-shortest`.

## Timing-fit logic (`tts.py`) — the heart of the app

For every cue, the generated speech must fit inside `start_ms → end_ms`:

1. Synthesize at normal rate (`edge-tts`).
2. If longer than the cue (`target_ms + MAX_OVERRUN_MS`), re-synthesize sped up,
   up to `MAX_SPEED_FACTOR` (1.3×).
3. If still too long, call `on_shorten_retry(sub, target_seconds)` to get a
   shorter Khmer line from Gemini, re-synthesize, up to `MAX_SHORTEN_RETRIES`
   (2) times — also trying max speed each retry.
4. If it still overruns by more than `MAX_OVERRUN_MS` (100 ms), the clip is
   marked **failed** in the results list and the frontend lets the user retry
   or edit that line.

`on_shorten_retry` is **injected** by `main.py` as
`translate.retranslate_shorter` to keep `tts.py` decoupled from `translate.py`
(this dependency-injection pattern is intentional — preserve it).

`generate_all_clips` runs sequentially per cue and returns a list of
`{"index", "status" ("ok"|"failed"), "speed_factor", "note"}` dicts.

## Configuration (`config.py`)

Everything comes from env vars / `.env` (see `.env.example`). Never hard-code
secrets or paths.

- `GEMINI_API_KEY`, `GEMINI_MODEL` (default `gemini-2.5-flash`)
- `WHISPER_MODEL_SIZE` (`medium`), `WHISPER_DEVICE` (`cpu`),
  `WHISPER_COMPUTE_TYPE` (`int8`)
- `KHMER_TTS_VOICE` (`km-KH-SreymomNeural` female; male is `km-KH-PisethNeural`)
- Timing fit: `MAX_SPEED_FACTOR`, `MAX_OVERRUN_MS`, `MAX_SHORTEN_RETRIES`
- `FRONTEND_ORIGINS` (comma-separated CORS allowlist)

## External service & system dependencies

- **FFmpeg / ffprobe** must be on `PATH` (audio extraction, duration probe,
  video muxing). Windows note: ffmpeg on Windows sometimes outputs text with
  non-UTF8 encoding, so all subprocess calls pass `errors="replace"` — keep this.
- **Faster-Whisper** downloads model weights on first use (needs network; heavy
  import). Loaded lazily via `_get_model()` in `transcribe.py` so the app can
  import without torch/ctranslate2 installed — do not import it at module top.
- **Gemini** (`google-generativeai`) needs a valid API key at runtime.
- **edge-tts** calls Microsoft's free TTS service over the network (no key).
- **pydub** (`AudioSegment`) is required by `tts.py`/`merge_audio.py`.

## Testing / running

- Start: `uvicorn main:app --reload --port 8000` (from `backend/`).
- API docs: `http://localhost:8000/docs`.
- Health check: `GET /health`.
- There is **no test suite** in this repo. When adding/changing logic, verify
  manually via `/docs` with a short sample video, or at least sanity-check that
  `import main` succeeds (the lazy Whisper import keeps this fast).
- Frontend dev server (in `../frontend`): `npm run dev`, proxies `/api` and
  `/files` to port 8000.

## Conventions & gotchas to respect

1. **Timestamps are integers in milliseconds** everywhere in Python-land.
   SRT text uses `HH:MM:SS,mmm`. Never mix units.
2. `Subtitle.duration_ms` clamps to ≥ 0.
3. `write_srt` re-numbers cues sequentially starting at 1 — it does not preserve
   gaps. `parse_srt` is tolerant of missing index lines, BOM, CRLF.
4. SRT parsing/serialization is implemented in `utils.py`; the external `srt`
   package is a dependency but not actually used by the current code path.
5. Do **not** trust Gemini's timestamps; only take text (see `translate_batch`).
6. Failures per-clip are non-fatal for the job: `tts.py` records a `failed`
   result and keeps going; `/merge` just leaves silence for missing clips.
7. `safe_filename` strips path components and non-word characters — always use
   it on any user-supplied filename before touching the filesystem.
8. Subprocess calls must pass `text=True, encoding="utf-8", errors="replace"`.
9. `tts.py` mutates the `Subtitle.text` field when it retranslates shorter —
   the in-memory Khmer subtitle text is updated to the shortened version.
10. Job state is **in-memory only** — restarting the server loses all jobs
    (documented in `job_manager.py`; swap for Redis/DB for production).

## Typical changes you may be asked to make

- Add a new pipeline stage → new `JobStage` value, new module, new route in
  `main.py`, new models in `models.py`, and wire progress reporting.
- Tune dubbing quality → `config.py` timing-fit vars or `translate.py` prompts.
- Support a new source language → change the `language="zh"` hard-code in
  `transcribe.py:74` and generalize the translation prompts.
- Retry/regenerate individual cues → reuse `TTSRequest.indices`.
- Swap Gemini for another LLM → only `translate.py` (`_call_gemini`) needs to
  change; keep the same function signatures and JSON contract.
