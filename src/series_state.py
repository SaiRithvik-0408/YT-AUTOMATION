import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


STATE_DIR = Path(__file__).resolve().parent.parent / "state"


def _state_path(channel_id: str) -> Path:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    return STATE_DIR / f"{channel_id}.json"


def load_channel_state(channel_id: str) -> dict[str, Any]:
    """Load persistent series and upload state for a channel."""
    path = _state_path(channel_id)
    if not path.exists():
        return {
            "channel_id": channel_id,
            "active_series": None,
            "completed_series": [],
            "recent_uploads": [],
        }
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_channel_state(channel_id: str, state: dict[str, Any]) -> None:
    """Persist channel series state to disk."""
    path = _state_path(channel_id)
    with path.open("w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


def advance_series_state(
    channel_id: str,
    state: dict[str, Any],
    episode_data: dict[str, Any],
    video_id: str | None = None,
    publish_at: str | None = None,
) -> dict[str, Any]:
    """Update the channel's active series after generating/uploading an episode."""
    part = int(episode_data["part_number"])
    total_parts = int(episode_data["total_parts"])
    series_title = episode_data["series_title"]

    active = state.get("active_series") or {}
    summaries = list(active.get("episodes_summary", []))
    summaries.append(f"Part {part}: {episode_data['episode_summary']}")

    state["recent_uploads"].append(
        {
            "series_title": series_title,
            "part_number": part,
            "total_parts": total_parts,
            "youtube_title": episode_data["youtube_title"],
            "video_id": video_id,
            "publish_at": publish_at,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    # Keep last 50 upload records
    state["recent_uploads"] = state["recent_uploads"][-50:]

    if part >= total_parts:
        # Series finale reached; archive it so the next run starts a fresh series
        completed = list(state.get("completed_series", []))
        if series_title not in completed:
            completed.append(series_title)
        state["completed_series"] = completed[-30:]
        state["active_series"] = None
    else:
        state["active_series"] = {
            "series_title": series_title,
            "series_premise": episode_data["series_premise"],
            "total_parts": total_parts,
            "current_part": part + 1,
            "episodes_summary": summaries,
            "last_cliffhanger": episode_data.get("next_hook", ""),
        }

    save_channel_state(channel_id, state)
    return state
