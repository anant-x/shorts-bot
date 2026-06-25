"""Cut video segments and crop to 9:16 Shorts format."""

from pathlib import Path

from PIL import Image
from moviepy.editor import VideoFileClip

from config import FADE_DURATION, OUTPUT_DIR, SHORTS_HEIGHT, SHORTS_WIDTH

if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.Resampling.LANCZOS


def _center_crop_9_16(clip: VideoFileClip) -> VideoFileClip:
    """
    Center-crop a clip to 9:16 (1080x1920) with no black bars.

    Scales the video so it fully fills the target frame, then crops
    from the horizontal center.
    """
    target_ratio = SHORTS_WIDTH / SHORTS_HEIGHT
    clip_ratio = clip.w / clip.h

    if clip_ratio > target_ratio:
        # Video is wider than 9:16 — scale to match height, crop width.
        scaled = clip.resize(height=SHORTS_HEIGHT)
        x_center = scaled.w / 2
        x1 = x_center - SHORTS_WIDTH / 2
        cropped = scaled.crop(
            x1=x1, y1=0, width=SHORTS_WIDTH, height=SHORTS_HEIGHT
        )
    else:
        # Video is taller/narrower — scale to match width, crop height.
        scaled = clip.resize(width=SHORTS_WIDTH)
        y_center = scaled.h / 2
        y1 = y_center - SHORTS_HEIGHT / 2
        cropped = scaled.crop(
            x1=0, y1=y1, width=SHORTS_WIDTH, height=SHORTS_HEIGHT
        )

    return cropped.set_fps(clip.fps or 30)


def cut_clips(video_path: Path, clips: list[dict]) -> list[Path]:
    """
    Cut each clip segment, crop to 9:16, add fade in/out, and export.

    Args:
        video_path: Source video file path.
        clips: List of clip dicts with start_time and end_time.

    Returns:
        List of exported clip file paths (clip_1.mp4, clip_2.mp4, ...).

    Raises:
        RuntimeError: If cutting or export fails.
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_paths: list[Path] = []

    try:
        source = VideoFileClip(str(video_path))
    except Exception as exc:
        raise RuntimeError(f"Failed to open video {video_path}: {exc}") from exc

    try:
        for index, clip_info in enumerate(clips, start=1):
            start = clip_info["start_time"]
            end = clip_info["end_time"]
            out_path = OUTPUT_DIR / f"clip_{index}.mp4"

            try:
                segment = source.subclip(start, end)
                cropped = _center_crop_9_16(segment)
                faded = cropped.fadein(FADE_DURATION).fadeout(FADE_DURATION)
                faded.write_videofile(
                    str(out_path),
                    codec="libx264",
                    audio_codec="aac",
                    fps=faded.fps or 30,
                    preset="medium",
                    logger=None,
                )
                faded.close()
                segment.close()
                output_paths.append(out_path)
                print(f"  Exported {out_path.name} ({end - start:.1f}s)")
            except Exception as exc:
                raise RuntimeError(
                    f"Failed to cut clip {index} ({start:.1f}s–{end:.1f}s): {exc}"
                ) from exc
    finally:
        source.close()

    return output_paths
