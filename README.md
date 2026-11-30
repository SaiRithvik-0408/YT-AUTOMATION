# Multi-Channel AI YouTube Shorts Automation

Automated pipeline that generates serialized, story-mode AI YouTube Shorts (45–59 seconds) with **multi-speaker voices**, **burned-in captions**, and **per-channel YouTube scheduling** — all controlled dynamically from `channels.xlsx`.

## Features
- **Excel Control Center (`channels.xlsx`)**:
  - Toggle any channel `enabled` (`TRUE` / `FALSE`) and `publish_to_youtube` (`TRUE` / `FALSE`).
  - Customize `niche`, `story_mode`, `max_episodes` (e.g., `6` for `gym`, `50` for `anime`), `narrator_voice`, `character_voices`, `visual_style`, caption colors, and per-channel `publish_hour` / `days_offset`.
  - Automatically logs every generated and scheduled video to the `Series_History` tab.
- **Story Mode + Multi-Voice Dialogue**:
  - Gemini writes serialized multi-part story scripts with a Narrator + distinct character roles (`voice_slot: 0, 1, 2...`).
  - Each character speaks in a different `edge-tts` neural voice, stitched cleanly with word-timed `.ass` captions burned into `1080x1920` MP4s.
- **AI Visuals**:
  - Uses Gemini Veo (`veo-2.0-generate-001`) with automatic fallback to Gemini Imagen (`imagen-3.0-generate-002`) + FFmpeg Ken Burns zoom.
- **Multi-Channel YouTube Scheduling**:
  - Each channel authenticates to its own YouTube account (`tokens/<channel_id>.json`) and schedules uploads via `publishAt`.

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
   Run the auth helper and sign into the corresponding Google/YouTube account/Brand Account for each channel:
   ```powershell
   .\.venv\Scripts\python.exe auth_channels.py
   ```
   Or authenticate a single channel:
   ```powershell
   .\.venv\Scripts\python.exe auth_channels.py --channel anime
   ```

## Usage

- **Generate a real AI sample video locally (no YouTube upload)**:
  ```powershell
  .\.venv\Scripts\python.exe run_pipeline.py --channel gym --skip-upload
  ```
- **Run all enabled channels in `channels.xlsx` and schedule to YouTube**:
  ```powershell
  .\.venv\Scripts\python.exe run_pipeline.py
  ```
