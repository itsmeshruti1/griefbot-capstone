"""
GriefBot Orchestrator Agent
============================
Top-level agent in the GriefBot multi-agent system. Implements the ADK
orchestrator pattern: owns session state, steps through the ritual state
machine via RitualFlowSkill, delegates to specialised sub-agents at the
correct moments, and enforces the security consent gate.

Multi-Agent Architecture (ADK):
  User Input
      │
      ▼
  GriefBotOrchestrator  ◄── RitualFlowSkill (ADK Agent Skill)
      │
      ├──► StorytellerAgent   (elicit: structured empathetic questioning)
      ├──► MemoryWriterAgent  (generate: personalised farewell letter)
      └──► ActionRouterAgent  (execute: Gmail MCP | eBay MCP | Charity MCP)

Security layer (tools/security.py) is applied at two boundaries:
  1. validate_input()  — checked on EVERY user message in app.py before
                         it reaches the orchestrator
  2. redact_pii()      — applied to the object profile BEFORE it is sent
                         to MemoryWriter or ActionRouter
  3. validate_consent()— explicit affirmative check before any LLM
                         generation or MCP call is permitted

Session data lives in Python dicts only — no database, no disk writes.
All session data is deleted from _sessions on ritual completion (app.py).
"""

import asyncio
import os

from agents.storyteller import StorytellerAgent
from agents.memory_writer import MemoryWriterAgent
from agents.action_router import ActionRouterAgent
from skills.ritual_flow import RitualFlowSkill
from tools.security import redact_pii, validate_consent

# ---------------------------------------------------------------------------
# Ritual state identifiers — must match RitualFlowSkill.RITUAL_SEQUENCE names
# ---------------------------------------------------------------------------
RITUAL_STATES = [
    "greeting",       # Welcome the user, explain what GriefBot does
    "story_elicit",   # StorytellerAgent: structured empathetic questioning
    "reflection",     # Orchestrator: reflect back what was shared
    "consent_gate",   # Security: explicit opt-in before any external action
    "letter_gen",     # MemoryWriterAgent: generate the memory letter
    "action_choice",  # Present the four action options to the user
    "action_exec",    # ActionRouterAgent: call the appropriate MCP tool
    "closure",        # Final message — session data cleared after this
]


