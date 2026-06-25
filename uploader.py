"""Upload clips to YouTube via Data API v3 with OAuth 2.0."""

import json
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from config import (
    OUTPUT_DIR,
    TOKEN_PATH,
    UPLOAD_PRIVACY,
    YOUTUBE_CLIENT_SECRET_PATH,
    YOUTUBE_SCOPES,
)


def _get_authenticated_service():
    """
    Load or refresh OAuth credentials and return a YouTube API service.

    On first run, opens a browser for OAuth consent and saves token.json.
    """
    creds = None

    if TOKEN_PATH.exists():
        try:
            creds = Credentials.from_authorized_user_file(
                str(TOKEN_PATH), YOUTUBE_SCOPES
            )
        except Exception as exc:
            print(f"  Warning: could not load token.json ({exc}), re-authenticating...")

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception as exc:
                raise RuntimeError(f"Failed to refresh OAuth token: {exc}") from exc
        else:
            secret_path = Path(YOUTUBE_CLIENT_SECRET_PATH)
            if not secret_path.exists():
                raise FileNotFoundError(
                    f"Client secret not found at {secret_path}. "
                    "Download from Google Cloud Console."
                )
            try:
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(secret_path), YOUTUBE_SCOPES
                )
                creds = flow.run_local_server(port=0)
            except Exception as exc:
                raise RuntimeError(f"OAuth authentication failed: {exc}") from exc

        try:
            with TOKEN_PATH.open("w", encoding="utf-8") as handle:
                handle.write(creds.to_json())
            print(f"  OAuth token saved to {TOKEN_PATH}")
        except OSError as exc:
            print(f"  Warning: could not save token.json: {exc}")

    try:
        return build("youtube", "v3", credentials=creds)
    except Exception as exc:
        raise RuntimeError(f"Failed to build YouTube API client: {exc}") from exc


def _save_remaining_clips(remaining: list[dict]) -> Path:
    """Save remaining clips metadata when upload quota is exceeded."""
    path = OUTPUT_DIR / "remaining_clips.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(remaining, handle, indent=2)
    return path


def upload_clips(
    clip_paths: list[Path],
    clips: list[dict],
) -> list[dict]:
    """
    Upload each clip to YouTube as a Short.

    Args:
        clip_paths: Local MP4 file paths.
        clips: Clip metadata with title and description from Gemini.

    Returns:
        List of result dicts: {clip_number, title, duration, url}.

    Raises:
        RuntimeError: If authentication fails (non-quota errors).
    """
    try:
        youtube = _get_authenticated_service()
    except Exception as exc:
        raise RuntimeError(str(exc)) from exc

    results: list[dict] = []
    quota_exceeded = False

    for index, (clip_path, clip_info) in enumerate(
        zip(clip_paths, clips), start=1
    ):
        if quota_exceeded:
            break

        title = f"{clip_info['title']} #Shorts"
        description = (
            f"{clip_info['description']}\n\n#Shorts #Funny #Viral"
        )
        duration = clip_info["end_time"] - clip_info["start_time"]

        body = {
            "snippet": {
                "title": title[:100],
                "description": description,
                "categoryId": "24",
            },
            "status": {
                "privacyStatus": UPLOAD_PRIVACY,
                "selfDeclaredMadeForKids": False,
            },
        }

        media = MediaFileUpload(
            str(clip_path),
            mimetype="video/mp4",
            resumable=True,
            chunksize=1024 * 1024,
        )

        try:
            request = youtube.videos().insert(
                part="snippet,status",
                body=body,
                media_body=media,
            )
            response = None
            while response is None:
                status, response = request.next_chunk()
                if status:
                    pct = int(status.progress() * 100)
                    print(f"  Uploading clip {index}: {pct}%")

            video_id = response.get("id", "")
            url = f"https://www.youtube.com/shorts/{video_id}"
            print(f"  ✅ Uploaded clip {index}: {url}")

            results.append(
                {
                    "clip_number": index,
                    "title": clip_info["title"],
                    "duration": round(duration, 1),
                    "url": url,
                }
            )

        except HttpError as exc:
            error_reason = ""
            try:
                error_reason = exc.error_details[0].get("reason", "")
            except (IndexError, AttributeError):
                pass

            if exc.resp.status == 403 and error_reason in (
                "quotaExceeded",
                "dailyLimitExceeded",
                "uploadLimitExceeded",
            ):
                remaining = [
                    {
                        "clip_number": i,
                        "path": str(p),
                        "title": c["title"],
                        "description": c["description"],
                    }
                    for i, (p, c) in enumerate(
                        zip(clip_paths[index - 1 :], clips[index - 1 :]),
                        start=index,
                    )
                ]
                saved_path = _save_remaining_clips(remaining)
                print(
                    f"\n⚠️  YouTube API quota exceeded after {index - 1} uploads."
                )
                print(f"   Remaining clips saved to: {saved_path}")
                print(
                    "   To resume: re-run upload for the saved clips after "
                    "quota resets, or upload manually from ./output/."
                )
                quota_exceeded = True
            else:
                raise RuntimeError(
                    f"Upload failed for clip {index}: {exc}"
                ) from exc
        except Exception as exc:
            raise RuntimeError(
                f"Upload failed for clip {index}: {exc}"
            ) from exc

    return results
