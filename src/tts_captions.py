import asyncio
import subprocess
from pathlib import Path
from typing import Any

import edge_tts
import imageio_ffmpeg


def _format_ass_time(seconds: float) -> str:
    """Format seconds into ASS timestamp H:MM:SS.CC."""
    cs_total = max(0, int(round(seconds * 100)))
    cs = cs_total % 100
    s_total = cs_total // 100
    s = s_total % 60
    m_total = s_total // 60
    m = m_total % 60
    h = m_total // 60
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _hex_to_ass_bgr(hex_color: str) -> str:
    """Convert #RRGGBB to ASS &H00BBGGRR format."""
    c = hex_color.lstrip("#")
    if len(c) != 6:
        return "&H00FFFFFF"
    r, g, b = c[0:2], c[2:4], c[4:6]
    return f"&H00{b}{g}{r}".upper()


async def _synthesize_edge_tts(
    text: str,
    voice: str,
    audio_path: Path,
) -> list[dict[str, Any]]:
    """Generate MP3 voiceover and capture word-level timestamps from edge-tts."""
    communicate = edge_tts.Communicate(text, voice)
    word_timings: list[dict[str, Any]] = []

    with audio_path.open("wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start_sec = chunk["offset"] / 10_000_000.0
                dur_sec = chunk["duration"] / 10_000_000.0
                word_timings.append(
                    {
                        "text": chunk["text"],
                        "start": start_sec,
                        "end": start_sec + dur_sec,
                    }
                )

    return word_timings


def _build_ass_subtitles(
    word_timings: list[dict[str, Any]],
    fallback_text: str,
    duration_sec: float,
    caption_style: dict[str, Any],
    ass_path: Path,
) -> None:
    """Write a stylized 9:16 ASS subtitle file with 3-word punchy Shorts captions."""
    font_size = int(caption_style.get("font_size", 64))
    primary_bgr = _hex_to_ass_bgr(caption_style.get("text_color", "#FFFFFF"))
    highlight_bgr = _hex_to_ass_bgr(caption_style.get("highlight_color", "#FFD700"))
    outline_bgr = _hex_to_ass_bgr(caption_style.get("stroke_color", "#000000"))

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Shorts,Arial,{font_size},{primary_bgr},{highlight_bgr},{outline_bgr},&H80000000,-1,0,0,0,100,100,0,0,1,5,2,2,60,60,420,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines: list[str] = [header]

    if not word_timings:
        # Fallback: split text evenly across duration
        words = fallback_text.split()
        chunk_size = 3
        chunks = [" ".join(words[i : i + chunk_size]) for i in range(0, len(words), chunk_size)]
        per_chunk = duration_sec / max(1, len(chunks))
        for idx, chunk in enumerate(chunks):
            s = _format_ass_time(idx * per_chunk)
            e = _format_ass_time((idx + 1) * per_chunk)
            lines.append(f"Dialogue: 0,{s},{e},Shorts,,0,0,0,,{chunk.upper()}")
    else:
        chunk_size = 3
        for i in range(0, len(word_timings), chunk_size):
            group = word_timings[i : i + chunk_size]
            start = group[0]["start"]
            end = group[-1]["end"] + 0.08
            text = " ".join(w["text"] for w in group).upper()
            lines.append(
                f"Dialogue: 0,{_format_ass_time(start)},{_format_ass_time(end)},Shorts,,0,0,0,,{text}"
            )

    ass_path.write_text("\n".join(lines), encoding="utf-8")


def get_media_duration(media_path: Path) -> float:
    """Probe media duration in seconds using bundled FFmpeg."""
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    proc = subprocess.run(
        [ffmpeg_exe, "-i", str(media_path)],
        capture_output=True,
        text=True,
    )
    for line in proc.stderr.splitlines():
        if "Duration:" in line:
            part = line.split("Duration:")[1].split(",")[0].strip()
            h, m, s = part.split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    return 15.0


def generate_voiceover_and_captions(
    narration_script: str,
    voice: str,
    caption_style: dict[str, Any],
    work_dir: Path,
) -> tuple[Path, Path, float]:
    """Synthesize voiceover MP3 and ASS captions; return (audio_path, ass_path, duration)."""
    work_dir.mkdir(parents=True, exist_ok=True)
    audio_path = work_dir / "voiceover.mp3"
    ass_path = work_dir / "captions.ass"

    word_timings = asyncio.run(_synthesize_edge_tts(narration_script, voice, audio_path))
    duration = get_media_duration(audio_path)
    _build_ass_subtitles(word_timings, narration_script, duration, caption_style, ass_path)
    return audio_path, ass_path, duration
