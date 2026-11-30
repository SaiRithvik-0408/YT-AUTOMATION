# Multi-Channel AI YouTube Shorts Automation

Automated pipeline that generates serialized, multi-part AI YouTube Shorts with burned-in captions and schedules them independently across multiple YouTube channels (`gym`, `anime`, `spiritual`, `news`, or any custom channel you add).

## Features
- **Multi-Channel Isolation**: Each channel in `channels.json` has its own niche, voiceover, visual style, caption colors, publish schedule, OAuth token (`tokens/<id>.json`), and series state (`state/<id>.json`).
- **Serialized Story Continuity**: Tracks active series, episode numbers (`Part 1`, `Part 2`, ...), episode summaries, and cliffhangers so every video continues the channel's story arc and automatically starts a new series after the finale.
- **AI Video + Burned-in Captions**:
  - Script & storyboard via Gemini (`google-genai`).
  - Voiceover & word-level timing via `edge-tts`.
  - Visuals via Gemini Veo (with automatic fallback to Gemini Imagen + FFmpeg Ken Burns zoom).
  - High-contrast 9:16 burned-in `.ass` captions via `imageio-ffmpeg`.
- **YouTube Scheduling**: Uploads as `private` with `publishAt` set to each channel's configured publish time via YouTube Data API v3.

## One-Time Setup

1. **Configure Gemini API Key**:
   Copy `.env.example` to `.env` and set `GEMINI_API_KEY`:
   ```powershell
   Copy-Item .env.example .env
   ```

2. **Configure YouTube Data API v3**:
   - In Google Cloud Console, enable **YouTube Data API v3**.
   - Create **OAuth 2.0 Client ID** credentials (Application type: **Desktop app**).
   - Download the JSON file and save it as `client_secrets.json` in this folder.

3. **Authenticate Each YouTube Channel**:
   Run the auth helper and sign into the corresponding Google/YouTube account for each channel:
   ```powershell
   .\.venv\Scripts\python.exe auth_channels.py
   ```
   Or authenticate a single channel:
   ```powershell
   .\.venv\Scripts\python.exe auth_channels.py --channel gym
   ```

## Usage

- **Dry-run test** (no API keys or YouTube upload needed):
  ```powershell
  .\.venv\Scripts\python.exe run_pipeline.py --channel gym --dry-run
  ```
- **Generate real AI video locally without uploading**:
  ```powershell
  .\.venv\Scripts\python.exe run_pipeline.py --channel gym --skip-upload
  ```
- **Run all enabled channels and schedule to YouTube**:
  ```powershell
  .\.venv\Scripts\python.exe run_pipeline.py
  ```
