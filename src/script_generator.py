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
                "speaker": "Narrator",
                "voice_slot": 0,
                "text": f"Welcome back to {series_title}, Part {part_num}. It was five in the morning when everything changed.",
            },
            {
                "speaker": "Character A",
                "voice_slot": 1,
                "text": "You really think we can pull this off after what happened yesterday? Everyone else already walked away.",
            },
            {
                "speaker": "Character B",
                "voice_slot": 2,
                "text": "Let them walk. Consistency is not supposed to feel easy. One more round, right now, no excuses.",
            },
            {
                "speaker": "Narrator",
                "voice_slot": 0,
                "text": f"Every rep, every decision, builds the version of you that refuses to break. Stay locked in for Part {part_num + 1}.",
            },
        ]
        return {
            "series_title": series_title,
            "series_premise": f"A {total_parts}-part serialized story for {channel_cfg['channel_name']}.",
            "part_number": part_num,
            "total_parts": total_parts,
            "youtube_title": f"{series_title} - Part {part_num} #Shorts",
            "youtube_description": f"Part {part_num} of {total_parts} in {series_title}.\n\n#Shorts #{channel_cfg['id']}",
            "tags": [channel_cfg["id"], "shorts", "story", f"part{part_num}"],
            "dialogue_lines": dialogue_lines,
            "narration_script": " ".join(line["text"] for line in dialogue_lines),
            "scenes": [
                {
                    "visual_prompt": f"{channel_cfg['visual_style']}, opening dramatic shot, scene 1",
                    "caption_focus": "Everything changed at 5 AM.",
                },
                {
                    "visual_prompt": f"{channel_cfg['visual_style']}, intense dialogue confrontation, scene 2",
                    "caption_focus": "No excuses.",
                },
                {
                    "visual_prompt": f"{channel_cfg['visual_style']}, dramatic cliffhanger ending, scene 3",
                    "caption_focus": "The next chapter awaits.",
                },
            ],
            "episode_summary": f"Introduced key turning point in Part {part_num} of {series_title}.",
            "next_hook": f"Reveal what happens next in Part {part_num + 1}.",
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
1. Write a gripping 48-56 second YouTube Short in **STORY MODE** (strictly 120-145 spoken words total across all lines so the voiceover lands between 45 and 58 seconds).
2. Use **multiple characters/speakers** so the video feels like an immersive story:
   - `voice_slot: 0` is the Narrator.
   - `voice_slot: 1`..`{max(1, num_char_voices)}` are distinct story characters (e.g., Protagonist, Coach, Rival, Mentor, Master, Disciple, Analyst).
   - Alternate naturally between Narrator (`voice_slot: 0`) and characters (`voice_slot: 1`, `2`, etc.).
3. Reference the series and part number naturally in the opening or cliffhanger.
4. If this is NOT the final part, end with a strong cliffhanger/hook for the next part. If it IS the final part, deliver a satisfying payoff.
5. Break the visuals into 4 distinct 9:16 vertical scenes whose prompts strictly match the channel's visual style.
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
    fallback_models = [primary_model, "gemini-3.7-flash", "gemini-3.6-flash", "gemini-2.5-flash"]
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
