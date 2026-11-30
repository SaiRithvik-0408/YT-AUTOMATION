import argparse
import json
from pathlib import Path

from src.youtube_uploader import authenticate_channel


ROOT_DIR = Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Authenticate one or all YouTube channels for scheduled uploads."
    )
    parser.add_argument(
        "--channel",
        help="Optional channel id from channels.json (e.g. gym, anime, spiritual, news).",
    )
    args = parser.parse_args()

    cfg = json.loads((ROOT_DIR / "channels.json").read_text(encoding="utf-8"))
    channels = cfg["channels"]
    if args.channel:
        channels = [c for c in channels if c["id"] == args.channel]
        if not channels:
            raise SystemExit(f"Channel '{args.channel}' not found in channels.json")

    for ch in channels:
        print(f"\nAuthenticating channel '{ch['id']}' ({ch['channel_name']})...")
        print("Select the Google/YouTube account for this channel in the browser window.")
        authenticate_channel(ch, interactive=True)
        print(f"Saved OAuth token to {ch['token_file']}")


if __name__ == "__main__":
    main()
