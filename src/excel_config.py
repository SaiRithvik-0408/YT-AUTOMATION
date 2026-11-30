from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill


ROOT_DIR = Path(__file__).resolve().parent.parent
EXCEL_PATH = ROOT_DIR / "channels.xlsx"

CHANNELS_HEADERS = [
    "id",
    "enabled",
    "publish_to_youtube",
    "channel_name",
    "niche",
    "story_mode",
    "max_episodes",
    "tone",
    "language",
    "narrator_voice",
    "character_voices",
    "visual_style",
    "caption_font_size",
    "caption_text_color",
    "caption_highlight_color",
    "caption_stroke_color",
    "publish_timezone",
    "publish_hour",
    "publish_minute",
    "days_offset",
    "token_file",
    "watermark_text",
    "last_generated_at",
    "last_uploaded_at",
]

HISTORY_HEADERS = [
    "generated_at",
    "uploaded_at",
    "channel_id",
    "series_title",
    "part_number",
    "total_parts",
    "youtube_title",
    "video_path",
    "video_id",
    "publish_at",
    "status",
]

DEFAULT_ROWS = [
    [
        "gym",
        True,
        True,
        "Iron & Discipline",
        "Practical gym tips, hypertrophy science, exercise form fixes, and actionable workout advice",
        False,
        1,
        "high-energy, direct fitness coach sharing practical gym tips",
        "en-US",
        "en-US-AndrewNeural",
        "en-US-GuyNeural, en-US-JennyNeural",
        "realistic photography of gym workout, barbell training, athlete lifting weights, 9:16 vertical",
        64,
        "#FFFFFF",
        "#FF4500",
        "#000000",
        "Asia/Kolkata",
        18,
        0,
        0,
        "tokens/gym.json",
        "GYM BRO",
        "",
        "",
    ],
    [
        "anime",
        True,
        True,
        "Shinobi Lore",
        "Original serialized dark-fantasy anime story arcs with multi-character dialogue and cliffhangers",
        True,
        50,
        "dramatic, suspenseful, cinematic anime storytelling with distinct character voices",
        "en-US",
        "en-US-SteffanNeural",
        "en-US-DavisNeural, en-US-AriaNeural, en-US-TonyNeural",
        "high-budget Japanese anime illustration, dramatic cel-shading, glowing aura effects, dynamic camera angle, 9:16 vertical",
        64,
        "#FFFFFF",
        "#00E5FF",
        "#000000",
        "Asia/Kolkata",
        19,
        0,
        0,
        "tokens/anime.json",
        "ANIME BRO",
        "",
        "",
    ],
    [
        "spiritual",
        False,
        True,
        "Inner Stillness",
        "Ancient wisdom, mindfulness parables, Stoic and Eastern philosophy told as master-student dialogues",
        True,
        7,
        "calm, deeply reflective, poetic master and disciple storytelling",
        "en-US",
        "en-US-AvaNeural",
        "en-US-BrianNeural, en-US-EmmaNeural",
        "serene golden-hour mountain temple, mist, warm sunlight rays, peaceful spiritual aesthetic, 9:16 vertical",
        60,
        "#FFF8E7",
        "#FFD700",
        "#1A120B",
        "Asia/Kolkata",
        7,
        0,
        1,
        "tokens/spiritual.json",
        "SPIRITUAL BRO",
        "",
        "",
    ],
    [
        "news",
        False,
        True,
        "Daily Pulse",
        "Developing global tech, AI, and world news explained as a connected multi-day story arc",
        True,
        5,
        "crisp, authoritative, investigative anchor and analyst dialogue",
        "en-US",
        "en-US-BrianNeural",
        "en-US-ChristopherNeural, en-US-MichelleNeural",
        "sleek modern newsroom motion graphics, futuristic tech cityscapes, crisp editorial photography, 9:16 vertical",
        62,
        "#FFFFFF",
        "#38BDF8",
        "#0F172A",
        "Asia/Kolkata",
        20,
        0,
        0,
        "tokens/news.json",
        "NEWS BRO",
        "",
        "",
    ],
    [
        "cooking",
        False,
        True,
        "Flavor & Flame",
        "Quick high-protein recipes, street food secrets, and step-by-step cooking guides",
        False,
        1,
        "warm, energetic chef sharing mouth-watering recipes and kitchen tips",
        "en-US",
        "en-US-JennyNeural",
        "en-US-AndrewNeural, en-US-AriaNeural",
        "warm golden-hour kitchen lighting, sizzling pan closeups, vibrant food photography, 9:16 vertical",
        64,
        "#FFFFFF",
        "#FFA500",
        "#000000",
        "Asia/Kolkata",
        17,
        0,
        0,
        "tokens/cooking.json",
        "COOKING BRO",
        "",
        "",
    ],
]


def _to_bool(val: Any, default: bool = True) -> bool:
    if isinstance(val, bool):
        return val
    if val is None:
        return default
    return str(val).strip().lower() in {"1", "true", "yes", "y", "on"}


