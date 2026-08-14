"""
translate.py

Translates Chinese subtitles into natural spoken Khmer using the Google
Gemini API. Subtitles are sent as a numbered batch so Gemini can preserve
alignment; we then rebuild timestamps ourselves (never trust the model to
echo timestamps back correctly) and only take the translated text per index.
"""

from __future__ import annotations

import copy
import json
import re
from typing import List

import config
from utils import Subtitle

SYSTEM_PROMPT = """You are a professional subtitle translator specializing in \
Chinese-to-Khmer translation for video dubbing.

Rules:
- Translate the Chinese subtitle text into natural, spoken Khmer suitable for \
voice narration (not overly literary or formal).
- Preserve the numbering: each input item's translation must map to the same index.
- Translate only the subtitle text. Do not add explanations, notes, or pinyin.
- Do not remove or merge subtitles -- return exactly one translation per input item.
- If a sentence would be too long to speak naturally in the given duration, \
shorten it while preserving the core meaning.
- Return ONLY valid JSON: a list of objects like [{"index": 1, "text": "..."}, ...]. \
No markdown code fences, no commentary.
"""


def _build_user_prompt(subtitles: List[Subtitle], max_chars_hint: bool = True) -> str:
    items = []
    for sub in subtitles:
        duration_s = sub.duration_ms / 1000.0
        items.append(
            {
                "index": sub.index,
                "duration_seconds": round(duration_s, 2),
                "text": sub.text,
            }
        )
    return (
        "Translate each of the following Chinese subtitle items into Khmer. "
        "The 'duration_seconds' field is how long the cue is on screen -- use it "
        "as a guide for how concise the Khmer line should be so it can be spoken "
        "comfortably in that time.\n\n"
        f"{json.dumps(items, ensure_ascii=False, indent=2)}"
    )


def _call_gemini(system_prompt: str, user_prompt: str) -> str:
    """
    Calls the Gemini API (google-generativeai SDK) and returns the raw text
    response. Raises RuntimeError on failure or if no API key is configured.
    """
    if not config.GEMINI_API_KEY:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. Get a free key from Google AI Studio "
            "and set it in your .env file."
        )

    import google.generativeai as genai

    genai.configure(api_key=config.GEMINI_API_KEY)
    model = genai.GenerativeModel(
        model_name=config.GEMINI_MODEL,
        system_instruction=system_prompt,
    )

    response = model.generate_content(
        user_prompt,
        generation_config={
            "temperature": 0.3,
            "response_mime_type": "application/json",
        },
    )

    if not response.candidates:
        raise RuntimeError("Gemini returned no candidates (possibly blocked by safety filters).")

    return response.text


def _extract_json_array(raw_text: str) -> list:
    """Strip markdown fences if present and parse the JSON array."""
    text = raw_text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def translate_batch(subtitles: List[Subtitle], batch_size: int = 40) -> List[Subtitle]:
    """
    Translate a list of Chinese Subtitle objects into Khmer, preserving the
    original start/end timestamps exactly. Processes in batches to stay
    within reasonable prompt sizes for long videos.
    """
    translated: List[Subtitle] = []

    for start in range(0, len(subtitles), batch_size):
        batch = subtitles[start:start + batch_size]
        user_prompt = _build_user_prompt(batch)

        raw = _call_gemini(SYSTEM_PROMPT, user_prompt)
        parsed = _extract_json_array(raw)

        by_index = {item["index"]: item["text"] for item in parsed}

        for sub in batch:
            new_sub = copy.deepcopy(sub)
            new_sub.text = by_index.get(sub.index, "").strip()
            if not new_sub.text:
                raise RuntimeError(
                    f"Gemini response missing translation for subtitle #{sub.index}"
                )
            translated.append(new_sub)

    return translated


def retranslate_shorter(subtitle: Subtitle, target_seconds: float) -> str:
    """
    Ask Gemini for a shorter Khmer rendering of a single subtitle line that
    still preserves meaning, aimed at fitting within target_seconds when spoken.
    Used by tts.py when the generated speech still overruns the cue duration
    after speeding up.
    """
    prompt = (
        f"The following Khmer subtitle line is too long to be spoken naturally "
        f"in {target_seconds:.2f} seconds. Rewrite it in Khmer, shorter, "
        f"preserving the core meaning, suitable for natural spoken narration. "
        f"Return ONLY the rewritten Khmer text, nothing else.\n\n"
        f"Original: {subtitle.text}"
    )
    raw = _call_gemini(
        "You are a professional Khmer subtitle editor shortening lines for dubbing timing.",
        prompt,
    )
    return raw.strip().strip('"')
