import math
import random
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont


WIDTH = 1080
HEIGHT = 1920

THEMES = {
    "gym": {
        "bg_top": (12, 12, 18),
        "bg_bot": (48, 12, 12),
        "accent": (255, 78, 28),
        "accent2": (255, 165, 50),
        "wave_hex": "0xFF4E1C",
        "pattern": "embers",
    },
    "anime": {
        "bg_top": (10, 14, 36),
        "bg_bot": (32, 12, 68),
        "accent": (0, 229, 255),
        "accent2": (180, 90, 255),
        "wave_hex": "0x00E5FF",
        "pattern": "speedlines",
    },
    "spiritual": {
        "bg_top": (22, 18, 30),
        "bg_bot": (62, 42, 22),
        "accent": (255, 215, 0),
        "accent2": (255, 180, 100),
        "wave_hex": "0xFFD700",
        "pattern": "mandala",
    },
    "news": {
        "bg_top": (10, 20, 38),
        "bg_bot": (15, 45, 75),
        "accent": (56, 189, 248),
        "accent2": (99, 102, 241),
        "wave_hex": "0x38BDF8",
        "pattern": "grid",
    },
    "cooking": {
        "bg_top": (28, 16, 10),
        "bg_bot": (74, 34, 12),
        "accent": (255, 165, 0),
        "accent2": (255, 99, 71),
        "wave_hex": "0xFFA500",
        "pattern": "embers",
    },
}


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def build_watermark_png(text: str, out_path: Path) -> Path:
    """Create a sleek semi-transparent watermark badge PNG for FFmpeg overlay."""
    font = _load_font(32, bold=True)
    dummy = Image.new("RGBA", (10, 10))
    d = ImageDraw.Draw(dummy)
    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 26, 14
    w, h = tw + pad_x * 2, th + pad_y * 2
    badge = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(badge)
    bdraw.rounded_rectangle([0, 0, w - 1, h - 1], radius=16, fill=(0, 0, 0, 130), outline=(255, 255, 255, 110), width=2)
    bdraw.text((pad_x, pad_y - 2), text, fill=(255, 255, 255, 215), font=font)
    badge.save(out_path)
    return out_path


def _wrap_text(text: str, font: ImageFont.ImageFont, max_width: int, draw: ImageDraw.ImageDraw) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        test = f"{cur} {w}".strip()
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_width:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines[:4]


