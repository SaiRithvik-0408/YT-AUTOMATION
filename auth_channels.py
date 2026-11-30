import argparse

from src.excel_config import load_channels_from_excel
from src.youtube_uploader import authenticate_channel


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Authenticate one or all YouTube channels from channels.xlsx."
    )
    parser.add_argument(
        "--channel",
        help="Optional channel id from channels.xlsx (e.g. gym, anime, spiritual, news).",
    )
    args = parser.parse_args()

    channels = [c for c in load_channels_from_excel() if c.get("enabled", True)]
    if args.channel:
        channels = [c for c in channels if c["id"] == args.channel]
        if not channels:
            raise SystemExit(f"Channel '{args.channel}' not found in channels.xlsx")

    for ch in channels:
        print(f"\nAuthenticating channel '{ch['id']}' ({ch['channel_name']})...")
        print("Select the Google/YouTube account for this channel in the browser window.")
        authenticate_channel(ch, interactive=True)
        print(f"Saved OAuth token to {ch['token_file']}")


if __name__ == "__main__":
    main()
