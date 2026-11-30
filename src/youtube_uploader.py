from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload


SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
ROOT_DIR = Path(__file__).resolve().parent.parent
CLIENT_SECRETS_FILE = ROOT_DIR / "client_secrets.json"


def _resolve_token_path(channel_cfg: dict[str, Any]) -> Path:
    token_path = ROOT_DIR / channel_cfg["token_file"]
    token_path.parent.mkdir(parents=True, exist_ok=True)
    return token_path


def authenticate_channel(channel_cfg: dict[str, Any], interactive: bool = True) -> Credentials:
    """Load or refresh OAuth2 credentials for a specific YouTube channel."""
    token_path = _resolve_token_path(channel_cfg)
    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        token_path.write_text(creds.to_json(), encoding="utf-8")
        return creds

    if not interactive:
        raise RuntimeError(
            f"Channel '{channel_cfg['id']}' is not authenticated. "
            f"Run: python auth_channels.py --channel {channel_cfg['id']}"
        )

    if not CLIENT_SECRETS_FILE.exists():
        raise FileNotFoundError(
            f"Missing {CLIENT_SECRETS_FILE}. Download OAuth 2.0 Desktop credentials from Google Cloud Console."
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRETS_FILE), SCOPES)
    creds = flow.run_local_server(port=8080)
    token_path.write_text(creds.to_json(), encoding="utf-8")
    return creds


def compute_publish_at_utc(publish_schedule: dict[str, Any]) -> str:
    """Compute the scheduled YouTube publishAt timestamp in UTC ISO-8601 format."""
    tz = ZoneInfo(publish_schedule.get("timezone", "Asia/Kolkata"))
    now_local = datetime.now(tz)
    target_date = now_local.date() + timedelta(days=int(publish_schedule.get("days_offset", 0)))
    target_local = datetime(
        target_date.year,
        target_date.month,
        target_date.day,
        int(publish_schedule.get("publish_hour", 18)),
        int(publish_schedule.get("publish_minute", 0)),
        0,
        tzinfo=tz,
    )
    # If the target time today has already passed, push to tomorrow
    if target_local <= now_local + timedelta(minutes=15):
        target_local += timedelta(days=1)

    return target_local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def upload_and_schedule(
    channel_cfg: dict[str, Any],
    video_path: Path,
    episode_data: dict[str, Any],
    publish_at_utc: str | None = None,
) -> tuple[str, str]:
    """Upload a video to the channel's YouTube account and schedule it via publishAt."""
    creds = authenticate_channel(channel_cfg, interactive=False)
    youtube = build("youtube", "v3", credentials=creds)

    publish_at = publish_at_utc or compute_publish_at_utc(channel_cfg["publish_schedule"])
    body = {
        "snippet": {
            "title": episode_data["youtube_title"][:100],
            "description": episode_data["youtube_description"],
            "tags": episode_data.get("tags", []),
            "categoryId": "22",
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": publish_at,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        _, response = request.next_chunk()

    return response["id"], publish_at