def build_local_scene_image(
    channel_cfg: dict[str, Any],
    episode_data: dict[str, Any],
    scene: dict[str, Any],
    scene_idx: int,
    out_path: Path,
) -> str:
    """Render a rich 9:16 channel-themed scene card with procedural art; return wave color."""
    cid = channel_cfg.get("id", "gym")
    theme = THEMES.get(cid, THEMES["gym"])
    rng = random.Random(f"{cid}-{episode_data.get('series_title')}-{scene_idx}")

    # 1. Vertical gradient background
    img = Image.new("RGB", (WIDTH, HEIGHT), theme["bg_top"])
    draw = ImageDraw.Draw(img)
    c1, c2 = theme["bg_top"], theme["bg_bot"]
    for y in range(HEIGHT):
        t = y / HEIGHT
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (WIDTH, y)], fill=(r, g, b))

    # 2. Glowing radial center aura
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    cx = WIDTH // 2 + rng.randint(-120, 120)
    cy = int(HEIGHT * 0.42) + rng.randint(-80, 80)
    acc = theme["accent"]
    acc2 = theme["accent2"]
    for radius, alpha in [(460, 28), (320, 45), (180, 70)]:
        gdraw.ellipse(
            [cx - radius, cy - radius, cx + radius, cy + radius],
            fill=(acc[0], acc[1], acc[2], alpha),
        )
    glow = glow.filter(ImageFilter.GaussianBlur(40))
    img = Image.alpha_composite(img.convert("RGBA"), glow)
    draw = ImageDraw.Draw(img)

    # 3. Channel-specific procedural pattern
    pattern = theme["pattern"]
    if pattern == "embers":
        for _ in range(90):
            px = rng.randint(40, WIDTH - 40)
            py = rng.randint(150, HEIGHT - 200)
            rad = rng.randint(2, 9)
            col = acc if rng.random() > 0.4 else acc2
            draw.ellipse([px - rad, py - rad, px + rad, py + rad], fill=(*col, rng.randint(90, 220)))
    elif pattern == "speedlines":
        for _ in range(45):
            angle = rng.uniform(0, 2 * math.pi)
            r1 = rng.randint(220, 380)
            r2 = rng.randint(600, 1100)
            x1, y1 = cx + int(math.cos(angle) * r1), cy + int(math.sin(angle) * r1)
            x2, y2 = cx + int(math.cos(angle) * r2), cy + int(math.sin(angle) * r2)
            draw.line([(x1, y1), (x2, y2)], fill=(*acc, rng.randint(60, 160)), width=rng.randint(2, 5))
    elif pattern == "mandala":
        for r in range(120, 520, 70):
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(*acc, 95), width=3)
        for k in range(12):
            ang = k * (math.pi / 6)
            x2, y2 = cx + int(math.cos(ang) * 480), cy + int(math.sin(ang) * 480)
            draw.line([(cx, cy), (x2, y2)], fill=(*acc2, 65), width=2)
    elif pattern == "grid":
        for gx in range(0, WIDTH, 90):
            draw.line([(gx, 0), (gx, HEIGHT)], fill=(*acc, 28), width=2)
        for gy in range(0, HEIGHT, 90):
            draw.line([(0, gy), (WIDTH, gy)], fill=(*acc, 28), width=2)

    # 4. Top series & episode badge
    badge_font = _load_font(34, bold=True)
    title_font = _load_font(56, bold=True)
    focus_font = _load_font(44, bold=True)

    series_title = str(episode_data.get("series_title", channel_cfg["channel_name"])).upper()
    part_num = episode_data.get("part_number", 1)
    total_parts = episode_data.get("total_parts", 1)
    badge_text = f"{channel_cfg['channel_name'].upper()}  •  PART {part_num}/{total_parts}"

    # Rounded pill at top
    draw.rounded_rectangle([80, 110, WIDTH - 80, 195], radius=28, fill=(0, 0, 0, 150), outline=(*acc, 220), width=3)
    b_box = draw.textbbox((0, 0), badge_text, font=badge_font)
    draw.text(((WIDTH - (b_box[2] - b_box[0])) // 2, 134), badge_text, fill=(*acc, 255), font=badge_font)

    # Series title centered in upper-middle card
    t_lines = _wrap_text(series_title, title_font, WIDTH - 180, draw)
    ty = 260
    for line in t_lines:
        lb = draw.textbbox((0, 0), line, font=title_font)
        draw.text(((WIDTH - (lb[2] - lb[0])) // 2, ty), line, fill=(255, 255, 255, 245), font=title_font)
        ty += 70

    # Scene focus quote in center card
    focus = str(scene.get("caption_focus", "")).strip()
    if focus:
        f_lines = _wrap_text(f'"{focus}"', focus_font, WIDTH - 200, draw)
        card_h = max(180, len(f_lines) * 62 + 70)
        card_top = cy - card_h // 2 + 80
        draw.rounded_rectangle(
            [90, card_top, WIDTH - 90, card_top + card_h],
            radius=32,
            fill=(10, 12, 20, 175),
            outline=(*acc2, 180),
            width=2,
        )
        fy = card_top + 38
        for line in f_lines:
            fb = draw.textbbox((0, 0), line, font=focus_font)
            draw.text(((WIDTH - (fb[2] - fb[0])) // 2, fy), line, fill=(240, 244, 255, 240), font=focus_font)
            fy += 60

    img.convert("RGB").save(out_path, quality=95)
    return theme["wave_hex"]


def composite_overlay_on_photo(
    photo: Image.Image,
    channel_cfg: dict[str, Any],
    episode_data: dict[str, Any],
    scene: dict[str, Any],
    out_path: Path,
) -> str:
    """Crop a real photo to 9:16, darken slightly for readability, and add series badge."""
    cid = channel_cfg.get("id", "gym")
    theme = THEMES.get(cid, THEMES["gym"])
    acc = theme["accent"]

    # Center-crop to 9:16 (1080x1920)
    src_w, src_h = photo.size
    target_ratio = WIDTH / HEIGHT
    src_ratio = src_w / max(1, src_h)
    if src_ratio > target_ratio:
        new_w = int(src_h * target_ratio)
        left = (src_w - new_w) // 2
        photo = photo.crop((left, 0, left + new_w, src_h))
    else:
        new_h = int(src_w / target_ratio)
        top = (src_h - new_h) // 2
        photo = photo.crop((0, top, src_w, top + new_h))

    bg = photo.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS).convert("RGBA")

    # Subtle dark vignette so white captions & title pop clearly
    shade = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 95))
    bg = Image.alpha_composite(bg, shade)
    draw = ImageDraw.Draw(bg)

    badge_font = _load_font(34, bold=True)
    title_font = _load_font(52, bold=True)

    series_title = str(episode_data.get("series_title", channel_cfg["channel_name"])).upper()
    part_num = episode_data.get("part_number", 1)
    total_parts = episode_data.get("total_parts", 1)
    badge_text = f"{channel_cfg['channel_name'].upper()}  •  PART {part_num}/{total_parts}"

    draw.rounded_rectangle([80, 110, WIDTH - 80, 195], radius=28, fill=(0, 0, 0, 175), outline=(*acc, 230), width=3)
    b_box = draw.textbbox((0, 0), badge_text, font=badge_font)
    draw.text(((WIDTH - (b_box[2] - b_box[0])) // 2, 134), badge_text, fill=(*acc, 255), font=badge_font)

    t_lines = _wrap_text(series_title, title_font, WIDTH - 180, draw)
    ty = 235
    for line in t_lines[:2]:
        lb = draw.textbbox((0, 0), line, font=title_font)
        draw.text(((WIDTH - (lb[2] - lb[0])) // 2, ty), line, fill=(255, 255, 255, 250), font=title_font)
        ty += 64

    bg.convert("RGB").save(out_path, quality=95)
    return theme["wave_hex"]


def build_thumbnail_png(
    channel_cfg: dict[str, Any],
    title: str,
    subtitle: str,
    out_path: Path,
) -> Path:
    """Generate a bold 1280x720 YouTube thumbnail for long-form videos."""
    cid = channel_cfg.get("id", "gym")
    theme = THEMES.get(cid, THEMES["gym"])
    w, h = 1280, 720
    img = Image.new("RGB", (w, h), theme["bg_top"])
    draw = ImageDraw.Draw(img)
    c1, c2 = theme["bg_top"], theme["bg_bot"]
    for y in range(h):
        t = y / h
        draw.line(
            [(0, y), (w, y)],
            fill=(
                int(c1[0] * (1 - t) + c2[0] * t),
                int(c1[1] * (1 - t) + c2[1] * t),
                int(c1[2] * (1 - t) + c2[2] * t),
            ),
        )

    acc = theme["accent"]
    draw.rectangle([48, 48, w - 48, h - 48], outline=acc, width=6)

    tag_font = _load_font(34, bold=True)
    title_font = _load_font(74, bold=True)
    sub_font = _load_font(38, bold=True)

    wm = (channel_cfg.get("watermark_text") or f"{cid.upper()} BRO").upper()
    draw.rounded_rectangle([84, 84, 380, 148], radius=18, fill=acc)
    draw.text((108, 98), wm, fill=(10, 10, 15), font=tag_font)

    t_lines = _wrap_text(title.upper(), title_font, w - 180, draw)
    ty = 200
    for line in t_lines[:3]:
        draw.text((88, ty), line, fill=(255, 255, 255), font=title_font)
        ty += 92

    if subtitle:
        draw.text((88, h - 130), subtitle[:55], fill=acc, font=sub_font)

    img.save(out_path, quality=95)
    return out_path
