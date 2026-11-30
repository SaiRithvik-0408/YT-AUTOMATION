import argparse
import json
import math
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import imageio_ffmpeg
from googleapiclient.errors import HttpError

from src.excel_config import append_history_row, load_channels_from_excel
from src.local_video_builder import build_thumbnail_png, build_watermark_png
from src.tts_captions import get_media_duration
from src.youtube_uploader import (
    ensure_playlist_and_add_video,
    post_first_comment,
    set_video_thumbnail,
    upload_and_schedule,
)


ROOT_DIR = Path(__file__).resolve().parent
SPLIT_QUEUE_PATH = ROOT_DIR / "state" / "split_queue.json"


def _parse_start_datetime(start_str: str, tz_name: str) -> datetime:
    tz = ZoneInfo(tz_name)
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(start_str.strip(), fmt)
            return dt.replace(tzinfo=tz)
        except ValueError:
            continue
    raise ValueError(f"Invalid --start-date '{start_str}'. Use 'YYYY-MM-DD HH:MM' or 'YYYY-MM-DD'.")


def _render_watermarked_long(src_video: Path, wm_path: Path, out_path: Path) -> None:
    """Apply channel watermark to the full main long-form video."""
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run(
        [
            ffmpeg_exe,
            "-y",
            "-i",
            str(src_video),
            "-i",
            str(wm_path),
            "-filter_complex",
            "[0:v][1:v]overlay=W-w-36:36[vout]",
            "-map",
            "[vout]",
            "-map",
            "0:a?",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "21",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(out_path),
        ],
        check=True,
        capture_output=True,
    )


def _render_watermarked_short_part(
    src_video: Path,
    wm_path: Path,
    start_sec: float,
    duration_sec: float,
    out_path: Path,
) -> None:
    """Extract a segment, format as 1080x1920 9:16 Short with blurred backdrop, and add watermark."""
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    filter_complex = (
        "[0:v]split=2[bg][fg];"
        "[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:5[bg_blur];"
        "[fg]scale=1080:-2:force_original_aspect_ratio=decrease[fg_scaled];"
        "[bg_blur][fg_scaled]overlay=(W-w)/2:(H-h)/2[base];"
        "[base][1:v]overlay=(W-w)/2:1760[vout]"
    )
    subprocess.run(
        [
            ffmpeg_exe,
            "-y",
            "-ss",
            f"{start_sec:.2f}",
            "-t",
            f"{duration_sec:.2f}",
            "-i",
            str(src_video),
            "-i",
            str(wm_path),
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            "0:a?",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "21",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(out_path),
        ],
        check=True,
        capture_output=True,
    )


def _save_split_queue(queue_data: dict[str, Any]) -> None:
    SPLIT_QUEUE_PATH.parent.mkdir(parents=True, exist_ok=True)
    SPLIT_QUEUE_PATH.write_text(json.dumps(queue_data, indent=2), encoding="utf-8")


