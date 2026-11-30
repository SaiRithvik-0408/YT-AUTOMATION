import argparse
import json
import os
import secrets
import smtplib
import subprocess
import sys
import threading
import uuid
import webbrowser
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, render_template_string, request, session, url_for
from openpyxl import load_workbook
from werkzeug.utils import secure_filename

from src.excel_config import EXCEL_PATH, load_channels_from_excel


ROOT_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR / ".env")
UPLOAD_DIR = ROOT_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)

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


OTP_EMAIL, _, _ = _get_mailer_config()
CURRENT_OTP = f"{100000 + secrets.randbelow(900000)}"
JOBS: dict[str, dict] = {}


def send_otp_email(to_email: str, otp_code: str) -> tuple[bool, str]:
    """Send the 6-digit OTP via Gmail SMTP if SMTP_USER and SMTP_APP_PASSWORD (or MAILER_CONFIG_JSON) are set."""
    _, smtp_user, smtp_pass = _get_mailer_config()
    if not smtp_user or not smtp_pass:
        return False, "Set SMTP_USER and SMTP_APP_PASSWORD in .env to enable email delivery (OTP printed in terminal)."

    msg = EmailMessage()
    msg["Subject"] = f"YT-AUTOMATION Login OTP: {otp_code}"
    msg["From"] = smtp_user
    msg["To"] = to_email
    msg.set_content(f"Your one-time passcode for YT-AUTOMATION Control Panel is: {otp_code}")

    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        return True, f"OTP sent to {to_email}."
    except Exception as exc:
        return False, f"Failed to send email ({exc})."

