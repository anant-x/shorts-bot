"""Download YouTube videos and extract audio using yt-dlp."""

from pathlib import Path

import yt_dlp

from config import DOWNLOADS_DIR


def download_video(url: str) -> tuple[Path, Path]:
    """
    Download a YouTube video as MP4 (max 1080p) and extract audio as MP3.

    Args:
        url: YouTube video URL.

    Returns:
        Tuple of (video_path, audio_path).

    Raises:
        RuntimeError: If download or audio extraction fails.
    """
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)

    video_template = str(DOWNLOADS_DIR / "%(id)s.%(ext)s")
    audio_template = str(DOWNLOADS_DIR / "%(id)s_audio.%(ext)s")

    video_opts = {
        "format": "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best[height<=1080]",
        "outtmpl": video_template,
        "merge_output_format": "mp4",
        "quiet": False,
        "no_warnings": False,
    }

    audio_opts = {
        "format": "bestaudio/best",
        "outtmpl": audio_template,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ],
        "quiet": False,
        "no_warnings": False,
    }

    video_path: Path | None = None
    video_id: str | None = None

    try:
        with yt_dlp.YoutubeDL(video_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            video_id = info.get("id", "video")
            ext = info.get("ext", "mp4")
            video_path = DOWNLOADS_DIR / f"{video_id}.{ext}"
            if not video_path.exists():
                candidates = list(DOWNLOADS_DIR.glob(f"{video_id}.*"))
                mp4_candidates = [p for p in candidates if p.suffix == ".mp4"]
                if mp4_candidates:
                    video_path = mp4_candidates[0]
                elif candidates:
                    video_path = candidates[0]
    except Exception as exc:
        raise RuntimeError(f"Failed to download video from {url}: {exc}") from exc

    if video_path is None or not video_path.exists():
        raise RuntimeError(f"Video file was not created for URL: {url}")

    audio_path = DOWNLOADS_DIR / f"{video_id}_audio.mp3"

    try:
        with yt_dlp.YoutubeDL(audio_opts) as ydl:
            ydl.download([url])
    except Exception as exc:
        raise RuntimeError(f"Failed to extract audio from {url}: {exc}") from exc

    if not audio_path.exists():
        audio_candidates = list(DOWNLOADS_DIR.glob(f"{video_id}_audio.*"))
        if audio_candidates:
            audio_path = audio_candidates[0]
        else:
            raise RuntimeError(f"Audio file was not created for URL: {url}")

    return video_path, audio_path