class GriefBotOrchestrator:
    """
    ADK Orchestrator Agent for GriefBot.

    Responsibilities:
    - Own and mutate the session dict across conversation turns
    - Route each user message to the correct state handler
    - Delegate to StorytellerAgent, MemoryWriterAgent, ActionRouterAgent
    - Enforce PII redaction and consent gate at agent boundaries
    - Use RitualFlowSkill to query state progress for the UI progress bar

    Design pattern: State Machine
      Each RITUAL_STATE maps to a `_handle_<state>` method.
      State transitions are set explicitly within handlers rather than
      delegated to RitualFlowSkill.advance(), so the orchestrator retains
      full control over branching (e.g. consent refused → jump to closure).
    """

    def __init__(self):
        # Sub-agents — instantiated once, reused across all sessions
        self.storyteller = StorytellerAgent()
        self.memory_writer = MemoryWriterAgent()
        self.action_router = ActionRouterAgent()

        # ADK Agent Skill: manages state ordering and MCP gating logic
        # Exposed publicly so app.py can call ritual_skill.progress(state)
        self.ritual_skill = RitualFlowSkill()

    def create_session(self) -> dict:
        """
        Create a fresh in-memory session dict.

        All state is stored here — no database, no disk.
        The dict is deleted from _sessions in app.py when completed=True.
        """
        return {
            "ritual_state": "greeting",
            "history": [],           # list of {role, content} dicts — last 10 used
            "object_profile": {},    # populated by StorytellerAgent
            "memory_letter": "",     # populated by MemoryWriterAgent
            "chosen_action": None,   # "email" | "sell" | "donate" | "release"
            "consent_granted": False,
            "completed": False,
        }

    # ------------------------------------------------------------------
    # Main entry point — called once per HTTP POST /chat turn
    # ------------------------------------------------------------------

    async def run(self, session: dict, user_message: str) -> str:
        """
        Route the user's message to the correct state handler.

        Args:
            session      : the in-memory session dict for this user
            user_message : the raw (already validate_input-checked) user text

        Returns:
            The agent's reply string to be sent back to the client.
        """
        state = session.get("ritual_state", "greeting")
        session["history"].append({"role": "user", "content": user_message})

        # Dispatch to state handler — default to _handle_unknown for safety
        handler = getattr(self, f"_handle_{state}", self._handle_unknown)
        response = await handler(session, user_message)

        session["history"].append({"role": "assistant", "content": response})
        return response

    # ------------------------------------------------------------------
    # State handlers
    # ------------------------------------------------------------------

    async def _handle_greeting(self, session: dict, _user_message: str) -> str:
        """
        GREETING state — welcome message.
        Immediately transitions to story_elicit so the next user message
        starts the storytelling flow.
        """
        session["ritual_state"] = "story_elicit"
        return (
            "Hello. I'm GriefBot — I help people let go of objects "
            "they've been holding onto.\n\n"
            "Sometimes it's a childhood toy, a car, old clothes, or a "
            "gift from someone who's no longer here. We accumulate things "
            "that carry feelings we haven't fully processed.\n\n"
            "Tell me: what object are you thinking about letting go of?"
        )

    async def _handle_story_elicit(self, session: dict, user_message: str) -> str:
        """
        STORY_ELICIT state — delegates to StorytellerAgent.

        StorytellerAgent uses Gemini with a structured JSON system prompt
        to extract object_name, emotional_meaning, and reason_for_letting_go
        across multiple conversational turns.

        When profile["complete"] is True, transitions to reflection.
        In MOCK_MODE, simulates three turns of questioning locally.
        """
        if os.getenv("MOCK_MODE") == "True":
            # MOCK_MODE: simulate storyteller locally without Gemini API call
            profile = session["object_profile"]
            if not profile.get("object_name"):
                profile["object_name"] = user_message
                profile["complete"] = False
                profile["next_question"] = (
                    f"Thank you for telling me about the '{user_message}'. "
                    "What does this object represent to you emotionally?"
                )
            elif not profile.get("emotional_meaning"):
                profile["emotional_meaning"] = user_message
                profile["complete"] = False
                profile["next_question"] = (
                    "That sounds very meaningful. "
                    "Why do you feel that now is the right time to let it go?"
                )
            else:
                profile["reason_for_letting_go"] = user_message
                profile["complete"] = True
            session["object_profile"] = profile
        else:
            # REAL MODE: delegate to StorytellerAgent (Gemini)
            # Passes the last 10 turns of history for context continuity
            profile = await self.storyteller.elicit(
                history=session["history"],
                latest=user_message,
            )
            session["object_profile"] = profile

        # When the storyteller has all three fields, move to reflection
        if profile.get("complete"):
            session["ritual_state"] = "reflection"
            return await self._handle_reflection(session, user_message)

        return profile["next_question"]

    async def _handle_reflection(self, session: dict, _user_message: str) -> str:
        """
        REFLECTION state — orchestrator summarises what the user shared.

        This step gives the user a chance to hear their story reflected back
        before committing to the consent gate. It also serves as a natural
        pause in the ritual.
        """
        profile = session["object_profile"]
        session["ritual_state"] = "consent_gate"

        return (
            "Here's what I heard:\n\n"
            f"  The object:          {profile.get('object_name', '...')}\n"
            f"  What it represents:  {profile.get('emotional_meaning', '...')}\n"
            f"  Why now:             {profile.get('reason_for_letting_go', '...')}\n\n"
            "Before we go further, I'd like your permission to:\n"
            "  1. Generate a personal memory letter (stays private to you)\n"
            "  2. Optionally help you sell, donate, or formally release the object\n\n"
            "Do you want to continue? (yes / no)"
        )

    async def _handle_consent_gate(self, session: dict, user_message: str) -> str:
        """
        CONSENT_GATE state — security checkpoint.

        validate_consent() (tools/security.py) requires an explicit affirmative.
        Ambiguous responses are treated as non-consent — the ritual closes
        gracefully without any external call or LLM generation.

        This gate blocks ALL downstream MCP calls and LLM generation until
        the user has clearly opted in.
        """
        consented = validate_consent(user_message)

        if not consented:
            session["ritual_state"] = "closure"
            return (
                "That's completely okay. Whenever you're ready — "
                "or not — I'm here.\n\n"
                "No letter has been generated. No action has been taken. "
                "Your story stays with you."
            )

        # Set consent flag — ActionRouterAgent checks this before any MCP call
        session["consent_granted"] = True
        session["ritual_state"] = "letter_gen"
        return await self._handle_letter_gen(session, user_message)

    async def _handle_letter_gen(self, session: dict, _user_message: str) -> str:
        """
        LETTER_GEN state — delegates to MemoryWriterAgent.

        The object profile is PII-redacted (redact_pii) before being sent
        to the LLM. This ensures names, emails, addresses mentioned in the
        user's story are stripped before leaving the session.

        In MOCK_MODE, generates a deterministic template letter locally.
        """
        # Security: redact PII from profile before passing to external LLM
        safe_profile = redact_pii(session["object_profile"])

        if os.getenv("MOCK_MODE") == "True":
            # MOCK_MODE: deterministic template letter — no Gemini call
            obj = safe_profile.get("object_name", "object")
            meaning = safe_profile.get("emotional_meaning", "memories")
            reason = safe_profile.get("reason_for_letting_go", "moving on")
            letter = (
                f"Dear {obj},\n\n"
                f"I am writing this as a final farewell. For a long time, you "
                f"represented {meaning}. Every time I looked at you, I was "
                f"carried back to those moments.\n\n"
                f"But now, {reason}, and it is time to make space — for what "
                f"comes next, and for who I am becoming.\n\n"
                f"Thank you for being part of my journey. "
                f"I release you with gratitude and love.\n\n"
                "— With memory and grace"
            )
        else:
            # REAL MODE: delegate to MemoryWriterAgent (Gemini)
            letter = await self.memory_writer.generate(profile=safe_profile)

        session["memory_letter"] = letter
        session["ritual_state"] = "action_choice"

        return (
            "Here is your memory letter:\n\n"
            f"───────────────────────────\n"
            f"{letter}\n"
            f"───────────────────────────\n\n"
            "Now, what would you like to do with the object?\n\n"
            "  [1] Email this letter to myself — and keep the object\n"
            "  [2] Sell it   (I'll help you draft a listing)\n"
            "  [3] Donate it (I'll find a charity)\n"
            "  [4] Just release it — no further action needed\n\n"
            "Enter 1, 2, 3, or 4."
        )

    async def _handle_action_choice(self, session: dict, user_message: str) -> str:
        """
        ACTION_CHOICE state — parse the user's chosen action.

        Maps numeric input to action strings used by ActionRouterAgent.
        Re-prompts on invalid input without advancing state.
        """
        choice_map = {
            "1": "email",
            "2": "sell",
            "3": "donate",
            "4": "release",
        }
        choice = choice_map.get(user_message.strip())

        if choice is None:
            return "Please enter 1, 2, 3, or 4 to choose your next step."

        session["chosen_action"] = choice
        session["ritual_state"] = "action_exec"
        return await self._handle_action_exec(session, user_message)

    async def _handle_action_exec(self, session: dict, _user_message: str) -> str:
        """
        ACTION_EXEC state — delegates to ActionRouterAgent.

        ActionRouterAgent dispatches to the correct MCP tool:
          email   → Gmail MCP
          sell    → eBay MCP
          donate  → Charity MCP (Gemini-backed)
          release → No external call

        A second PII redaction pass is applied to the profile here as a
        defence-in-depth measure, in case the session was mutated after
        the first redaction in _handle_letter_gen.
        """
        if os.getenv("MOCK_MODE") == "True":
            # MOCK_MODE: return canned results — no MCP calls made
            action = session["chosen_action"]
            result_map = {
                "email":   "✉️  Your memory letter has been sent to your inbox (simulated).",
                "sell":    "🏷️  A draft marketplace listing has been created (simulated).",
                "donate":  "🤝  Your object has been matched with a local charity (simulated).",
                "release": "🕊️  Released. The space has been cleared.",
            }
            result = result_map.get(action, "Action processed.")
        else:
            # REAL MODE: delegate to ActionRouterAgent with PII-safe profile
            result = await self.action_router.execute(
                action=session["chosen_action"],
                letter=session["memory_letter"],
                profile=redact_pii(session["object_profile"]),  # defence-in-depth
            )

        session["ritual_state"] = "closure"
        return await self._handle_closure(session, result)

    async def _handle_closure(self, session: dict, action_result: str = "") -> str:
        """
        CLOSURE state — final message.

        Marks the session as completed. app.py deletes the session from
        _sessions after this response is sent, ensuring no data lingers.
        """
        session["completed"] = True
        return (
            f"{action_result}\n\n"
            "────────────────────────────\n"
            "The ritual is complete.\n\n"
            "Letting go doesn't mean forgetting. It means making space.\n"
            "Take care of yourself."
        )

    async def _handle_unknown(self, session: dict, _user_message: str) -> str:
        """Fallback for unexpected or corrupt ritual states."""
        session["ritual_state"] = "closure"
        session["completed"] = True
        return (
            "Something went wrong with the ritual flow. "
            "No data has been saved or sent. Please refresh to start again."
        )


# ---------------------------------------------------------------------------
# CLI entry point: python -m agents.orchestrator
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys
    from dotenv import load_dotenv

    async def _cli_main():
        load_dotenv()
        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not api_key:
            print(
                "Error: GEMINI_API_KEY or GOOGLE_API_KEY is not set.\n"
                "Set it in a .env file or export it before running.",
                file=sys.stderr,
            )
            sys.exit(1)
        os.environ["GEMINI_API_KEY"] = api_key

        orchestrator = GriefBotOrchestrator()
        session = orchestrator.create_session()

        print("\n── GriefBot CLI ──────────────────────────\n")
        # Send an empty first message to trigger the greeting handler
        response = await orchestrator.run(session, "")
        print(f"GriefBot: {response}\n")

        while not session.get("completed", False):
            try:
                user_input = input("You: ").strip()
                if not user_input:
                    continue
                response = await orchestrator.run(session, user_input)
                print(f"\nGriefBot: {response}\n")
            except (KeyboardInterrupt, EOFError):
                print("\nSession ended by user.")
                break
            except Exception as exc:
                print(f"\nError: {exc}\n")
                break

    try:
        asyncio.run(_cli_main())
    except KeyboardInterrupt:
        print("\nInterrupted.")