def create_default_excel(path: Path = EXCEL_PATH) -> Path:
    """Create channels.xlsx with toggleable channel settings and Series_History tab."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Channels"
    ws.append(CHANNELS_HEADERS)

    header_fill = PatternFill(start_color="1F2937", end_color="1F2937", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font

    for row in DEFAULT_ROWS:
        ws.append(row)

    ws.freeze_panes = "B2"

    hist = wb.create_sheet("Series_History")
    hist.append(HISTORY_HEADERS)
    for cell in hist[1]:
        cell.fill = header_fill
        cell.font = header_font
    hist.freeze_panes = "A2"

    wb.save(path)
    return path


def load_channels_from_excel(path: Path = EXCEL_PATH) -> list[dict[str, Any]]:
    """Load channel configurations from channels.xlsx (creating default if missing)."""
    if not path.exists():
        create_default_excel(path)

    wb = load_workbook(path, data_only=True)
    ws = wb["Channels"]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []

    headers = [str(h).strip() for h in rows[0]]
    channels: list[dict[str, Any]] = []
    for raw in rows[1:]:
        if not raw or not raw[0]:
            continue
        row = dict(zip(headers, raw))
        char_voices_raw = str(row.get("character_voices") or "").strip()
        char_voices = [v.strip() for v in char_voices_raw.split(",") if v.strip()]

        channels.append(
            {
                "id": str(row["id"]).strip(),
                "enabled": _to_bool(row.get("enabled"), True),
                "publish_to_youtube": _to_bool(row.get("publish_to_youtube"), True),
                "channel_name": str(row.get("channel_name") or row["id"]).strip(),
                "niche": str(row.get("niche") or "").strip(),
                "story_mode": _to_bool(row.get("story_mode"), True),
                "language": str(row.get("language") or "en-US").strip(),
                "voice": str(row.get("narrator_voice") or "en-US-AndrewNeural").strip(),
                "character_voices": char_voices,
                "visual_style": str(row.get("visual_style") or "").strip(),
                "caption_style": {
                    "font_size": int(row.get("caption_font_size") or 64),
                    "text_color": str(row.get("caption_text_color") or "#FFFFFF").strip(),
                    "highlight_color": str(row.get("caption_highlight_color") or "#FFD700").strip(),
                    "stroke_color": str(row.get("caption_stroke_color") or "#000000").strip(),
                },
                "series_config": {
                    "episodes_per_series": int(row.get("max_episodes") or 5),
                    "tone": str(row.get("tone") or "").strip(),
                },
                "publish_schedule": {
                    "timezone": str(row.get("publish_timezone") or "Asia/Kolkata").strip(),
                    "publish_hour": int(row.get("publish_hour") or 18),
                    "publish_minute": int(row.get("publish_minute") or 0),
                    "days_offset": int(row.get("days_offset") or 0),
                },
                "token_file": str(row.get("token_file") or f"tokens/{row['id']}.json").strip(),
                "watermark_text": str(row.get("watermark_text") or f"{str(row['id']).upper()} BRO").strip(),
                "last_generated_at": str(row.get("last_generated_at") or "").strip(),
                "last_uploaded_at": str(row.get("last_uploaded_at") or "").strip(),
            }
        )
    return channels


def append_history_row(result: dict[str, Any], path: Path = EXCEL_PATH) -> None:
    """Append a run log entry to Series_History and update last_generated_at/last_uploaded_at."""
    if not path.exists():
        create_default_excel(path)
    wb = load_workbook(path)
    if "Series_History" not in wb.sheetnames:
        hist = wb.create_sheet("Series_History")
        hist.append(HISTORY_HEADERS)
    else:
        hist = wb["Series_History"]

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    generated_at = result.get("generated_at") or now_str
    uploaded_at = result.get("uploaded_at") or (now_str if result.get("video_id") else "")

    hist.append(
        [
            generated_at,
            uploaded_at,
            result.get("channel_id"),
            result.get("series_title"),
            result.get("part_number"),
            result.get("total_parts"),
            result.get("youtube_title"),
            result.get("video_path"),
            result.get("video_id") or "",
            result.get("publish_at") or "",
            result.get("status", "ok"),
        ]
    )

    # Also update last_generated_at and last_uploaded_at on the Channels sheet
    if "Channels" in wb.sheetnames and result.get("channel_id"):
        ws = wb["Channels"]
        headers = [str(c.value).strip() if c.value else "" for c in ws[1]]
        if "last_generated_at" in headers and "last_uploaded_at" in headers:
            gen_col = headers.index("last_generated_at") + 1
            up_col = headers.index("last_uploaded_at") + 1
            cid = str(result["channel_id"]).strip()
            for r_idx in range(2, ws.max_row + 1):
                if str(ws.cell(r_idx, 1).value or "").strip() == cid:
                    if generated_at:
                        ws.cell(r_idx, gen_col).value = generated_at
                    if uploaded_at:
                        ws.cell(r_idx, up_col).value = uploaded_at
                    break

    wb.save(path)
