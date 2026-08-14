# Chinese → Khmer Dubbing Tool

Full-stack tool that takes an uploaded video with Chinese speech and produces
a Khmer-dubbed audio track (and optionally a fully dubbed video), preserving
the original subtitle timing.

Pipeline:

```
Upload video → Extract audio → Chinese ASR (Faster-Whisper) → Chinese SRT
  → Translate (Gemini) → Khmer SRT → Khmer TTS (edge-tts) per cue
  → Fit each clip to its cue's duration → Merge onto original timeline
  → khmer.mp3 → (optional) mux into dubbed_video.mp4
```

## Project structure

```
/backend      FastAPI app + pipeline modules
/frontend     React + Vite + Tailwind UI
```

## Prerequisites

- Python 3.10+
- Node.js 18+
- **FFmpeg** installed and on your PATH (`ffmpeg -version` should work)
- A free Gemini API key from [Google AI Studio](https://aistudio.google.com/app/apikey)

## Backend setup

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env
# edit .env and set GEMINI_API_KEY

uvicorn main:app --reload --port 8000
```

The API will be available at `http://localhost:8000`. Interactive docs at
`http://localhost:8000/docs`.

### Notes on dependencies

- **faster-whisper** downloads its model weights on first use (a few hundred
  MB depending on `WHISPER_MODEL_SIZE`). This requires network access the
  first time you run transcription.
- **edge-tts** calls Microsoft's free Edge TTS service over the network — no
  API key needed, but it does require internet access at runtime.
- If you don't have a GPU, keep `WHISPER_DEVICE=cpu` and
  `WHISPER_COMPUTE_TYPE=int8` in `.env` for reasonable CPU performance.

## Frontend setup

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. The Vite dev server proxies `/api` and `/files`
requests to the backend on port 8000 (see `vite.config.js`), so both servers
need to be running.

## Using the app

1. **Upload** an `.mp4`, `.mov`, or `.mkv` file.
2. Click **Transcribe** to extract audio and run Chinese speech recognition.
   Download the Chinese `.srt` if you want to review it externally.
3. Click **Translate** to get a Khmer version via Gemini. You can edit any
   line directly in the browser before generating voice — edits are sent
   back to the server as an override.
4. Click **Generate voice** to synthesize Khmer speech for every subtitle,
   automatically fit to each cue's duration (sped up, and if necessary
   re-translated shorter, per the timing rules below). Preview each clip
   inline; use **Retry** on any clip flagged as failing to fit its timing.
5. Click **Merge audio** to place every clip on the original timeline and
   produce `khmer.mp3`.
6. Optionally click **Export video** to mux the Khmer track into the
   original video, replacing its original audio, producing
   `dubbed_video.mp4`.

All intermediate and final files are downloadable at each step.

## Timing-fit rules

For each subtitle cue, the generated Khmer speech must fit inside the cue's
original `start → end` window:

1. Generate speech at normal rate.
2. If too long, increase speaking rate up to **1.3×**.
3. If still too long, ask Gemini for a shorter Khmer rendering of that line
   (up to 2 retries) and re-synthesize.
4. The clip is never allowed to overrun its cue by more than **100 ms**; if
   it still does after all retries, it's flagged as "failed to fit timing"
   in the UI so you can manually retry or edit the line.

## API reference

| Endpoint      | Method | Description                                       |
|---------------|--------|----------------------------------------------------|
| `/upload`     | POST   | Upload a video, returns a `job_id`                 |
| `/transcribe` | POST   | Extract audio + Chinese ASR → Chinese SRT           |
| `/translate`  | POST   | Chinese SRT → Khmer SRT via Gemini                  |
| `/tts`        | POST   | Generate/regenerate Khmer TTS clips per subtitle    |
| `/merge`      | POST   | Merge clips onto the original timeline → khmer.mp3  |
| `/export`     | POST   | Replace video's audio with khmer.mp3 → dubbed mp4   |
| `/status`     | GET    | Current job stage/progress                          |
| `/logs`       | GET    | Processing log lines for a job                      |

Full request/response schemas are in `backend/models.py` and browsable live
at `/docs` once the server is running.

## Scaling notes

This project is structured for clarity and correctness over raw throughput.
A few things to change before running this in a real production environment
with concurrent users:

- **Job storage**: `job_manager.py` keeps job state in an in-process Python
  dict. Swap for Redis or a database if you run multiple worker processes or
  need persistence across restarts.
- **Background processing**: each API call currently runs its pipeline stage
  synchronously within the request. For long videos, move these into a task
  queue (Celery, RQ, or FastAPI `BackgroundTasks` + a polling `/status`
  endpoint that's already provided) so requests don't block on multi-minute
  transcription/TTS jobs.
- **File storage**: uploads/output are local disk paths. Swap for S3-compatible
  object storage for multi-instance deployments.
- **Concurrency limits**: Faster-Whisper and Gemini calls are resource/rate
  limited — consider a semaphore or queue to cap concurrent jobs.

## License

Use freely for your own projects.
