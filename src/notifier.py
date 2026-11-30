import json
import os
import smtplib
from datetime import datetime
from email.message import EmailMessage
from typing import Any


def _get_mailer_config() -> tuple[str, str, str]:
    raw_json = os.getenv("MAILER_CONFIG_JSON", "").strip()
    if raw_json:
        try:
            d = json.loads(raw_json)
            return (
                str(d.get("otp_email") or "karnatisairithvik@gmail.com").strip(),
                str(d.get("smtp_user") or "").strip(),
                str(d.get("smtp_app_password") or "").strip(),
            )
        except Exception:
            pass
    return (
        os.getenv("OTP_EMAIL", "karnatisairithvik@gmail.com").strip(),
        os.getenv("SMTP_USER", "").strip(),
        os.getenv("SMTP_APP_PASSWORD", "").strip(),
    )


def send_daily_summary_email(results: list[dict[str, Any]], split_results: list[dict[str, Any]] | None = None) -> bool:
    """Send a daily summary digest to OTP_EMAIL after pipeline runs."""
    to_email, smtp_user, smtp_pass = _get_mailer_config()
    if not to_email or not smtp_user or not smtp_pass:
        return False

    lines = [
        f"YT-AUTOMATION Daily Run Summary ({datetime.now().strftime('%Y-%m-%d %H:%M')})",
        "=" * 56,
        "",
    ]
    for r in results:
        if r.get("status") == "ok":
            lines.append(
                f"[OK] {r.get('channel_id')}: {r.get('youtube_title')} | "
                f"Part {r.get('part')} | Video ID: {r.get('video_id') or 'local'} | "
                f"Scheduled: {r.get('publish_at') or 'N/A'}"
            )
        else:
            lines.append(f"[ERROR] {r.get('channel_id')}: {r.get('error')}")

    if split_results:
        lines.extend(["", "Auto-Resumed Split Queue:", "-" * 30])
        for sr in split_results:
            lines.append(
                f"[{sr.get('status')}] {sr.get('channel_id')} Part {sr.get('part_number')}: "
                f"Video ID={sr.get('video_id')} | publishAt={sr.get('publish_at')}"
            )

    msg = EmailMessage()
    msg["Subject"] = f"YT-AUTOMATION Daily Digest ({datetime.now().strftime('%Y-%m-%d')})"
    msg["From"] = smtp_user
    msg["To"] = to_email
    msg.set_content("\n".join(lines))

    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        print(f"[Email Digest] Sent summary to {to_email}.")
        return True
    except Exception as exc:
        print(f"[Email Digest] Failed to send ({exc}).")
        return False
