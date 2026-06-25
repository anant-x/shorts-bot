"""Transcribe audio with OpenAI Whisper and cache results."""

import json
from pathlib import Path

import whisper

from config import DOWNLOADS_DIR, WHISPER_MODEL, WHISPER_WORD_TIMESTAMPS


def _cache_path(audio_path: Path) -> Path:
    """Return the JSON cache path for a given audio file."""
    return DOWNLOADS_DIR / f"{audio_path.stem}_transcript.json"


def _words_cache_path(audio_path: Path) -> Path:
    """Return the JSON cache path for word-level timestamps."""
    return DOWNLOADS_DIR / f"{audio_path.stem}_words.json"


def transcribe_audio(audio_path: Path) -> list[dict]:
    """
    Transcribe audio with word-level timestamps, using cache when available.

    Args:
        audio_path: Path to the MP3 (or other audio) file.

    Returns:
        List of segments: [{"start": float, "end": float, "text": str}, ...].

    Raises:
        RuntimeError: If transcription fails.
    """
    cache_file = _cache_path(audio_path)

    if cache_file.exists():
        try:
            with cache_file.open("r", encoding="utf-8") as handle:
                cached = json.load(handle)
            if isinstance(cached, list) and cached:
                print(f"  Using cached transcript: {cache_file.name}")
                return cached
        except (json.JSONDecodeError, OSError) as exc:
            print(f"  Cache read failed ({exc}), re-transcribing...")

    try:
        model = whisper.load_model(WHISPER_MODEL)
        result = model.transcribe(
            str(audio_path),
            word_timestamps=WHISPER_WORD_TIMESTAMPS,
            fp16=False,
            verbose=False,
        )
    except Exception as exc:
        raise RuntimeError(f"Whisper transcription failed for {audio_path}: {exc}") from exc

    segments: list[dict] = []
    words: list[dict] = []
    for segment in result.get("segments", []):
        segments.append(
            {
                "start": float(segment["start"]),
                "end": float(segment["end"]),
                "text": segment["text"].strip(),
            }
        )
        if WHISPER_WORD_TIMESTAMPS:
            for word_info in segment.get("words") or []:
                words.append(
                    {
                        "word": word_info.get("word", "").strip(),
                        "start": float(word_info["start"]),
                        "end": float(word_info["end"]),
                    }
                )

    try:
        with cache_file.open("w", encoding="utf-8") as handle:
            json.dump(segments, handle, indent=2, ensure_ascii=False)
        if words:
            with _words_cache_path(audio_path).open("w", encoding="utf-8") as handle:
                json.dump(words, handle, indent=2, ensure_ascii=False)
    except OSError as exc:
        print(f"  Warning: could not write transcript cache: {exc}")

    return segments