LOGIN_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>YT-AUTOMATION • OTP Login</title>
  <style>
    body { margin:0; font-family: system-ui, sans-serif; background:#0b0f19; color:#f1f5f9; display:flex; align-items:center; justify-content:center; min-height:100vh; }
    .box { background:#131a2a; border:1px solid #24304a; border-radius:16px; padding:30px; width:100%; max-width:380px; box-shadow:0 12px 32px rgba(0,0,0,0.4); }
    h1 { margin:0 0 8px; font-size:1.35rem; }
    p { margin:0 0 18px; color:#94a3b8; font-size:0.9rem; }
    input { width:100%; box-sizing:border-box; padding:12px; border-radius:10px; border:1px solid #24304a; background:#0d1322; color:#fff; font-size:1.25rem; letter-spacing:0.35em; text-align:center; }
    button { width:100%; margin-top:14px; padding:12px; border:none; border-radius:10px; background:#38bdf8; color:#0b0f19; font-weight:700; font-size:0.98rem; cursor:pointer; }
    .err { color:#f87171; font-size:0.86rem; margin-top:10px; text-align:center; }
  </style>
</head>
<body>
  <div class="box">
    <form method="POST" action="/login">
      <h1>🔐 Enter 6-Digit OTP</h1>
      <p>Target email: <strong>{{ otp_email }}</strong></p>
      <input name="otp" type="text" maxlength="6" pattern="[0-9]{6}" placeholder="••••••" autofocus required />
      <button type="submit">Unlock Control Panel</button>
    </form>
    <form method="POST" action="/send-otp" style="margin-top:10px;">
      <button type="submit" style="background:#1e293b;color:#f1f5f9;border:1px solid #334155;">📧 Email OTP to {{ otp_email }}</button>
    </form>
    {% if info %}<div style="color:#38bdf8;font-size:0.84rem;margin-top:10px;text-align:center;">{{ info }}</div>{% endif %}
    {% if error %}<div class="err">{{ error }}</div>{% endif %}
  </div>
</body>
</html>"""

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>YT-AUTOMATION • Local OTP Control Panel</title>
  <style>
    :root { --bg:#0b0f19; --card:#131a2a; --border:#24304a; --text:#f1f5f9; --muted:#94a3b8; --accent:#38bdf8; --red:#ef4444; --ok:#22c55e; }
    * { box-sizing:border-box; }
    body { margin:0; font-family: system-ui, sans-serif; background: radial-gradient(circle at top, #172036 0%, var(--bg) 60%); color:var(--text); padding:24px 16px 60px; }
    .container { max-width:980px; margin:0 auto; }
    header { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; margin-bottom:20px; }
    h1 { margin:0; font-size:1.55rem; }
    .sub { color:var(--muted); font-size:0.9rem; margin-top:4px; }
    .btn-out { color:var(--text); text-decoration:none; border:1px solid var(--border); padding:8px 14px; border-radius:999px; font-size:0.85rem; }
    .card { background:var(--card); border:1px solid var(--border); border-radius:16px; padding:20px; margin-bottom:18px; }
    .card h2 { margin:0 0 6px; font-size:1.12rem; }
    .desc { margin:0 0 14px; color:var(--muted); font-size:0.88rem; }
    .grid { display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:12px; }
    label { display:block; font-size:0.8rem; color:var(--muted); margin-bottom:5px; font-weight:600; }
    input, select { width:100%; padding:10px 12px; border-radius:10px; border:1px solid var(--border); background:#0d1322; color:var(--text); font-size:0.92rem; }
    .btn { margin-top:14px; padding:11px 18px; border:none; border-radius:10px; font-weight:700; cursor:pointer; background:var(--accent); color:#0b0f19; }
    .btn-red { background:var(--red); color:#fff; }
    pre { background:#090d16; border:1px solid var(--border); border-radius:10px; padding:12px; max-height:220px; overflow:auto; font-size:0.82rem; color:#cbd5e1; white-space:pre-wrap; }
    table { width:100%; border-collapse:collapse; font-size:0.82rem; }
    th, td { text-align:left; padding:8px 10px; border-bottom:1px solid var(--border); }
    th { color:var(--muted); }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>🎬 YT-AUTOMATION Control Panel</h1>
        <div class="sub">OTP-Secured Local Studio • Direct File Upload, Split &amp; Daily AI Shorts</div>
      </div>
      <a class="btn-out" href="/logout">Lock / Logout</a>
    </header>

    <div class="card">
      <h2>✂️ Upload Video → Split &amp; Schedule (Long + 12h Parted Shorts)</h2>
      <p class="desc">Uploads the watermarked full video at Start Date, then splits into 58s watermarked Shorts every N hours.</p>
      <form id="splitForm">
        <div class="grid">
          <div>
            <label>Channel</label>
            <select name="channel" required>
              {% for ch in channels %}
                <option value="{{ ch.id }}">{{ ch.id }} ({{ ch.channel_name }} • {{ ch.watermark_text }})</option>
              {% endfor %}
            </select>
          </div>
          <div>
            <label>Select Video File (.mp4 / .mov / .mkv)</label>
            <input name="video" type="file" accept="video/*" required />
          </div>
          <div>
            <label>Base Title</label>
            <input name="title" type="text" placeholder="Full Chest Workout Guide" required />
          </div>
          <div>
            <label>Start Publish Date &amp; Time (IST)</label>
            <input name="start_date" type="datetime-local" value="{{ default_start }}" required />
          </div>
          <div>
            <label>Hours Between Short Parts</label>
            <input name="interval_hours" type="number" value="12" min="1" max="168" />
          </div>
        </div>
        <button class="btn btn-red" type="submit">🚀 Upload, Split &amp; Schedule</button>
      </form>
      <pre id="splitLog" style="display:none; margin-top:12px;"></pre>
    </div>

    <div class="card">
      <h2>⚡ Run Daily AI Shorts Pipeline Now</h2>
      <p class="desc">Generates AI Shorts with multi-voice narration, captions, and channel watermarks.</p>
      <div class="grid">
        <div>
          <label>Channel Scope</label>
          <select id="dailyChannel">
            <option value="">All Enabled Channels</option>
            {% for ch in channels %}
              {% if ch.enabled %}
                <option value="{{ ch.id }}">{{ ch.id }} ({{ ch.channel_name }})</option>
              {% endif %}
            {% endfor %}
          </select>
        </div>
      </div>
      <button class="btn" onclick="runDaily()">▶ Run Daily Pipeline</button>
      <pre id="dailyLog" style="display:none; margin-top:12px;"></pre>
    </div>

    <div class="card">
      <h2>📊 Recent Generation &amp; Upload History (from channels.xlsx)</h2>
      <div style="overflow-x:auto;">
        <table>
          <thead>
            <tr>
              <th>Generated</th><th>Uploaded</th><th>Channel</th><th>Title</th><th>Part</th><th>Video ID</th><th>Scheduled For</th><th>Status</th>
            </tr>
          </thead>
          <tbody>
            {% for row in history %}
            <tr>
              <td>{{ row[0] }}</td><td>{{ row[1] }}</td><td>{{ row[2] }}</td><td>{{ row[6] }}</td>
              <td>{{ row[4] }}/{{ row[5] }}</td><td>{{ row[8] }}</td><td>{{ row[9] }}</td><td>{{ row[10] }}</td>
            </tr>
            {% endfor %}
          </tbody>
        </table>
      </div>
    </div>
  </div>

  <script>
    function pollJob(jobId, logEl) {
      logEl.style.display = "block";
      const timer = setInterval(async () => {
        const res = await fetch(`/api/job/${jobId}`);
        const data = await res.json();
        logEl.textContent = data.output || "Running...";
        if (data.done) clearInterval(timer);
      }, 2000);
    }

    document.getElementById("splitForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const logEl = document.getElementById("splitLog");
      logEl.style.display = "block";
      logEl.textContent = "Uploading video to local server & starting split...";
      const res = await fetch("/api/split", { method: "POST", body: fd });
      const data = await res.json();
      if (data.job_id) pollJob(data.job_id, logEl);
      else logEl.textContent = data.error || "Failed to start.";
    });

    async function runDaily() {
      const ch = document.getElementById("dailyChannel").value;
      const logEl = document.getElementById("dailyLog");
      logEl.style.display = "block";
      logEl.textContent = "Starting pipeline...";
      const res = await fetch("/api/daily", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ channel: ch })
      });
      const data = await res.json();
      if (data.job_id) pollJob(data.job_id, logEl);
      else logEl.textContent = data.error || "Failed to start.";
    }
  </script>
</body>
</html>"""


def _start_job(cmd: list[str]) -> str:
    job_id = uuid.uuid4().hex[:10]
    JOBS[job_id] = {"done": False, "output": "Starting...\n"}

    def _runner():
        proc = subprocess.Popen(
            cmd,
            cwd=ROOT_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        lines = []
        assert proc.stdout is not None
        for line in proc.stdout:
            lines.append(line)
            JOBS[job_id]["output"] = "".join(lines[-80:])
        proc.wait()
        JOBS[job_id]["output"] += f"\n[Exited with code {proc.returncode}]"
        JOBS[job_id]["done"] = True

    threading.Thread(target=_runner, daemon=True).start()
    return job_id


def _load_recent_history(limit: int = 15) -> list[list]:
    if not EXCEL_PATH.exists():
        return []
    wb = load_workbook(EXCEL_PATH, data_only=True)
    if "Series_History" not in wb.sheetnames:
        return []
    rows = list(wb["Series_History"].iter_rows(min_row=2, values_only=True))
    return [list(r) for r in reversed(rows[-limit:])]


@app.route("/login", methods=["GET", "POST"])
def login():
    error = ""
    info = request.args.get("info", "")
    if request.method == "POST":
        if request.form.get("otp", "").strip() == CURRENT_OTP:
            session["authed"] = True
            return redirect(url_for("index"))
        error = "Invalid OTP. Check your email or terminal."
    return render_template_string(LOGIN_HTML, error=error, info=info, otp_email=OTP_EMAIL)


@app.route("/send-otp", methods=["POST"])
def send_otp_route():
    global CURRENT_OTP
    CURRENT_OTP = f"{100000 + secrets.randbelow(900000)}"
    print(f"[OTP] Generated new OTP for {OTP_EMAIL}: {CURRENT_OTP}")
    ok, msg = send_otp_email(OTP_EMAIL, CURRENT_OTP)
    return redirect(url_for("login", info=msg))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
def index():
    if not session.get("authed"):
        return redirect(url_for("login"))
    channels = load_channels_from_excel()
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%dT09:00")
    return render_template_string(
        DASHBOARD_HTML,
        channels=channels,
        default_start=tomorrow,
        history=_load_recent_history(),
    )


@app.route("/api/split", methods=["POST"])
def api_split():
    if not session.get("authed"):
        return jsonify({"error": "Unauthorized"}), 401
    video = request.files.get("video")
    if not video or not video.filename:
        return jsonify({"error": "No video file uploaded."}), 400
    filename = secure_filename(video.filename)
    saved_path = UPLOAD_DIR / f"{uuid.uuid4().hex[:8]}_{filename}"
    video.save(saved_path)

    channel = request.form["channel"]
    title = request.form["title"]
    start_date = request.form["start_date"].replace("T", " ")
    interval = request.form.get("interval_hours", "12")

    cmd = [
        sys.executable,
        "-u",
        str(ROOT_DIR / "split_and_schedule.py"),
        "--channel",
        channel,
        "--video",
        str(saved_path),
        "--title",
        title,
        "--start-date",
        start_date,
        "--interval-hours",
        interval,
    ]
    return jsonify({"job_id": _start_job(cmd)})


@app.route("/api/daily", methods=["POST"])
def api_daily():
    if not session.get("authed"):
        return jsonify({"error": "Unauthorized"}), 401
    data = request.get_json(silent=True) or {}
    channel = (data.get("channel") or "").strip()
    cmd = [sys.executable, "-u", str(ROOT_DIR / "run_pipeline.py")]
    if channel:
        cmd.extend(["--channel", channel])
    return jsonify({"job_id": _start_job(cmd)})


@app.route("/api/job/<job_id>")
def api_job(job_id: str):
    if not session.get("authed"):
        return jsonify({"error": "Unauthorized"}), 401
    return jsonify(JOBS.get(job_id, {"done": True, "output": "Unknown job."}))


def main() -> None:
    global CURRENT_OTP
    parser = argparse.ArgumentParser(description="OTP-secured local web UI for YT-AUTOMATION.")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--otp", help="Optional fixed 6-digit OTP.")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    if args.otp:
        CURRENT_OTP = args.otp

    url = f"http://127.0.0.1:{args.port}"
    print("=" * 52)
    print(f"YT-AUTOMATION Web UI: {url}")
    print(f"One-Time Passcode (OTP): {CURRENT_OTP}")
    print("=" * 52)
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    app.run(host="127.0.0.1", port=args.port, debug=False)


if __name__ == "__main__":
    main()
