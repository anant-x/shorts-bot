"""Generate karaoke subtitles and burn them into clips."""

import json
import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np
from moviepy.editor import VideoFileClip
from PIL import Image, ImageDraw, ImageFont

from config import OUTPUT_DIR, SUBTITLE_FONT_SIZE


def _seconds_to_ass_time(seconds: float) -> str:
    """Convert seconds to ASS timestamp format (H:MM:SS.cc)."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    centiseconds = int(round((secs - int(secs)) * 100))
    return f"{hours}:{minutes:02d}:{int(secs):02d}.{centiseconds:02d}"


def _extract_words_for_clip(
    segments: list[dict],
    clip_start: float,
    clip_end: float,
    word_segments: list[dict] | None = None,
) -> list[dict]:
    """
    Extract words falling within a clip's time range, re-based to clip start.

    Uses Whisper word timestamps when available, otherwise splits segment
    text evenly across the segment duration.
    """
    if word_segments:
        words = []
        for w in word_segments:
            if w["end"] <= clip_start or w["start"] >= clip_end:
                continue
            word_text = w.get("word", "").strip()
            if not word_text:
                continue
            words.append(
                {
                    "word": word_text,
                    "start": max(0.0, w["start"] - clip_start),
                    "end": max(0.0, w["end"] - clip_start),
                }
            )
        if words:
            return words

    words: list[dict] = []

    for seg in segments:
        seg_start = seg["start"]
        seg_end = seg["end"]
        if seg_end <= clip_start or seg_start >= clip_end:
            continue

        text = seg["text"].strip()
        if not text:
            continue

        seg_words = text.split()
        if not seg_words:
            continue

        overlap_start = max(seg_start, clip_start)
        overlap_end = min(seg_end, clip_end)
        duration = seg_end - seg_start
        word_duration = duration / len(seg_words) if duration > 0 else 0.5

        for i, word in enumerate(seg_words):
            word_start = seg_start + i * word_duration
            word_end = word_start + word_duration
            if word_end <= clip_start or word_start >= clip_end:
                continue
            words.append(
                {
                    "word": word,
                    "start": max(0.0, word_start - clip_start),
                    "end": max(0.0, word_end - clip_start),
                }
            )

    return words


def _group_words_into_lines(
    words: list[dict],
    max_words: int = 6,
) -> list[list[dict]]:
    """Group words into short subtitle lines for readability."""
    lines: list[list[dict]] = []
    current_line: list[dict] = []
    for word in words:
        current_line.append(word)
        if len(current_line) >= max_words:
            lines.append(current_line)
            current_line = []
    if current_line:
        lines.append(current_line)
    return lines


def _build_ass_content(words: list[dict], clip_duration: float) -> str:
    """Build ASS subtitle file content with karaoke word highlighting."""
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial Black,{SUBTITLE_FONT_SIZE},&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,0,2,40,40,120,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    if not words:
        return header

    events = []
    for line_words in _group_words_into_lines(words):
        line_start = line_words[0]["start"]
        line_end = min(line_words[-1]["end"] + 0.3, clip_duration)

        karaoke_parts = []
        for w in line_words:
            duration_cs = max(1, int((w["end"] - w["start"]) * 100))
            karaoke_parts.append(f"{{\\kf{duration_cs}}}{w['word']}")

        text = " ".join(karaoke_parts)
        events.append(
            f"Dialogue: 0,{_seconds_to_ass_time(line_start)},"
            f"{_seconds_to_ass_time(line_end)},Default,,0,0,0,,{text}"
        )

    return header + "\n".join(events) + "\n"


@lru_cache(maxsize=1)
def _ffmpeg_subtitle_filter() -> str | None:
    """Return the available ffmpeg subtitle filter, if this build has one."""
    try:
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-filters"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None

    if result.returncode != 0:
        return None

    filters = set()
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            filters.add(parts[1])

    if "ass" in filters:
        return "ass"
    if "subtitles" in filters:
        return "subtitles"
    return None


def _quote_filter_path(path: Path) -> str:
    """Quote a path for use inside an ffmpeg filter argument."""
    escaped = str(path).replace("\\", "\\\\").replace("'", "\\'")
    return f"'{escaped}'"


def _short_ffmpeg_error(stderr: str) -> str:
    """Keep ffmpeg errors readable by returning the most relevant lines."""
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    useful = [
        line
        for line in lines
        if "Error" in line
        or "Invalid" in line
        or "No such filter" in line
        or "Unknown filter" in line
        or "No option name" in line
    ]
    return "\n".join(useful[-5:] or lines[-5:] or ["ffmpeg failed"])


def _font_candidates() -> list[str]:
    """Return likely bold font locations across macOS/Linux."""
    return [
        "/System/Library/Fonts/Supplemental/Arial Black.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/Library/Fonts/Arial Black.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]


@lru_cache(maxsize=16)
def _load_font(size: int) -> ImageFont.ImageFont:
    """Load a bold subtitle font, falling back to Pillow's default."""
    for font_path in _font_candidates():
        try:
            return ImageFont.truetype(font_path, size)
        except OSError:
            continue

    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _text_size(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    stroke_width: int = 0,
) -> tuple[int, int]:
    """Measure rendered text size."""
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def _layout_line(
    draw: ImageDraw.ImageDraw,
    line_words: list[dict],
    frame_width: int,
) -> dict:
    """Precompute text layout for a subtitle line."""
    max_width = frame_width - 80
    words = [w["word"] for w in line_words]

    for size in range(SUBTITLE_FONT_SIZE, 35, -4):
        font = _load_font(size)
        stroke_width = max(2, size // 14)
        widths = [_text_size(draw, word, font, stroke_width)[0] for word in words]
        heights = [_text_size(draw, word, font, stroke_width)[1] for word in words]
        space_width = max(size // 3, _text_size(draw, " ", font)[0])
        total_width = sum(widths) + space_width * max(0, len(words) - 1)
        if total_width <= max_width:
            return {
                "font": font,
                "height": max(heights) if heights else size,
                "space_width": space_width,
                "stroke_width": stroke_width,
                "total_width": total_width,
                "widths": widths,
                "words": line_words,
            }

    font = _load_font(36)
    stroke_width = 3
    widths = [_text_size(draw, word, font, stroke_width)[0] for word in words]
    heights = [_text_size(draw, word, font, stroke_width)[1] for word in words]
    space_width = max(12, _text_size(draw, " ", font)[0])
    return {
        "font": font,
        "height": max(heights) if heights else 36,
        "space_width": space_width,
        "stroke_width": stroke_width,
        "total_width": sum(widths) + space_width * max(0, len(words) - 1),
        "widths": widths,
        "words": line_words,
    }


def _prepare_render_lines(
    words: list[dict],
    clip_duration: float,
    frame_width: int,
) -> list[dict]:
    """Prepare subtitle line timing and layout for Pillow rendering."""
    scratch = Image.new("RGB", (1, 1))
    draw = ImageDraw.Draw(scratch)
    render_lines = []

    for line_words in _group_words_into_lines(words):
        layout = _layout_line(draw, line_words, frame_width)
        layout["start"] = line_words[0]["start"]
        layout["end"] = min(line_words[-1]["end"] + 0.3, clip_duration)
        render_lines.append(layout)

    return render_lines


def _draw_subtitle_frame(
    frame: np.ndarray,
    t: float,
    render_lines: list[dict],
) -> np.ndarray:
    """Draw the active subtitle line on a video frame."""
    active_line = None
    for line in render_lines:
        if line["start"] <= t <= line["end"]:
            active_line = line
            break

    if active_line is None:
        return frame

    if frame.dtype != np.uint8:
        frame = frame.astype(np.uint8)

    image = Image.fromarray(frame)
    draw = ImageDraw.Draw(image)
    width, height = image.size

    x = max(40, int((width - active_line["total_width"]) / 2))
    y = height - 140 - active_line["height"]

    for index, word_info in enumerate(active_line["words"]):
        word = word_info["word"]
        is_active = word_info["start"] <= t <= word_info["end"]
        fill = (255, 230, 0) if is_active else (255, 255, 255)
        draw.text(
            (x, y),
            word,
            font=active_line["font"],
            fill=fill,
            stroke_width=active_line["stroke_width"],
            stroke_fill=(0, 0, 0),
        )
        x += active_line["widths"][index] + active_line["space_width"]

    return np.array(image)


def _burn_subtitles_with_pillow(
    clip_path: Path,
    words: list[dict],
    clip_duration: float,
) -> None:
    """Burn subtitles into a clip with Pillow when ffmpeg lacks libass."""
    if not words:
        return

    temp_path = clip_path.with_suffix(".subtitled.mp4")
    if temp_path.exists():
        temp_path.unlink()

    source = VideoFileClip(str(clip_path))
    try:
        render_lines = _prepare_render_lines(words, clip_duration, source.w)

        def apply_subtitles(get_frame, t):
            return _draw_subtitle_frame(get_frame(t), t, render_lines)

        subtitled = source.fl(apply_subtitles, apply_to=[])
        try:
            subtitled.write_videofile(
                str(temp_path),
                codec="libx264",
                audio_codec="aac",
                fps=source.fps or 30,
                preset="medium",
                logger=None,
            )
        finally:
            subtitled.close()

        temp_path.replace(clip_path)
    except Exception as exc:
        if temp_path.exists():
            temp_path.unlink(missing_ok=True)
        raise RuntimeError(f"Pillow subtitle fallback failed: {exc}") from exc
    finally:
        source.close()


def _burn_subtitles(
    clip_path: Path,
    ass_path: Path,
    words: list[dict],
    clip_duration: float,
) -> None:
    """Burn subtitles into a clip, using ffmpeg or the Pillow fallback."""
    filter_name = _ffmpeg_subtitle_filter()
    if filter_name is None:
        _burn_subtitles_with_pillow(clip_path, words, clip_duration)
        return

    temp_path = clip_path.with_suffix(".subtitled.mp4")
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(clip_path),
        "-vf",
        f"{filter_name}=filename={_quote_filter_path(ass_path)}",
        "-c:a",
        "copy",
        str(temp_path),
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(_short_ffmpeg_error(result.stderr))
        temp_path.replace(clip_path)
    except Exception as exc:
        if temp_path.exists():
            temp_path.unlink(missing_ok=True)
        raise RuntimeError(
            f"Failed to burn subtitles into {clip_path.name}: {exc}"
        ) from exc


def add_subtitles(
    clip_paths: list[Path],
    clips: list[dict],
    segments: list[dict],
    word_segments: list[dict] | None = None,
) -> list[Path]:
    """
    Generate subtitles for each clip and burn them into the video.

    Args:
        clip_paths: Paths to cut clip MP4 files.
        clips: Clip metadata with start_time and end_time.
        segments: Full transcript segments from Whisper.

    Returns:
        Same clip paths (overwritten with subtitled versions).

    Raises:
        RuntimeError: If subtitle generation or burning fails.
    """
    for index, (clip_path, clip_info) in enumerate(
        zip(clip_paths, clips), start=1
    ):
        clip_start = clip_info["start_time"]
        clip_end = clip_info["end_time"]
        clip_duration = clip_end - clip_start

        words = _extract_words_for_clip(
            segments, clip_start, clip_end, word_segments=word_segments
        )
        ass_content = _build_ass_content(words, clip_duration)
        ass_path = OUTPUT_DIR / f"clip_{index}.ass"

        try:
            ass_path.write_text(ass_content, encoding="utf-8")
            _burn_subtitles(clip_path, ass_path, words, clip_duration)
            print(f"  Subtitles burned into {clip_path.name}")
        except Exception as exc:
            raise RuntimeError(
                f"Subtitle processing failed for clip {index}: {exc}"
            ) from exc

    return clip_paths
