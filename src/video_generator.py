import os
import random
import subprocess
import time
from io import BytesIO
from pathlib import Path
from typing import Any

import imageio_ffmpeg
import requests
from google import genai
from google.genai import types
from PIL import Image

from src.local_video_builder import (
    THEMES,
    build_local_scene_image,
    build_watermark_png,
    composite_overlay_on_photo,
)
from src.tts_captions import get_media_duration


ROOT_DIR = Path(__file__).resolve().parent.parent
GAMEPLAY_DIR = ROOT_DIR / "backgrounds" / "gameplay"
MUSIC_DIR = ROOT_DIR / "backgrounds" / "music"


def _find_bg_music(channel_id: str) -> Path | None:
    if not MUSIC_DIR.exists():
        return None
    for stem in (channel_id, "default"):
        for ext in (".mp3", ".wav", ".m4a"):
            cand = MUSIC_DIR / f"{stem}{ext}"
            if cand.exists():
                return cand
    all_tracks: list[Path] = []
    for ext in ("*.mp3", "*.wav", "*.m4a"):
        all_tracks.extend(MUSIC_DIR.glob(ext))
    return random.choice(all_tracks) if all_tracks else None


WIDTH = 1080
HEIGHT = 1920
FPS = 30


def _create_fallback_image(prompt: str, title: str, scene_idx: int, out_path: Path) -> None:
    """Create a clean 9:16 stylized gradient frame for dry-runs or offline fallback."""
    palettes = [
        ((18, 18, 36), (72, 32, 110)),
        ((15, 32, 39), (44, 83, 100)),
        ((40, 16, 24), (115, 40, 55)),
        ((20, 35, 25), (50, 95, 65)),
    ]
    c1, c2 = palettes[scene_idx % len(palettes)]
    img = Image.new("RGB", (WIDTH, HEIGHT), c1)
    draw = ImageDraw.Draw(img)
    for y in range(HEIGHT):
        t = y / HEIGHT
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (WIDTH, y)], fill=(r, g, b))

    font = ImageFont.load_default()
    draw.text((80, 180), f"{title} | Scene {scene_idx + 1}", fill=(255, 255, 255), font=font)
    draw.text((80, 240), prompt[:90], fill=(220, 220, 220), font=font)
    img.save(out_path)


def _image_to_static_clip(image_path: Path, duration: float, clip_path: Path) -> None:
    """Convert a crisp 9:16 image into a steady MP4 clip without zoompan jitter."""
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [
        ffmpeg_exe,
        "-y",
        "-loop",
        "1",
        "-i",
        str(image_path),
        "-t",
        f"{duration:.2f}",
        "-vf",
        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,crop={WIDTH}:{HEIGHT},fps={FPS},setsar=1",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        str(clip_path),
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def _try_free_relevant_image(
    channel_cfg: dict[str, Any],
    episode_data: dict[str, Any],
    scene: dict[str, Any],
    scene_idx: int,
    out_path: Path,
    used_urls: set[str] | None = None,
) -> bool:
    """Fetch a relevant, realistic free photo via Openverse or Wikimedia Commons."""
    cid = channel_cfg.get("id", "gym")
    niche_keywords = {
        "gym": "gym workout barbell fitness",
        "anime": "japan neon samurai",
        "spiritual": "temple meditation sunrise",
        "news": "technology city skyline",
        "cooking": "cooking food recipe kitchen chef",
    }
    raw_prompt = str(scene.get("visual_prompt", "")).replace("realistic", "").strip()
    focus = str(scene.get("caption_focus", "")).strip()
    # Combine scene-specific keywords with niche so every scene gets a unique realistic photo
    niche_fallback = niche_keywords.get(cid, cid)
    query = f"{raw_prompt[:45]} {focus[:25]}".strip() or niche_fallback
    headers = {"User-Agent": "YT-Automation/1.0 (https://github.com/SaiRithvik-0408/YT-AUTOMATION)"}
    seen = used_urls if used_urls is not None else set()

    # 1. Try Openverse (first with specific scene query, then broad niche fallback)
    for ov_query in dict.fromkeys([query, niche_fallback]):
        try:
            r = requests.get(
                "https://api.openverse.org/v1/images/",
                params={"q": ov_query, "category": "photograph", "page_size": 15},
                headers=headers,
                timeout=12,
            )
            if r.status_code == 200:
                results = r.json().get("results", [])
                for offset in range(len(results)):
                    pick = results[(scene_idx + offset) % len(results)]
                    img_url = pick.get("url")
                    if not img_url or img_url in seen:
                        continue
                    try:
                        img_resp = requests.get(img_url, headers=headers, timeout=15)
                        if img_resp.status_code == 200 and len(img_resp.content) > 8000:
                            photo = Image.open(BytesIO(img_resp.content))
                            composite_overlay_on_photo(photo, channel_cfg, episode_data, scene, out_path)
                            seen.add(img_url)
                            return True
                    except Exception:
                        continue
        except Exception as exc:
            print(f"[Openverse fallback] {exc}")

    # 2. Try Wikimedia Commons
    try:
        r = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "search",
                "gsrsearch": query,
                "gsrnamespace": 6,
                "gsrlimit": 15,
                "prop": "imageinfo",
                "iiprop": "url|mime",
                "format": "json",
            },
            headers=headers,
            timeout=12,
        )
        if r.status_code == 200:
            pages = list((r.json().get("query") or {}).get("pages", {}).values())
            valid_urls = []
            for p in pages:
                for info in p.get("imageinfo", []):
                    mime = info.get("mime", "")
                    url = info.get("url")
                    if mime in {"image/jpeg", "image/png"} and url and url not in seen:
                        valid_urls.append(url)
            if valid_urls:
                img_url = valid_urls[scene_idx % len(valid_urls)]
                img_resp = requests.get(img_url, headers=headers, timeout=15)
                if img_resp.status_code == 200 and len(img_resp.content) > 8000:
                    photo = Image.open(BytesIO(img_resp.content))
                    composite_overlay_on_photo(photo, channel_cfg, episode_data, scene, out_path)
                    seen.add(img_url)
                    return True
    except Exception as exc:
        print(f"[Wikimedia fallback] {exc}")

    return False


