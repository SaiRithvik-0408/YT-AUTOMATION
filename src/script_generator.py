import json
import os
from typing import Any

from google import genai
from google.genai import types


def generate_episode_script(
    channel_cfg: dict[str, Any],
    channel_state: dict[str, Any],
    dry_run: bool = False,
) -> dict[str, Any]:
    """Generate the next serialized story-mode episode script & multi-voice dialogue."""
    episodes_per_series = int(channel_cfg["series_config"]["episodes_per_series"])
    active_series = channel_state.get("active_series")
    story_mode = bool(channel_cfg.get("story_mode", True))

    if dry_run:
        part_num = int(active_series["current_part"]) if active_series else 1
        total_parts = int(active_series["total_parts"]) if active_series else episodes_per_series
        series_title = (
            active_series["series_title"]
            if active_series
            else f"{channel_cfg['channel_name']} Chronicles"
        )
        dialogue_lines = [
            {
                "speaker": "Coach",
                "voice_slot": 0,
                "text": (
                    f"Stop wasting sets in the gym. Here are three science-backed tips to double your muscle growth starting today."
                ),
            },
            {
                "speaker": "Coach",
                "voice_slot": 0,
                "text": (
                    "Tip number one: slow down your eccentric. Taking three full seconds to lower the weight creates far more mechanical tension than bouncing reps."
                ),
            },
            {
                "speaker": "Trainer",
                "voice_slot": 1,
                "text": (
                    "Exactly. Most lifters rush the negative and wonder why their chest and back never grow. Control every inch of the movement."
                ),
            },
            {
                "speaker": "Coach",
                "voice_slot": 0,
                "text": (
                    "Tip number two: train within one or two reps of failure on your working sets, and rest at least two full minutes between heavy compound lifts."
                ),
            },
            {
                "speaker": "Coach",
                "voice_slot": 0,
                "text": (
                    "Tip number three: track every single lift in a notebook or app. If you do not add weight or reps over time, your muscles have zero reason to adapt. Save this Short and hit your next session harder."
                ),
            },
        ]
        return {
            "series_title": series_title,
            "series_premise": f"Actionable tips and episodes for {channel_cfg['channel_name']}.",
            "part_number": part_num,
            "total_parts": total_parts,
            "youtube_title": f"3 Gym Tips To Double Your Gains #Shorts",
            "youtube_description": f"Actionable gym tips for faster muscle growth.\n\n#Shorts #{channel_cfg['id']} #gymtips",
            "tags": [channel_cfg["id"], "shorts", "gymtips", "fitness"],
            "dialogue_lines": dialogue_lines,
            "narration_script": " ".join(line["text"] for line in dialogue_lines),
            "scenes": [
                {"visual_prompt": "realistic gym barbell squat rack", "caption_focus": "Stop wasting sets"},
                {"visual_prompt": "realistic athlete lifting dumbbells", "caption_focus": "Slow down the eccentric"},
                {"visual_prompt": "realistic bench press workout", "caption_focus": "Control every inch"},
                {"visual_prompt": "realistic deadlift gym weights", "caption_focus": "Train near failure"},
                {"visual_prompt": "realistic fitness athlete resting", "caption_focus": "Rest 2 full minutes"},
                {"visual_prompt": "realistic gym pull ups workout", "caption_focus": "Track every lift"},
                {"visual_prompt": "realistic bodybuilder gym mirror", "caption_focus": "Progressive overload"},
                {"visual_prompt": "realistic gym kettlebell training", "caption_focus": "Hit your next session"},
            ],
            "episode_summary": "Shared 3 actionable hypertrophy gym tips.",
            "next_hook": "",
        }

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set in .env or environment variables.")

    client = genai.Client(api_key=api_key)
    completed_titles = channel_state.get("completed_series", [])
    if story_mode and active_series:
        series_instruction = (
            f"Continue the ACTIVE story-mode series:\n"
            f"- Series Title: {active_series['series_title']}\n"
            f"- Premise: {active_series['series_premise']}\n"
            f"- Current Episode: Part {active_series['current_part']} of {active_series['total_parts']}\n"
            f"- Previous Episodes:\n  " + "\n  ".join(active_series.get("episodes_summary", [])) + "\n"
            f"- Hook from last episode to pay off now: {active_series.get('last_cliffhanger', '')}\n"
        )
    elif story_mode:
        series_instruction = (
            f"Start a BRAND NEW {episodes_per_series}-part serialized story (Part 1 of {episodes_per_series}).\n"
            f"Do NOT reuse any of these previously completed series titles: {completed_titles}\n"
        )
    else:
        series_instruction = (
            f"Create a standalone story-driven Short (Part 1 of 1) for this channel.\n"
        )

    num_char_voices = len(channel_cfg.get("character_voices", []))
    prompt = f"""
You are the showrunner and scriptwriter for the YouTube Shorts channel "{channel_cfg['channel_name']}".
Channel Niche: {channel_cfg['niche']}
Tone: {channel_cfg['series_config']['tone']}
Visual Style: {channel_cfg['visual_style']}
Language: {channel_cfg['language']}

{series_instruction}

Requirements:
1. Write a gripping 55-59 second YouTube Short (strictly 150-170 spoken words total across all lines so the voiceover lands right near the 60-second YouTube Shorts max limit).
2. {"Use **multiple characters/speakers** in STORY MODE (`voice_slot: 0` Narrator, `voice_slot: 1..N` characters)." if story_mode else "Deliver **practical, high-value tips** directly (`voice_slot: 0` primary coach/host, optionally `voice_slot: 1` for a quick co-host tip)."}
3. {"Reference the series and part number naturally and end with a cliffhanger unless it is the finale." if story_mode else "Make it a crisp, actionable tips video with a strong hook and call to action."}
4. Break the visuals into **8 distinct 9:16 scenes** (about 6-7 seconds each) with realistic, concrete photo search keywords in `visual_prompt` matching the channel's visual style.
6. Return ONLY valid JSON matching this exact schema:
{{
  "series_title": "string",
  "series_premise": "string",
  "part_number": integer,
  "total_parts": integer,
  "youtube_title": "string (<= 95 chars, include Part X and #Shorts)",
  "youtube_description": "string (2-3 sentences + relevant hashtags including #Shorts)",
  "tags": ["string", "string"],
  "dialogue_lines": [
    {{
      "speaker": "Narrator or Character Name",
      "voice_slot": 0,
      "text": "Spoken dialogue line (no stage directions)"
    }}
  ],
  "scenes": [
    {{
      "visual_prompt": "string (detailed 9:16 visual prompt)",
      "caption_focus": "string"
    }}
  ],
  "episode_summary": "string (1-2 sentence summary for continuity)",
  "next_hook": "string (what the next episode should continue from, or empty if finale)"
}}
"""

    primary_model = os.getenv("GEMINI_TEXT_MODEL", "gemini-3.8-flash")
    fallback_models = [
        primary_model,
        "gemini-3.7-flash",
        "gemini-3.6-flash",
        "gemini-3.5-flash",
        "gemini-3.1-flash-lite",
        "gemini-3.5-flash-lite",
    ]
    tried = []
    response = None
    last_exc: Exception | None = None
    for m in dict.fromkeys(fallback_models):
        tried.append(m)
        try:
            response = client.models.generate_content(
                model=m,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.85,
                ),
            )
            break
        except Exception as exc:
            last_exc = exc
            print(f"[Gemini Text fallback] {m} failed ({exc}); trying next...")
    if response is None:
        raise RuntimeError(f"All Gemini text models failed ({tried}): {last_exc}")

    data = json.loads(response.text)
    if "narration_script" not in data:
        data["narration_script"] = " ".join(
            line["text"] for line in data.get("dialogue_lines", [])
        )
    return data
