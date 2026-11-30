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
    """Generate the next serialized episode script & visual storyboard for a channel."""
    episodes_per_series = int(channel_cfg["series_config"]["episodes_per_series"])
    active_series = channel_state.get("active_series")

    if dry_run:
        part_num = int(active_series["current_part"]) if active_series else 1
        total_parts = int(active_series["total_parts"]) if active_series else episodes_per_series
        series_title = (
            active_series["series_title"]
            if active_series
            else f"{channel_cfg['channel_name']} Chronicles"
        )
        return {
            "series_title": series_title,
            "series_premise": f"A {total_parts}-part serialized journey for {channel_cfg['channel_name']}.",
            "part_number": part_num,
            "total_parts": total_parts,
            "youtube_title": f"{series_title} - Part {part_num} #Shorts",
            "youtube_description": f"Part {part_num} of {total_parts} in {series_title}.\n\n#Shorts #{channel_cfg['id']}",
            "tags": [channel_cfg["id"], "shorts", "series", f"part{part_num}"],
            "narration_script": (
                f"Welcome back to {series_title}, Part {part_num}. "
                f"Most people quit right before the breakthrough because they only see the struggle in front of them. "
                f"Every morning you show up, every rep you finish when your mind tells you to stop, you are rewriting your limits. "
                f"In the last chapter we talked about building the habit, but today is where discipline becomes identity. "
                f"You do not need perfect conditions, endless motivation, or anyone's permission to start. "
                f"You only need to win the next sixty seconds, then the next hour, then the next day. "
                f"Stay locked in, protect your focus, and do not miss what happens next in Part {part_num + 1}."
            ),
            "scenes": [
                {
                    "visual_prompt": f"{channel_cfg['visual_style']}, opening dramatic shot, scene 1",
                    "caption_focus": "Every great transformation begins now.",
                },
                {
                    "visual_prompt": f"{channel_cfg['visual_style']}, intense mid-action shot, scene 2",
                    "caption_focus": "Stay focused and keep pushing.",
                },
                {
                    "visual_prompt": f"{channel_cfg['visual_style']}, dramatic cliffhanger ending, scene 3",
                    "caption_focus": "The next chapter awaits.",
                },
            ],
            "episode_summary": f"Introduced key moment in Part {part_num} of {series_title}.",
            "next_hook": f"Reveal the turning point in Part {part_num + 1}.",
        }

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set in .env or environment variables.")

    client = genai.Client(api_key=api_key)
    model_name = os.getenv("GEMINI_TEXT_MODEL", "gemini-2.5-flash")

    completed_titles = channel_state.get("completed_series", [])
    if active_series:
        series_instruction = (
            f"Continue the ACTIVE series:\n"
            f"- Series Title: {active_series['series_title']}\n"
            f"- Premise: {active_series['series_premise']}\n"
            f"- Current Episode: Part {active_series['current_part']} of {active_series['total_parts']}\n"
            f"- Previous Episodes:\n  " + "\n  ".join(active_series.get("episodes_summary", [])) + "\n"
            f"- Hook from last episode to pay off now: {active_series.get('last_cliffhanger', '')}\n"
        )
    else:
        series_instruction = (
            f"Start a BRAND NEW {episodes_per_series}-part series (Part 1 of {episodes_per_series}).\n"
            f"Do NOT reuse any of these previously completed series titles: {completed_titles}\n"
        )

    prompt = f"""
You are the showrunner and scriptwriter for the YouTube Shorts channel "{channel_cfg['channel_name']}".
Channel Niche: {channel_cfg['niche']}
Tone: {channel_cfg['series_config']['tone']}
Visual Style: {channel_cfg['visual_style']}
Language: {channel_cfg['language']}

{series_instruction}

Requirements:
1. Write a gripping 48-56 second YouTube Short script (strictly 120-145 spoken words so the voiceover lands between 45 and 58 seconds).
2. Make it feel clearly connected to the series (reference the part number naturally in the hook or outro).
3. If this is NOT the final part, end with a strong cliffhanger/hook for the next part. If it IS the final part, deliver a satisfying payoff.
4. Break the visuals into 4 distinct 9:16 vertical scenes whose prompts strictly match the channel's visual style.
5. Return ONLY valid JSON matching this exact schema:
{{
  "series_title": "string",
  "series_premise": "string",
  "part_number": integer,
  "total_parts": integer,
  "youtube_title": "string (<= 95 chars, include Part X and #Shorts)",
  "youtube_description": "string (2-3 sentences + relevant hashtags including #Shorts)",
  "tags": ["string", "string"],
  "narration_script": "string (spoken words only, no stage directions or markdown)",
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

    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.85,
        ),
    )
    return json.loads(response.text)
