from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload


SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]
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
        # Load with the token's own saved scopes so older tokens refresh without invalid_scope
        creds = Credentials.from_authorized_user_file(str(token_path))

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


def set_video_thumbnail(channel_cfg: dict[str, Any], video_id: str, thumb_path: Path) -> bool:
    """Upload a custom 1280x720 thumbnail to an uploaded video (best-effort)."""
    try:
        creds = authenticate_channel(channel_cfg, interactive=False)
        youtube = build("youtube", "v3", credentials=creds)
        youtube.thumbnails().set(
            videoId=video_id,
            media_body=MediaFileUpload(str(thumb_path), mimetype="image/png"),
        ).execute()
        return True
    except Exception as exc:
        print(f"[Thumbnail note] Could not set thumbnail for {video_id}: {exc}")
        return False


def ensure_playlist_and_add_video(
    channel_cfg: dict[str, Any],
    playlist_title: str,
    video_id: str,
    existing_playlist_id: str | None = None,
) -> str | None:
    """Create a YouTube playlist (if needed) and add video_id to it (best-effort)."""
    try:
        creds = authenticate_channel(channel_cfg, interactive=False)
        youtube = build("youtube", "v3", credentials=creds)
        pid = existing_playlist_id
        if not pid:
            pl = youtube.playlists().insert(
                part="snippet,status",
                body={
                    "snippet": {
                        "title": playlist_title[:150],
                        "description": f"Full series on {channel_cfg['channel_name']}",
                    },
                    "status": {"privacyStatus": "public"},
                },
            ).execute()
            pid = pl["id"]

        youtube.playlistItems().insert(
            part="snippet",
            body={
                "snippet": {
                    "playlistId": pid,
                    "resourceId": {"kind": "youtube#video", "videoId": video_id},
                }
            },
        ).execute()
        return pid
    except Exception as exc:
        print(f"[Playlist note] Could not add {video_id} to playlist '{playlist_title}': {exc}")
        return existing_playlist_id


def post_first_comment(channel_cfg: dict[str, Any], video_id: str, comment_text: str) -> bool:
    """Post a top-level comment on a video linking to the full video/playlist (best-effort)."""
    try:
        creds = authenticate_channel(channel_cfg, interactive=False)
        youtube = build("youtube", "v3", credentials=creds)
        youtube.commentThreads().insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": video_id,
                    "topLevelComment": {"snippet": {"textOriginal": comment_text}},
                }
            },
        ).execute()
        return True
    except Exception as exc:
        print(f"[Comment note] Could not post comment on {video_id}: {exc}")
        return False
