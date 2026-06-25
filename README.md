# Shorts Bot

Automated pipeline that turns a long YouTube video into 6–7 viral-ready Shorts with AI-selected moments, burned-in karaoke subtitles, and automatic upload to your channel.

## What it does

1. **Download** — Fetches the video (max 1080p) and extracts audio via `yt-dlp`
2. **Transcribe** — Runs OpenAI Whisper (base model) with stable segment timestamps
3. **Analyze** — Sends the transcript to Gemini 1.5 Flash to pick the 6–7 funniest/most viral 20–30s moments
4. **Clip & subtitle** — Cuts segments, center-crops to 9:16 (1080×1920), adds fade in/out, burns ASS karaoke subtitles with ffmpeg
5. **Upload** — Publishes each clip to YouTube via Data API v3 (OAuth 2.0)

## Requirements

- Python 3.10+
- [ffmpeg](https://ffmpeg.org/) (required by moviepy, Whisper, and subtitle burning)
- Google Cloud project with **YouTube Data API v3** enabled
- Gemini API key

## Install

### 1. Clone / enter the project

```bash
cd ~/shorts-bot
```

### 2. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 4. Install ffmpeg

**macOS:**

```bash
brew install ffmpeg
```

**Ubuntu/Debian:**

```bash
sudo apt update && sudo apt install ffmpeg
```

**Windows:**

Download from [ffmpeg.org](https://ffmpeg.org/download.html) and add to PATH.

## Google Cloud setup (YouTube upload)

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a project (or select an existing one)
3. Enable **YouTube Data API v3**: APIs & Services → Library → search "YouTube Data API v3" → Enable
4. Configure OAuth consent screen: APIs & Services → OAuth consent screen → External → add your email as a test user
5. Create credentials: APIs & Services → Credentials → Create Credentials → **OAuth client ID** → Application type: **Desktop app**
6. Download the JSON file and save it as `client_secret.json` in the project root (or anywhere; set the path in `.env`)

## Environment variables

Copy the example file and fill in your keys:

```bash
cp .env.example .env
```

Edit `.env`:

| Variable | Description |
|---|---|
| `GEMINI_API_KEY` | API key from [Google AI Studio](https://aistudio.google.com/app/apikey) |
| `YOUTUBE_CLIENT_SECRET_PATH` | Path to your OAuth `client_secret.json` |
| `UPLOAD_PRIVACY` | `public`, `unlisted`, or `private` (default: `public`) |
| `WHISPER_MODEL` | Whisper model size (default: `base`) |
| `WHISPER_WORD_TIMESTAMPS` | Set to `true` for precise word timing; leave `false` if you hit OpenMP/libomp errors |
| `OUTPUT_DIR` | Final clips directory (default: `./output`) |
| `DOWNLOADS_DIR` | Temp downloads directory (default: `./downloads`) |

## First-run OAuth

The first time you upload, the script opens your browser for Google OAuth consent:

1. Sign in with the Google account that owns your YouTube channel
2. Grant permission to upload videos
3. A `token.json` file is saved in the project root — subsequent runs reuse it automatically

If `token.json` expires, the script refreshes it silently. Delete `token.json` to force re-authentication.

## Usage

```bash
# Full pipeline (download → transcribe → analyze → clip → upload)
python main.py "https://www.youtube.com/watch?v=VIDEO_ID"

# Or run interactively (prompts for URL)
python main.py

# Generate clips without uploading (useful for testing)
python main.py "https://www.youtube.com/watch?v=VIDEO_ID" --skip-upload
```

### Expected output

```
[1/5] Downloading video...
[2/5] Transcribing audio...
[3/5] Analyzing for best clips...
[4/5] Cutting & adding subtitles...
[5/5] Uploading to YouTube...

✅ Done! 7 Shorts uploaded.

================================================================================
#    Title                               Duration   YouTube URL
--------------------------------------------------------------------------------
1    When he said THAT 😂                 24.5s      https://www.youtube.com/shorts/abc123
...
================================================================================
```

## Project structure

```
shorts-bot/
├── main.py           # CLI entry point & pipeline orchestration
├── downloader.py     # yt-dlp video + audio download
├── transcriber.py    # Whisper transcription with JSON cache
├── analyzer.py       # Gemini clip selection & validation
├── clipper.py        # moviepy cut + 9:16 crop + fade
├── subtitler.py      # ASS karaoke subtitles + ffmpeg burn-in
├── uploader.py       # YouTube OAuth + upload
├── config.py         # Environment config
├── .env.example      # Template for secrets
├── requirements.txt
├── downloads/        # Temp files (gitignored)
└── output/           # Final clips (gitignored)
```

## Quota limits

YouTube Data API has a daily upload quota (~6 uploads/day on free tier). If quota is exceeded mid-run, remaining clips are saved to `output/remaining_clips.json` with instructions to resume later.

## Troubleshooting

| Issue | Fix |
|---|---|
| `client_secret.json` not found | Download from Google Cloud Console, set path in `.env` |
| ffmpeg not found | Install ffmpeg and ensure it's on your PATH |
| Whisper slow on CPU | Expected; use a shorter video or a GPU-enabled PyTorch build |
| Gemini returns invalid JSON | Re-run; the analyzer validates and will show the raw response on failure |
| Upload 403 quotaExceeded | Wait 24h or request quota increase in Google Cloud Console |

## License

MIT
