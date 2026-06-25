"""Analyze transcripts with Gemini to identify viral Shorts moments."""

import json
import re
import warnings
from typing import Any

with warnings.catch_warnings():
    warnings.simplefilter("ignore", FutureWarning)
    import google.generativeai as genai

from config import (
    CLIP_COUNT_MAX,
    CLIP_COUNT_MIN,
    CLIP_MAX_DURATION,
    CLIP_MIN_DURATION,
    GEMINI_API_KEY,
)

ANALYSIS_PROMPT = """You are a viral YouTube Shorts editor. Analyze this transcript and identify exactly 6–7 moments that would make great funny or trending Shorts. For each clip return: start_time (seconds), end_time (seconds), title (catchy 50-char max), description (with #Shorts hashtag). Each returned clip MUST be 20–30 seconds long. If the strongest moment is shorter than 20 seconds, expand the start/end times to include surrounding context until it is 20–30 seconds. Prioritize: punchlines, reactions, unexpected moments, relatable humor, high-energy segments. Return JSON only, no markdown.

Return a JSON array with this exact shape:
[
  {
    "start_time": 12.5,
    "end_time": 38.0,
    "title": "Catchy title here",
    "description": "Short description with #Shorts"
  }
]

Transcript (with timestamps):
"""


def _format_transcript(segments: list[dict]) -> str:
    """Format transcript segments as timestamped lines for the LLM."""
    lines = []
    for seg in segments:
        start = seg["start"]
        end = seg["end"]
        text = seg["text"]
        lines.append(f"[{start:.2f}s - {end:.2f}s] {text}")
    return "\n".join(lines)


def _extract_json(text: str) -> Any:
    """Extract JSON array from model response, stripping markdown fences."""
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    if not cleaned.startswith("["):
        start = cleaned.find("[")
        end = cleaned.rfind("]")
        if start != -1 and end != -1 and start < end:
            cleaned = cleaned[start : end + 1]

    return json.loads(cleaned)


def _transcript_duration(segments: list[dict]) -> float | None:
    """Return the transcript end time, if available."""
    end_times = [float(seg["end"]) for seg in segments if "end" in seg]
    return max(end_times) if end_times else None


def _fit_clip_duration(
    start: float,
    end: float,
    transcript_duration: float | None,
) -> tuple[float, float]:
    """Resize a candidate moment to a valid Shorts-length window."""
    if end <= start:
        end = start + CLIP_MIN_DURATION

    duration = end - start
    if CLIP_MIN_DURATION <= duration <= CLIP_MAX_DURATION:
        fitted_start, fitted_end = start, end
    else:
        target_duration = CLIP_MIN_DURATION if duration < CLIP_MIN_DURATION else CLIP_MAX_DURATION
        midpoint = start + duration / 2
        fitted_start = midpoint - target_duration / 2
        fitted_end = midpoint + target_duration / 2

    if fitted_start < 0:
        fitted_end -= fitted_start
        fitted_start = 0.0

    if transcript_duration is not None and fitted_end > transcript_duration:
        overflow = fitted_end - transcript_duration
        fitted_start = max(0.0, fitted_start - overflow)
        fitted_end = transcript_duration

    return round(fitted_start, 2), round(fitted_end, 2)


def _validate_clips(
    clips: Any,
    transcript_duration: float | None = None,
) -> list[dict]:
    """
    Validate clip count and resize candidate moments to 20–30s windows.

    Raises:
        ValueError: If validation fails.
    """
    if isinstance(clips, dict) and isinstance(clips.get("clips"), list):
        clips = clips["clips"]

    if not isinstance(clips, list):
        raise ValueError("Gemini response must be a JSON array of clips.")

    if len(clips) < CLIP_COUNT_MIN:
        raise ValueError(
            f"Expected at least {CLIP_COUNT_MIN} clips, got {len(clips)}."
        )

    validated: list[dict] = []
    for i, clip in enumerate(clips[:CLIP_COUNT_MAX], start=1):
        required = {"start_time", "end_time", "title", "description"}
        missing = required - set(clip.keys())
        if missing:
            raise ValueError(f"Clip {i} missing fields: {missing}")

        start = float(clip["start_time"])
        end = float(clip["end_time"])
        start, end = _fit_clip_duration(start, end, transcript_duration)
        duration = end - start

        if duration < CLIP_MIN_DURATION or duration > CLIP_MAX_DURATION:
            raise ValueError(
                f"Clip {i} duration {duration:.1f}s is outside "
                f"{CLIP_MIN_DURATION}–{CLIP_MAX_DURATION}s range."
            )

        title = str(clip["title"]).strip()
        if len(title) > 50:
            title = title[:50]

        validated.append(
            {
                "start_time": start,
                "end_time": end,
                "title": title,
                "description": str(clip["description"]).strip(),
            }
        )

    return sorted(validated, key=lambda c: c["start_time"])


def analyze_transcript(segments: list[dict]) -> list[dict]:
    """
    Send transcript to Gemini 1.5 Flash and return validated clip suggestions.

    Args:
        segments: Whisper transcript segments with start/end/text.

    Returns:
        Validated list of clip dicts with start_time, end_time, title, description.

    Raises:
        RuntimeError: If the Gemini API call fails.
        ValueError: If the response cannot be parsed or validated.
    """
    try:
        genai.configure(api_key=GEMINI_API_KEY)
        model = genai.GenerativeModel("gemini-2.5-flash")
        prompt = ANALYSIS_PROMPT + _format_transcript(segments)
        response = model.generate_content(prompt)
        raw_text = response.text
    except Exception as exc:
        raise RuntimeError(f"Gemini analysis failed: {exc}") from exc

    try:
        parsed = _extract_json(raw_text)
        return _validate_clips(parsed, _transcript_duration(segments))
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        raise ValueError(
            f"Could not parse or validate Gemini response: {exc}\n"
            f"Raw response:\n{raw_text[:500]}"
        ) from exc