def _ensure_gameplay_clips() -> None:
    """Auto-download a free public-domain gameplay clip from Archive.org if folder is empty."""
    GAMEPLAY_DIR.mkdir(parents=True, exist_ok=True)
    existing = []
    for ext in ("*.mp4", "*.mov", "*.mkv", "*.webm"):
        existing.extend(GAMEPLAY_DIR.glob(ext))
    if existing:
        return

    headers = {"User-Agent": "YT-Automation/1.0"}
    try:
        search = requests.get(
            "https://archive.org/advancedsearch.php",
            params={
                "q": "mediatype:movies AND (minecraft OR parkour OR gameplay) AND format:MPEG4",
                "fl[]": "identifier",
                "rows": 8,
                "output": "json",
            },
            headers=headers,
            timeout=15,
        )
        search.raise_for_status()
        docs = search.json().get("response", {}).get("docs", [])
        for doc in docs:
            ident = doc.get("identifier")
            if not ident:
                continue
            meta = requests.get(f"https://archive.org/metadata/{ident}", headers=headers, timeout=15).json()
            for f in meta.get("files", []):
                name = str(f.get("name", ""))
                size = int(f.get("size") or 0)
                if name.lower().endswith(".mp4") and 1_000_000 <= size <= 45_000_000:
                    dl_url = f"https://archive.org/download/{ident}/{name}"
                    out_file = GAMEPLAY_DIR / f"{ident}.mp4"
                    print(f"[Gameplay] Downloading free gameplay clip: {dl_url}")
                    with requests.get(dl_url, headers=headers, stream=True, timeout=60) as r:
                        r.raise_for_status()
                        with out_file.open("wb") as fp:
                            for chunk in r.iter_content(chunk_size=65536):
                                if chunk:
                                    fp.write(chunk)
                    return
    except Exception as exc:
        print(f"[Gameplay auto-fetch] {exc}")


def _try_random_gameplay_clip(channel_id: str, out_path: Path, duration: float) -> bool:
    """Pick a random gameplay video from backgrounds/gameplay/clips (or channel/root folder)."""
    candidates: list[Path] = []
    clips_dir = GAMEPLAY_DIR / "clips"
    for folder in [ROOT_DIR / "backgrounds" / channel_id, clips_dir]:
        if folder.exists():
            for ext in ("*.mp4", "*.mov", "*.mkv", "*.webm"):
                candidates.extend(folder.glob(ext))
    if not candidates:
        _ensure_gameplay_clips()
        if GAMEPLAY_DIR.exists():
            for ext in ("*.mp4", "*.mov", "*.mkv", "*.webm"):
                candidates.extend(GAMEPLAY_DIR.glob(ext))
    if not candidates:
        return False

    chosen = random.choice(candidates)
    clip_dur = get_media_duration(chosen)
    start_sec = 0.0
    if clip_dur > duration + 2:
        start_sec = random.uniform(0, clip_dur - duration - 1)

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run(
        [
            ffmpeg_exe,
            "-y",
            "-ss",
            f"{start_sec:.2f}",
            "-stream_loop",
            "-1",
            "-i",
            str(chosen),
            "-t",
            f"{duration:.2f}",
            "-vf",
            f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,crop={WIDTH}:{HEIGHT},fps={FPS},setsar=1,eq=brightness=-0.08",
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(out_path),
        ],
        check=True,
        capture_output=True,
    )
    return True


