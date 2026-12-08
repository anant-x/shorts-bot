#!/usr/bin/env python3
"""YouTube Shorts automation pipeline — download, analyze, clip, subtitle, upload."""

import argparse
import json
import sys


def _print_summary(results: list[dict]) -> None:
    """Print a final summary table of uploaded Shorts."""
    if not results:
        print("\nNo clips were uploaded.")
        return

    print("\n" + "=" * 80)
    print(f"{'#':<4} {'Title':<35} {'Duration':<10} {'YouTube URL'}")
    print("-" * 80)
    for row in results:
        title = row["title"][:33] + ".." if len(row["title"]) > 35 else row["title"]
        print(
            f"{row['clip_number']:<4} {title:<35} "
            f"{row['duration']:.1f}s{'':<5} {row['url']}"
        )
    print("=" * 80)


def _missing_dependency_error(module_name: str) -> RuntimeError:
    """Build a helpful error for running outside the project environment."""
    return RuntimeError(
        f"Missing Python dependency '{module_name}'. Run this with the project "
        "virtual environment, for example `.venv/bin/python main.py ...`, or "
        "activate the venv and install dependencies with `pip install -r "
        "requirements.txt`."
    )


def _load_config_validator():
    """Load config validation lazily so CLI help works without dependencies."""
    try:
        from config import validate_config
    except ModuleNotFoundError as exc:
        raise _missing_dependency_error(exc.name or "unknown") from exc

    return validate_config


def _load_pipeline_dependencies(*, include_upload: bool = True) -> dict:
    """Load heavy pipeline modules only when the pipeline actually runs."""
    try:
        from analyzer import analyze_transcript
        from clipper import cut_clips
        from config import ensure_dirs
        from downloader import download_video
        from subtitler import add_subtitles
        from transcriber import _words_cache_path, transcribe_audio
        if include_upload:
            from uploader import upload_clips
    except ModuleNotFoundError as exc:
        raise _missing_dependency_error(exc.name or "unknown") from exc

    return {
        "add_subtitles": add_subtitles,
        "analyze_transcript": analyze_transcript,
        "cut_clips": cut_clips,
        "download_video": download_video,
        "ensure_dirs": ensure_dirs,
        "transcribe_audio": transcribe_audio,
        "upload_clips": upload_clips if include_upload else None,
        "words_cache_path": _words_cache_path,
    }


def run_pipeline(url: str, skip_upload: bool = False) -> None:
    """
    Run the full Shorts pipeline for a YouTube video URL.

    Args:
        url: YouTube video URL.
        skip_upload: If True, skip the YouTube upload step (useful for testing).
    """
    deps = _load_pipeline_dependencies(include_upload=not skip_upload)
    deps["ensure_dirs"]()

    print("[1/5] Downloading video...")
    video_path, audio_path = deps["download_video"](url)
    print(f"  Video: {video_path.name}")
    print(f"  Audio: {audio_path.name}")

    print("[2/5] Transcribing audio...")
    segments = deps["transcribe_audio"](audio_path)
    print(f"  {len(segments)} segments transcribed")

    print("[3/5] Analyzing for best clips...")
    clips = deps["analyze_transcript"](segments)
    print(f"  Found {len(clips)} clip candidates:")
    for i, clip in enumerate(clips, start=1):
        dur = clip["end_time"] - clip["start_time"]
        print(f"    {i}. [{clip['start_time']:.1f}s–{clip['end_time']:.1f}s] "
              f"({dur:.1f}s) {clip['title']}")

    print("[4/5] Cutting & adding subtitles...")
    clip_paths = deps["cut_clips"](video_path, clips)
    word_segments = None
    words_cache = deps["words_cache_path"](audio_path)
    if words_cache.exists():
        with words_cache.open("r", encoding="utf-8") as handle:
            word_segments = json.load(handle)

    deps["add_subtitles"](
        clip_paths, clips, segments, word_segments=word_segments
    )

    results: list[dict] = []
    if skip_upload:
        print("[5/5] Upload skipped (--skip-upload flag)")
        for i, (path, clip) in enumerate(zip(clip_paths, clips), start=1):
            results.append(
                {
                    "clip_number": i,
                    "title": clip["title"],
                    "duration": round(clip["end_time"] - clip["start_time"], 1),
                    "url": str(path),
                }
            )
    else:
        print("[5/5] Uploading to YouTube...")
        results = deps["upload_clips"](clip_paths, clips)

    uploaded_count = len(results)
    print(f"\n✅ Done! {uploaded_count} Shorts {'uploaded' if not skip_upload else 'created'}.")
    _print_summary(results)


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Turn a YouTube video into viral Shorts automatically."
    )
    parser.add_argument(
        "url",
        nargs="?",
        help="YouTube video URL (prompted if omitted)",
    )
    parser.add_argument(
        "--skip-upload",
        action="store_true",
        help="Skip YouTube upload (generate clips only)",
    )
    args = parser.parse_args()

    url = args.url
    if not url and sys.stdin.isatty():
        try:
            url = input("Enter YouTube video URL: ").strip()
        except EOFError:
            url = ""

    if not url:
        print(
            "Error: No URL provided. Pass a YouTube URL, for example: "
            '.venv/bin/python main.py "https://www.youtube.com/watch?v=VIDEO_ID"'
        )
        sys.exit(1)

    try:
        validate_config = _load_config_validator()
        validate_config(require_upload=not args.skip_upload)
        run_pipeline(url, skip_upload=args.skip_upload)
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        print(f"\n❌ Error: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