def run_split_job(
    channel_id: str,
    video_path: Path,
    title: str,
    start_date_str: str,
    part_duration: float = 178.0,
    interval_hours: float = 12.0,
    start_part: int = 1,
    skip_long: bool = False,
    dry_run: bool = False,
    max_parts_this_run: int | None = None,
    long_video_id: str | None = None,
    playlist_id: str | None = None,
) -> list[dict[str, Any]]:
    channels = {c["id"]: c for c in load_channels_from_excel()}
    if channel_id not in channels:
        raise SystemExit(f"Channel '{channel_id}' not found in channels.xlsx")
    ch = channels[channel_id]

    src_video = video_path.resolve()
    if not src_video.exists():
        raise FileNotFoundError(f"Source video not found: {src_video}")

    tz_name = ch["publish_schedule"].get("timezone", "Asia/Kolkata")
    start_dt = _parse_start_datetime(start_date_str, tz_name)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    work_dir = ROOT_DIR / "output" / ch["id"] / f"split_{stamp}"
    work_dir.mkdir(parents=True, exist_ok=True)

    wm_text = ch.get("watermark_text") or f"{ch['id'].upper()} BRO"
    wm_path = build_watermark_png(wm_text, work_dir / "watermark.png")
    total_dur = get_media_duration(src_video)
    part_dur = min(180.0, max(15.0, part_duration))
    num_parts = max(1, math.ceil(total_dur / part_dur))
    results: list[dict[str, Any]] = []

    # 1. Upload main full-length video at start_date
    if not skip_long:
        long_out = work_dir / f"{ch['id']}_long.mp4"
        print(f"Rendering watermarked main long video -> {long_out}")
        _render_watermarked_long(src_video, wm_path, long_out)
        long_publish_utc = start_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        long_meta = {
            "youtube_title": f"{title} (Full Video)"[:100],
            "youtube_description": f"{title} - Full Video on {ch['channel_name']}.\n\n#{ch['id']}",
            "tags": [ch["id"], "fullvideo"],
        }
        vid_id = None
        if not dry_run and ch.get("publish_to_youtube", True):
            vid_id, long_publish_utc = upload_and_schedule(ch, long_out, long_meta, publish_at_utc=long_publish_utc)
            long_video_id = vid_id
            thumb_path = build_thumbnail_png(ch, title, f"FULL VIDEO • {ch['channel_name']}", work_dir / "long_thumb.png")
            set_video_thumbnail(ch, vid_id, thumb_path)
            playlist_id = ensure_playlist_and_add_video(ch, f"{title} (Full Series)", vid_id, playlist_id)

        print(f"[LONG OK] Video ID: {vid_id} | publishAt: {long_publish_utc}")
        entry = {
            "channel_id": ch["id"],
            "series_title": title,
            "part_number": 0,
            "total_parts": num_parts,
            "youtube_title": long_meta["youtube_title"],
            "video_path": str(long_out),
            "video_id": vid_id,
            "publish_at": long_publish_utc,
            "status": "scheduled_long" if vid_id else "dry_run_long",
        }
        append_history_row(entry)
        results.append(entry)

    # 2. Split into Shorts parts and schedule every interval_hours
    uploaded_this_run = 0
    next_pending_part = start_part
    for idx in range(max(0, start_part - 1), num_parts):
        if max_parts_this_run is not None and uploaded_this_run >= max_parts_this_run:
            break
        part_num = idx + 1
        start_sec = idx * part_dur
        seg_dur = min(part_dur, total_dur - start_sec)
        if seg_dur < 3.0:
            next_pending_part = num_parts + 1
            break

        part_out = work_dir / f"{ch['id']}_split_part_{part_num}.mp4"
        print(f"Rendering Short Part {part_num}/{num_parts} ({start_sec:.1f}s + {seg_dur:.1f}s) -> {part_out}")
        _render_watermarked_short_part(src_video, wm_path, start_sec, seg_dur, part_out)

        offset_hours = interval_hours * part_num
        part_dt = start_dt + timedelta(hours=offset_hours)
        part_publish_utc = part_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        full_link_note = f"\nWatch Full Video: https://youtu.be/{long_video_id}" if long_video_id else ""
        part_meta = {
            "youtube_title": f"{title} - Part {part_num}/{num_parts} #Shorts"[:100],
            "youtube_description": f"Part {part_num} of {num_parts}: {title}.{full_link_note}\n\n#Shorts #{ch['id']}",
            "tags": [ch["id"], "shorts", f"part{part_num}"],
        }
        vid_id = None
        if not dry_run and ch.get("publish_to_youtube", True):
            try:
                vid_id, part_publish_utc = upload_and_schedule(ch, part_out, part_meta, publish_at_utc=part_publish_utc)
            except HttpError as err:
                err_str = str(err)
                if "uploadLimitExceeded" in err_str or "quotaExceeded" in err_str:
                    print(f"[PAUSED] YouTube daily upload/quota limit reached at Part {part_num}/{num_parts}. Saved resume state.")
                    next_pending_part = part_num
                    break
                raise
            playlist_id = ensure_playlist_and_add_video(ch, f"{title} (Full Series)", vid_id, playlist_id)
            if long_video_id:
                post_first_comment(ch, vid_id, f"Watch the Full Video here: https://youtu.be/{long_video_id}")

        uploaded_this_run += 1
        next_pending_part = part_num + 1
        print(f"[PART {part_num}/{num_parts} OK] Video ID: {vid_id} | publishAt: {part_publish_utc}")
        entry = {
            "channel_id": ch["id"],
            "series_title": title,
            "part_number": part_num,
            "total_parts": num_parts,
            "youtube_title": part_meta["youtube_title"],
            "video_path": str(part_out),
            "video_id": vid_id,
            "publish_at": part_publish_utc,
            "status": "scheduled_part" if vid_id else "dry_run_part",
        }
        append_history_row(entry)
        results.append(entry)

    if not dry_run:
        if next_pending_part <= num_parts:
            _save_split_queue(
                {
                    "active": True,
                    "channel_id": ch["id"],
                    "video_path": str(src_video),
                    "title": title,
                    "start_date": start_date_str,
                    "part_duration": part_dur,
                    "interval_hours": interval_hours,
                    "next_part": next_pending_part,
                    "total_parts": num_parts,
                    "long_video_id": long_video_id,
                    "playlist_id": playlist_id,
                }
            )
        else:
            _save_split_queue({"active": False, "completed_title": title})

    return results