def _try_pexels_video(query: str, out_path: Path) -> bool:
    """Fetch a free 9:16 HD stock video from Pexels if PEXELS_API_KEY is set."""
    pexels_key = os.getenv("PEXELS_API_KEY", "").strip()
    if not pexels_key:
        return False
    try:
        resp = requests.get(
            "https://api.pexels.com/videos/search",
            headers={"Authorization": pexels_key},
            params={"query": query[:80], "orientation": "portrait", "per_page": 3},
            timeout=20,
        )
        resp.raise_for_status()
        videos = resp.json().get("videos", [])
        for v in videos:
            files = sorted(
                v.get("video_files", []),
                key=lambda f: f.get("width", 0),
                reverse=True,
            )
            for vf in files:
                link = vf.get("link")
                if link and vf.get("file_type") == "video/mp4":
                    vid_data = requests.get(link, timeout=60)
                    vid_data.raise_for_status()
                    out_path.write_bytes(vid_data.content)
                    return True
    except Exception as exc:
        print(f"[Pexels fallback] Could not fetch stock video ({exc}); trying Gemini Image...")
    return False


def _try_veo_clip(client: genai.Client, prompt: str, out_path: Path) -> bool:
    """Attempt to generate a 9:16 video clip using Gemini Veo (if enabled)."""
    if os.getenv("GEMINI_ENABLE_VEO", "false").lower() != "true":
        return False
    veo_model = os.getenv("GEMINI_VEO_MODEL", "veo-2.0-generate-001")
    try:
        operation = client.models.generate_videos(
            model=veo_model,
            prompt=prompt,
            config=types.GenerateVideosConfig(
                aspect_ratio="9:16",
                number_of_videos=1,
            ),
        )
        deadline = time.time() + 240
        while not operation.done and time.time() < deadline:
            time.sleep(10)
            operation = client.operations.get(operation)

        if operation.done and operation.response and operation.response.generated_videos:
            video = operation.response.generated_videos[0]
            client.files.download(file=video.video)
            video.video.save(str(out_path))
            return True
    except Exception as exc:
        print(f"[Veo fallback] Could not generate video via Veo ({exc}); trying Imagen...")
    return False


def _try_imagen_image(client: genai.Client, prompt: str, out_path: Path) -> bool:
    """Attempt to generate a 9:16 image using Gemini image generation."""
    gemini_img_model = os.getenv("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image")
    try:
        response = client.models.generate_content(
            model=gemini_img_model,
            contents=f"Generate a 9:16 vertical cinematic image, no text or watermarks: {prompt}",
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE"],
                image_config=types.ImageConfig(aspect_ratio="9:16"),
            ),
        )
        for part in response.candidates[0].content.parts:
            if part.inline_data and part.inline_data.data:
                Image.open(BytesIO(part.inline_data.data)).resize((WIDTH, HEIGHT)).save(out_path)
                return True
    except Exception as exc:
        print(f"[Gemini Image fallback] Could not generate via {gemini_img_model} ({exc}); using stylized frame...")

    if os.getenv("GEMINI_ENABLE_IMAGEN", "false").lower() != "true":
        return False

    imagen_model = os.getenv("GEMINI_IMAGEN_MODEL", "imagen-3.0-generate-002")
    try:
        result = client.models.generate_images(
            model=imagen_model,
            prompt=prompt,
            config=types.GenerateImagesConfig(
                number_of_images=1,
                aspect_ratio="9:16",
                output_mime_type="image/png",
            ),
        )
        if result.generated_images:
            img_bytes = result.generated_images[0].image.image_bytes
            Image.open(BytesIO(img_bytes)).resize((WIDTH, HEIGHT)).save(out_path)
            return True
    except Exception as exc:
        print(f"[Imagen fallback] Could not generate image via Imagen ({exc}); using stylized frame...")
    return False


