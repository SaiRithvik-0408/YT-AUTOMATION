import argparse
import json
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from src.excel_config import append_history_row, load_channels_from_excel
from src.notifier import send_daily_summary_email
from src.script_generator import generate_episode_script
from src.series_state import advance_series_state, load_channel_state
from src.tts_captions import generate_voiceover_and_captions
from src.video_generator import render_short_video
from src.youtube_uploader import upload_and_schedule
from split_and_schedule import process_split_queue


ROOT_DIR = Path(__file__).resolve().parent


def run_for_channel(channel_cfg: dict, dry_run: bool, skip_upload: bool) -> dict:
    cid = channel_cfg["id"]
    state = load_channel_state(cid)
    episode_data = generate_episode_script(channel_cfg, state, dry_run=dry_run)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    work_dir = ROOT_DIR / "output" / cid / f"{stamp}_part_{episode_data['part_number']}"
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "episode.json").write_text(
        json.dumps(episode_data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    audio_path, ass_path, duration = generate_voiceover_and_captions(
        episode_data=episode_data,
        narrator_voice=channel_cfg["voice"],
        character_voices=channel_cfg.get("character_voices", []),
        caption_style=channel_cfg["caption_style"],
        work_dir=work_dir,
    )

    video_path = render_short_video(
        channel_cfg=channel_cfg,
        episode_data=episode_data,
        audio_path=audio_path,
        ass_path=ass_path,
        total_duration=duration,
        work_dir=work_dir,
        dry_run=dry_run,
    )

    video_id = None
    publish_at = None
    should_publish = bool(channel_cfg.get("publish_to_youtube", True))
    if not dry_run and not skip_upload and should_publish:
        video_id, publish_at = upload_and_schedule(channel_cfg, video_path, episode_data)

    advance_series_state(
        channel_id=cid,
        state=state,
        episode_data=episode_data,
        video_id=video_id,
        publish_at=publish_at,
    )

    result = {
        "channel_id": cid,
        "series_title": episode_data["series_title"],
        "part_number": episode_data["part_number"],
        "total_parts": episode_data["total_parts"],
        "part": f"{episode_data['part_number']}/{episode_data['total_parts']}",
        "youtube_title": episode_data["youtube_title"],
        "video_path": str(video_path),
        "video_id": video_id,
        "publish_at": publish_at,
        "status": "ok",
    }
    append_history_row(result)
    return result


def main() -> None:
    load_dotenv(ROOT_DIR / ".env")
    parser = argparse.ArgumentParser(
        description="Multi-channel serialized AI YouTube Shorts generator & scheduler (Excel-driven)."
    )
    parser.add_argument("--channel", help="Run only a specific channel id (e.g. gym, anime).")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate a local test video with fallback visuals and skip YouTube upload.",
    )
    parser.add_argument(
        "--skip-upload",
        action="store_true",
        help="Use real AI generation but skip uploading to YouTube.",
    )
    args = parser.parse_args()

    all_channels = load_channels_from_excel()
    channels = [c for c in all_channels if c.get("enabled", True)]
    if args.channel:
        channels = [c for c in channels if c["id"] == args.channel]
        if not channels:
            raise SystemExit(f"Enabled channel '{args.channel}' not found in channels.xlsx")

    results = []
    for ch in channels:
        print(f"=== Running pipeline for channel: {ch['id']} ({ch['channel_name']}) ===")
        try:
            res = run_for_channel(ch, dry_run=args.dry_run, skip_upload=args.skip_upload)
            results.append(res)
            print(f"[OK] {res['channel_id']}: {res['youtube_title']} -> {res['video_path']}")
        except Exception as exc:
            err_res = {
                "status": "error",
                "channel_id": ch["id"],
                "error": str(exc),
            }
            results.append(err_res)
            append_history_row(err_res)
            print(f"[ERROR] {ch['id']}: {exc}")

    split_results = []
    if not args.dry_run and not args.skip_upload and not args.channel:
        split_results = process_split_queue(max_uploads_per_run=6)

    if not args.dry_run:
        send_daily_summary_email(results, split_results)

    print("\nSummary:")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
