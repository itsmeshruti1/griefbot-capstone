"""
Storyteller Agent
==================
Sub-agent responsible for eliciting the emotional story of the object from
the user through structured, empathetic conversational questioning.

Design decisions:
  - Uses Gemini 2.5 Flash with a structured JSON system prompt so that
    the model's output can be parsed reliably without a secondary parsing step.
  - Asks ONE question per turn — keeps the ritual feeling unhurried.
  - Limits conversation history to the last 10 turns to stay within token budgets.
  - Sets "complete": true in the JSON response when all three required fields
    (object_name, emotional_meaning, reason_for_letting_go) have been gathered.
  - Falls back gracefully if the model returns malformed JSON.

Why a separate agent?
  Storytelling requires a distinct tone (warm, open-ended, non-judgmental)
  and a specific output schema (structured JSON for downstream agents).
  Separating it from the orchestrator and memory writer keeps each agent's
  prompt and concerns clean.
"""

import json
import re
from typing import Any

from google import genai
from google.genai import types

# Fields that must all be non-empty for the profile to be considered complete
REQUIRED_FIELDS = ["object_name", "emotional_meaning", "reason_for_letting_go"]

STORYTELLER_SYSTEM = """You are the Storyteller component of GriefBot, a compassionate
conversational agent that helps people process letting go of objects.

Your job is to ask gentle, open-ended questions to understand:
1. What the object IS (name, description)
2. What it MEANS emotionally (memories, person it's associated with, era of life)
3. WHY the person is letting go now (change in life, healing, practical reasons)

Rules:
- Ask only ONE question at a time
- Be warm and unhurried — this is not a form to fill
- Never rush the user toward a decision
- When you have collected enough detail for all three fields, set "complete": true
- Always respond ONLY with valid JSON in this exact shape:

{
  "next_question": "...",
  "object_name": "...",
  "emotional_meaning": "...",
  "reason_for_letting_go": "...",
  "complete": false
}

Leave fields as empty strings if not yet known. Never add extra keys."""


class StorytellerAgent:
    """
    ADK sub-agent for structured emotional elicitation.

    Interacts with Gemini using a multi-turn conversation history and a
    strict JSON system prompt. Returns a structured profile dict that
    the orchestrator stores in session["object_profile"].

    Output schema:
      {
        "next_question"         : str   — the question to show the user next
        "object_name"           : str   — what the object is
        "emotional_meaning"     : str   — what it represents
        "reason_for_letting_go" : str   — why they're letting go now
        "complete"              : bool  — True when all fields are filled
      }
    """

    def __init__(self):
        # Gemini 2.5 Flash: fast, structured JSON generation via response_mime_type
        self.model_name = "gemini-2.5-flash"

    @property
    def client(self):
        """Lazy-initialise the Gemini client to avoid import-time API calls."""
        if not hasattr(self, "_client"):
            self._client = genai.Client()
        return self._client

    async def elicit(self, history: list[dict], latest: str) -> dict[str, Any]:
        """
        Send the conversation history to Gemini and get the next question
        or the completed profile.

        Args:
            history : list of {role, content} dicts from the session
            latest  : the most recent user message

        Returns:
            Parsed profile dict matching the output schema above.
        """
        # Build a contents list from the last 10 history turns (token budget)
        contents = []
        for turn in history[-10:]:
            role = "user" if turn["role"] == "user" else "model"
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=turn["content"])],
                )
            )

        # Ensure the conversation ends with the user's latest input
        if not contents or contents[-1].role != "user":
            contents.append(
                types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=latest)],
                )
            )

        # response_mime_type="application/json" constrains Gemini to pure JSON output
        response = self.client.models.generate_content(
            model=self.model_name,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=STORYTELLER_SYSTEM,
                response_mime_type="application/json",
            ),
        )
        return self._parse_profile(response.text)

    def _parse_profile(self, raw_text: str) -> dict[str, Any]:
        """
        Safely parse the JSON response from Gemini.

        Strips markdown code fences (```json ... ```) that the model may
        add despite the response_mime_type constraint, then parses the JSON.
        Fills in safe defaults on any parse failure so the ritual can continue.

        Args:
            raw_text : the raw string from the model response

        Returns:
            A dict conforming to the output schema.
        """
        # Strip any markdown code fences the model might have added
        clean = re.sub(r"```(?:json)?|```", "", raw_text).strip()

        try:
            profile = json.loads(clean)
        except json.JSONDecodeError:
            # Graceful fallback — the ritual continues with a generic prompt
            profile = {
                "next_question": (
                    "Tell me more — what does this object mean to you?"
                ),
                "object_name": "",
                "emotional_meaning": "",
                "reason_for_letting_go": "",
                "complete": False,
            }

        # Guarantee all schema fields are present, even if the model omitted some
        for field in REQUIRED_FIELDS + ["next_question"]:
            profile.setdefault(field, "")
        profile.setdefault("complete", False)

        # Only mark complete if all three required content fields are non-empty
        if profile.get("complete"):
            profile["complete"] = all(
                profile.get(f, "").strip() for f in REQUIRED_FIELDS
            )

        return profile