def process_split_queue(max_uploads_per_run: int = 6) -> list[dict[str, Any]]:
    """Auto-resume any pending split_queue.json job during daily pipeline runs."""
    if not SPLIT_QUEUE_PATH.exists():
        return []
    q = json.loads(SPLIT_QUEUE_PATH.read_text(encoding="utf-8"))
    if not q.get("active"):
        return []
    src = Path(q["video_path"])
    if not src.exists():
        print(f"[Split Queue] Source file not on this machine ({src}); skipping auto-resume.")
        return []
    print(f"=== Auto-resuming split queue: {q['title']} from Part {q['next_part']}/{q['total_parts']} ===")
    return run_split_job(
        channel_id=q["channel_id"],
        video_path=src,
        title=q["title"],
        start_date_str=q["start_date"],
        part_duration=float(q.get("part_duration", 178.0)),
        interval_hours=float(q.get("interval_hours", 12.0)),
        start_part=int(q.get("next_part", 1)),
        skip_long=True,
        dry_run=False,
        max_parts_this_run=max_uploads_per_run,
        long_video_id=q.get("long_video_id"),
        playlist_id=q.get("playlist_id"),
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Upload a main long video + split it into watermarked Shorts scheduled 12h apart."
    )
    parser.add_argument("--channel", required=True, help="Channel id from channels.xlsx (e.g. gym, anime).")
    parser.add_argument("--video", required=True, help="Path to source video file (.mp4/.mov/.mkv).")
    parser.add_argument("--title", required=True, help="Base title for the main video and Shorts parts.")
    parser.add_argument(
        "--start-date",
        required=True,
        help="Start publish date/time in channel timezone, e.g. '2026-12-01 09:00'.",
    )
    parser.add_argument("--part-duration", type=float, default=178.0, help="Seconds per Short part (default: 178, max 180).")
    parser.add_argument("--interval-hours", type=float, default=12.0, help="Hours between parts (default: 12).")
    parser.add_argument("--start-part", type=int, default=1, help="Resume from a specific Short part number (default: 1).")
    parser.add_argument("--skip-long", action="store_true", help="Skip uploading the main full-length video.")
    parser.add_argument("--dry-run", action="store_true", help="Render split parts + long video without uploading.")
    args = parser.parse_args()

    run_split_job(
        channel_id=args.channel,
        video_path=Path(args.video),
        title=args.title,
        start_date_str=args.start_date,
        part_duration=args.part_duration,
        interval_hours=args.interval_hours,
        start_part=args.start_part,
        skip_long=args.skip_long,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()
