"""
Memory Writer Agent
====================
Sub-agent responsible for generating the personalised memory letter — the
emotional centrepiece of the GriefBot ritual.

Design decisions:
  - Uses Gemini 2.5 Flash for fast, creative generation with a tight system prompt.
  - Receives a PII-redacted profile from the orchestrator (enforced upstream).
  - The system prompt instructs the model to write IN the user's voice, not as an AI.
  - Letter length is bounded (150–250 words) to feel intimate, not overwhelming.
  - Only called AFTER consent is granted (enforced by orchestrator state machine).

Why a separate agent?
  The letter generation step has distinct concerns: it needs creative instruction,
  specific formatting constraints, and a different tone from the conversational
  Storyteller. Keeping it separate makes each agent testable and swappable.
"""

from google import genai
from google.genai import types

MEMORY_WRITER_SYSTEM = """You are the Memory Writer component of GriefBot.
Your task is to write a warm, personal memory letter on behalf of the user
to an object they are letting go of.

The letter should:
- Be addressed TO the object (e.g., "Dear red bicycle,")
- Acknowledge what the object witnessed and carried
- Name the emotions honestly — this is not a celebration, it's a farewell
- Close with permission to let go, and gratitude
- Be 150–250 words — short enough to feel intimate, long enough to feel complete
- Sound like it was written BY the user, not by an AI

Write ONLY the letter. No preamble, no explanation, no sign-off from you.
Start with "Dear [object name]," and end with a closing line and a dash."""


class MemoryWriterAgent:
    """
    Sub-agent that generates the personalised memory farewell letter.

    Takes the structured object profile (name, emotional meaning, reason for
    letting go) produced by StorytellerAgent and turns it into a first-person
    letter addressed directly to the object.

    Called once per session, only after consent is granted.
    """

    def __init__(self):
        # Gemini 2.5 Flash: fast creative generation with system instruction support
        self.model_name = "gemini-2.5-flash"

    @property
    def client(self):
        """Lazy-initialise the Gemini client to avoid import-time API calls."""
        if not hasattr(self, "_client"):
            self._client = genai.Client()
        return self._client

    async def generate(self, profile: dict) -> str:
        """
        Generate the memory letter from the object profile.

        Args:
            profile: PII-redacted dict with keys:
                     - object_name        : what the object is
                     - emotional_meaning  : what it represents to the user
                     - reason_for_letting_go : why now is the time

        Returns:
            The full memory letter as a plain string, stripped of whitespace.
        """
        # Construct a structured prompt that gives the model all emotional context
        prompt = (
            f"Write a memory letter for someone letting go of: "
            f"{profile.get('object_name', 'this object')}\n\n"
            f"What this object meant to them: "
            f"{profile.get('emotional_meaning', 'something deeply personal')}\n\n"
            f"Why they are letting go now: "
            f"{profile.get('reason_for_letting_go', 'it is time to move forward')}\n\n"
            "Write the letter now."
        )

        # Invoke Gemini with creative system instruction
        # The system prompt enforces letter format, length, and voice.
        response = self.client.models.generate_content(
            model=self.model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=MEMORY_WRITER_SYSTEM,
            ),
        )
        return response.text.strip()
