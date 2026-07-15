# Shorts Bot

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Whisper](https://img.shields.io/badge/Whisper-transcription-412991)](https://github.com/openai/whisper)
[![Gemini](https://img.shields.io/badge/Gemini-clip%20selection-8E75B2?logo=googlegemini&logoColor=white)](https://ai.google.dev/)
[![YouTube](https://img.shields.io/badge/YouTube-Data%20API-FF0000?logo=youtube&logoColor=white)](https://developers.google.com/youtube/v3)

Turn a long YouTube video into six or seven vertical Shorts with AI-selected moments, burned-in karaoke subtitles, and optional automatic upload.

## Pipeline

```text
YouTube URL
    ↓ yt-dlp
Video + audio
    ↓ OpenAI Whisper
Timestamped transcript
    ↓ Gemini
6–7 candidate moments
    ↓ MoviePy + FFmpeg
9:16 clips with ASS subtitles
    ↓ YouTube Data API
Uploaded Shorts
```

## Features

- Downloads source video and audio with `yt-dlp`
- Transcribes locally with the OpenAI Whisper base model
- Uses Gemini to identify 20–30 second moments and generate titles
- Center-crops video to 1080×1920 with short fades
- Generates and burns karaoke-style ASS subtitles
- Uploads through YouTube OAuth 2.0 with configurable privacy
- Saves unfinished upload metadata if YouTube quota is exhausted
- Supports clip generation without uploading through `--skip-upload`

## Requirements

- Python 3.10 or later
- FFmpeg available on the system path
- A Gemini API key
- For uploads: a Google Cloud project with YouTube Data API v3 enabled
- For uploads: an OAuth client of type **Desktop app**

Whisper is compute-intensive. A GPU-enabled PyTorch installation can significantly improve transcription speed for long videos.

## Installation

```bash
git clone https://github.com/anant-x/shorts-bot.git
cd shorts-bot

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Install FFmpeg if needed:

```bash
# macOS
brew install ffmpeg

# Ubuntu/Debian
sudo apt-get update && sudo apt-get install -y ffmpeg
```

## Configuration

Create `.env` in the repository root:

```dotenv
GEMINI_API_KEY=your_gemini_api_key
YOUTUBE_CLIENT_SECRET_PATH=./client_secret.json
UPLOAD_PRIVACY=private
WHISPER_MODEL=base
WHISPER_WORD_TIMESTAMPS=false
OUTPUT_DIR=./output
DOWNLOADS_DIR=./downloads
```

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `GEMINI_API_KEY` | Yes | — | Selects and describes candidate clips |
| `YOUTUBE_CLIENT_SECRET_PATH` | For uploads | `./client_secret.json` | Desktop OAuth client file |
| `UPLOAD_PRIVACY` | No | `public` | `public`, `unlisted`, or `private` |
| `WHISPER_MODEL` | No | `base` | Whisper model size |
| `WHISPER_WORD_TIMESTAMPS` | No | `false` | Enables more precise word-level subtitle timing |
| `OUTPUT_DIR` | No | `./output` | Final clips and resume metadata |
| `DOWNLOADS_DIR` | No | `./downloads` | Source video, audio, and transcript cache |

For safer testing, start with `UPLOAD_PRIVACY=private`.

## YouTube OAuth Setup

1. Enable **YouTube Data API v3** in Google Cloud Console.
2. Configure the OAuth consent screen and add your account as a test user if required.
3. Create an OAuth client of type **Desktop app**.
4. Download the client file as `client_secret.json`, or update `YOUTUBE_CLIENT_SECRET_PATH`.
5. Run an upload. The local browser flow creates `token.json` for future runs.

If the refresh token becomes invalid, delete `token.json` and authenticate again.

## Usage

```bash
# Full pipeline: download, transcribe, analyze, render, and upload
python main.py "https://www.youtube.com/watch?v=VIDEO_ID"

# Prompt for a URL interactively
python main.py

# Generate local clips without uploading
python main.py "https://www.youtube.com/watch?v=VIDEO_ID" --skip-upload
```

Finished clips are written to `output/`. Temporary downloads and transcript caches are written to `downloads/`.

## Project Structure

```text
.
├── main.py            # CLI and pipeline orchestration
├── config.py          # Environment configuration
├── downloader.py      # yt-dlp video and audio download
├── transcriber.py     # Whisper transcription and cache
├── analyzer.py        # Gemini moment selection and validation
├── clipper.py         # Video cutting and 9:16 conversion
├── subtitler.py       # ASS subtitle generation and FFmpeg burn-in
├── uploader.py        # YouTube OAuth and resumable upload
└── requirements.txt   # Python dependencies
```

## YouTube Quota

YouTube uploads are expensive in API quota units. A typical default daily quota may allow roughly six uploads before the API returns `quotaExceeded`. If that happens, remaining items are saved to `output/remaining_clips.json`.

## Troubleshooting

| Problem | Suggested fix |
| --- | --- |
| FFmpeg is not found | Install FFmpeg and confirm `ffmpeg -version` works |
| Whisper is slow | Use a shorter source, a smaller model, or GPU-enabled PyTorch |
| Gemini returns invalid JSON | Retry; the analyzer validates the model response |
| OAuth client is rejected | Confirm the client type is Desktop app |
| Upload returns `quotaExceeded` | Wait for quota reset or request a larger quota |
| Word timestamps cause native-library errors | Set `WHISPER_WORD_TIMESTAMPS=false` |

## Security and Content Notes

- Never commit `.env`, `client_secret.json`, or `token.json`.
- Review source-video rights and YouTube reuse policies before publishing clips.
- AI-selected titles and moments should be reviewed before public upload.
- Keep OAuth scopes and API keys limited to the intended project.

## License

No license file is currently included. Until one is added, the repository remains all rights reserved by its owner.