def render_short_video(
    channel_cfg: dict[str, Any],
    episode_data: dict[str, Any],
    audio_path: Path,
    ass_path: Path,
    total_duration: float,
    work_dir: Path,
    dry_run: bool = False,
) -> Path:
    """Generate scene visuals, concatenate, add voiceover, and burn in captions."""
    scenes = episode_data["scenes"]
    # Keep Shorts right at the 55s-59s YouTube Shorts max limit
    target_duration = min(59.0, max(55.0, total_duration))
    per_scene_dur = max(3.0, target_duration / max(1, len(scenes)))
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    client = None
    if not dry_run:
        api_key = os.getenv("GEMINI_API_KEY")
        if api_key:
            client = genai.Client(api_key=api_key)

    clip_paths: list[Path] = []
    used_urls: set[str] = set()
    for idx, scene in enumerate(scenes):
        prompt = scene["visual_prompt"]
        raw_clip = work_dir / f"scene_{idx}_raw.mp4"
        norm_clip = work_dir / f"scene_{idx}.mp4"
        img_path = work_dir / f"scene_{idx}.png"

        generated_video = False
        use_gameplay_mix = os.getenv("USE_GAMEPLAY_BG", "false").lower() == "true"
        # When USE_GAMEPLAY_BG=true, alternate gameplay clips (odd scenes) with AI/relevant images (even scenes)
        if use_gameplay_mix and idx % 2 == 1:
            generated_video = _try_random_gameplay_clip(channel_cfg["id"], norm_clip, per_scene_dur)

        if not generated_video and not dry_run:
            generated_video = _try_pexels_video(scene.get("caption_focus") or prompt, raw_clip)
        if not generated_video and client is not None:
            generated_video = _try_veo_clip(client, prompt, raw_clip)

        if generated_video and not (use_gameplay_mix and idx % 2 == 1):
            # Normalize Veo/Pexels clip to 1080x1920 @ 30fps and exact scene duration
            subprocess.run(
                [
                    ffmpeg_exe,
                    "-y",
                    "-stream_loop",
                    "-1",
                    "-i",
                    str(raw_clip),
                    "-t",
                    f"{per_scene_dur:.2f}",
                    "-vf",
                    f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,crop={WIDTH}:{HEIGHT},fps={FPS},setsar=1",
                    "-an",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    str(norm_clip),
                ],
                check=True,
                capture_output=True,
            )
        elif not generated_video:
            got_image = False
            if client is not None and not dry_run:
                got_image = _try_imagen_image(client, prompt, img_path)
            if not got_image:
                got_image = _try_free_relevant_image(
                    channel_cfg, episode_data, scene, idx, img_path, used_urls=used_urls
                )
            if got_image:
                _image_to_static_clip(img_path, per_scene_dur, norm_clip)
            elif _try_random_gameplay_clip(channel_cfg["id"], norm_clip, per_scene_dur):
                pass
            else:
                build_local_scene_image(channel_cfg, episode_data, scene, idx, img_path)
                _image_to_static_clip(img_path, per_scene_dur, norm_clip)

        clip_paths.append(norm_clip)

    concat_list = work_dir / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.name}'" for p in clip_paths),
        encoding="utf-8",
    )

    merged_video = work_dir / "merged_visuals.mp4"
    subprocess.run(
        [
            ffmpeg_exe,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            concat_list.name,
            "-c",
            "copy",
            merged_video.name,
        ],
        cwd=work_dir,
        check=True,
        capture_output=True,
    )

    final_video = work_dir / f"{channel_cfg['id']}_part_{episode_data['part_number']}.mp4"
    wave_hex = THEMES.get(channel_cfg.get("id", "gym"), THEMES["gym"])["wave_hex"]
    wm_text = channel_cfg.get("watermark_text") or f"{channel_cfg.get('id', 'yt').upper()} BRO"
    wm_path = build_watermark_png(wm_text, work_dir / "watermark.png")
    bg_music = _find_bg_music(channel_cfg.get("id", "gym"))

    # Overlay voice-synced waveform, channel watermark badge, burn ASS captions, and mux voiceover (+ optional bg music)
    filter_complex = (
        f"[1:a]showwaves=s=960x160:mode=cline:rate={FPS}:colors={wave_hex}[waves];"
        f"[0:v][waves]overlay=(W-w)/2:1180[with_wave];"
        f"[with_wave][2:v]overlay=(W-w)/2:1760[with_wm];"
        f"[with_wm]subtitles={ass_path.name}[vout]"
    )
    ff_inputs = [
        "-i", merged_video.name,
        "-i", audio_path.name,
        "-i", wm_path.name,
    ]
    audio_map = "1:a"
    if bg_music is not None:
        ff_inputs.extend(["-stream_loop", "-1", "-i", str(bg_music)])
        filter_complex += ";[1:a]apad[voice_pad];[3:a]volume=0.12[bgm];[voice_pad][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]"
        audio_map = "[aout]"
        audio_filters = []
    else:
        audio_filters = ["-af", "apad"]

    subprocess.run(
        [
            ffmpeg_exe,
            "-y",
            *ff_inputs,
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            audio_map,
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            *audio_filters,
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-t",
            f"{target_duration:.2f}",
            final_video.name,
        ],
        cwd=work_dir,
        check=True,
        capture_output=True,
    )

    return final_video
