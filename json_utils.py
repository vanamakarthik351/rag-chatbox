"""
json_utils.py — Shared helper for parsing structured JSON out of LLM responses.

Models occasionally wrap JSON in markdown fences despite instructions not to;
this strips those before parsing so callers don't have to repeat the logic.
"""
import json
import re


def parse_json_response(text: str) -> dict:
    """Strip markdown code fences (if present) and parse the remaining text as JSON.

    Raises json.JSONDecodeError if the text still isn't valid JSON after cleanup --
    callers should catch that and show a friendly "try again" message rather than crash.
    """
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)
