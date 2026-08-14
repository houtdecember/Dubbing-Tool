"""
config.py

Centralized configuration. Reads from environment variables (and a local .env
file if present via python-dotenv) so secrets like the Gemini API key are
never hard-coded.
"""

from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    # dotenv is optional; env vars can still be set directly on the system.
    pass

BASE_DIR = Path(__file__).resolve().parent

# --------------------------------------------------------------------------- #
# Storage locations
# --------------------------------------------------------------------------- #
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "output"
TEMP_DIR = BASE_DIR / "temp"

for d in (UPLOAD_DIR, OUTPUT_DIR, TEMP_DIR):
    d.mkdir(parents=True, exist_ok=True)

# --------------------------------------------------------------------------- #
# Third-party API keys / model config
# --------------------------------------------------------------------------- #
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# Faster-Whisper model size. "small" or "medium" are reasonable defaults for
# Chinese; "large-v3" gives the best accuracy but is much slower/heavier.
WHISPER_MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "medium")
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "cpu")  # "cuda" if a GPU is available
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")

# edge-tts voice for Khmer. Microsoft Edge currently ships two Khmer voices:
#   km-KH-PisethNeural   (male)
#   km-KH-SreymomNeural  (female)
KHMER_TTS_VOICE = os.getenv("KHMER_TTS_VOICE", "km-KH-SreymomNeural")

# --------------------------------------------------------------------------- #
# Timing-fit tuning (see tts.py)
# --------------------------------------------------------------------------- #
MAX_SPEED_FACTOR = float(os.getenv("MAX_SPEED_FACTOR", "1.3"))
MAX_OVERRUN_MS = int(os.getenv("MAX_OVERRUN_MS", "100"))
MAX_SHORTEN_RETRIES = int(os.getenv("MAX_SHORTEN_RETRIES", "2"))

# --------------------------------------------------------------------------- #
# CORS
# --------------------------------------------------------------------------- #
FRONTEND_ORIGINS = os.getenv("FRONTEND_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",")
