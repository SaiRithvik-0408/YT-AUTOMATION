import argparse
import json
from pathlib import Path

from src.excel_config import append_history_row, load_channels_from_excel
from src.youtube_uploader import upload_and_schedule


ROOT_DIR = Path(__file__).resolve().parent


def find_latest_output(channel_id: str) -> tuple[Path, dict]:
    ch_dir = ROOT_DIR / "output" / channel_id
    if not ch_dir.exists():
        raise FileNotFoundError(f"No generated videos found for '{channel_id}' in {ch_dir}")
    runs = sorted([p for p in ch_dir.iterdir() if p.is_dir()], reverse=True)
    for run_dir in runs:
        ep_file = run_dir / "episode.json"
        mp4s = list(run_dir.glob(f"{channel_id}_part_*.mp4"))
        if ep_file.exists() and mp4s:
            ep_data = json.loads(ep_file.read_text(encoding="utf-8"))
            return mp4s[0], ep_data
    raise FileNotFoundError(f"No complete video + episode.json found in {ch_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Upload & schedule the latest already-generated video for specific channels."
    )
    parser.add_argument(
        "--channels",
        nargs="+",
        required=True,
        help="Channel IDs to upload (e.g. --channels anime gym)",
    )
    args = parser.parse_args()

    all_channels = {c["id"]: c for c in load_channels_from_excel()}
    for cid in args.channels:
        if cid not in all_channels:
            raise SystemExit(f"Channel '{cid}' not found in channels.xlsx")
        ch = all_channels[cid]
        video_path, episode_data = find_latest_output(cid)
        print(f"Uploading {cid}: {episode_data['youtube_title']} ({video_path})...")
        video_id, publish_at = upload_and_schedule(ch, video_path, episode_data)
        print(f"[OK] {cid} scheduled! Video ID: {video_id}, publishAt: {publish_at}")
        append_history_row(
            {
                "channel_id": cid,
                "series_title": episode_data["series_title"],
                "part_number": episode_data["part_number"],
                "total_parts": episode_data["total_parts"],
                "youtube_title": episode_data["youtube_title"],
                "video_path": str(video_path),
                "video_id": video_id,
                "publish_at": publish_at,
                "status": "scheduled",
            }
        )


if __name__ == "__main__":
    main()
