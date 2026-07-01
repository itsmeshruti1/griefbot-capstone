"""
Ritual Flow Skill (ADK Agent Skill)
=====================================
A custom ADK Agent Skill that encapsulates the state machine sequencing
logic for GriefBot's "letting go" ritual.

What is an ADK Agent Skill?
  In Google ADK, a Skill is a reusable, composable capability that an agent
  can invoke. Skills can be versioned, tested, and shared across agents.
  This skill manages the ordered state machine that drives the ritual from
  greeting through to closure.

Why a separate skill?
  The ritual flow logic (state ordering, MCP gating, progress calculation)
  is complex enough to warrant its own testable abstraction. It is decoupled
  from the orchestrator so it could be reused by:
    - A "GriefBot Lite" (text only, no MCP)
    - A "GriefBot Group" (multi-user session variant)
    - Future ritual types (e.g. letting go of relationships, habits)

Concepts demonstrated:
  - ADK Agent Skill pattern
  - Explicit consent gating before MCP calls
  - Pure, side-effect-free state logic (easy to unit test)

Usage:
  skill = RitualFlowSkill()
  initial  = skill.initial_state()              # "greeting"
  nxt      = skill.advance("greeting", "next")  # "story_elicit"
  progress = skill.progress("letter_gen")       # e.g. 0.57
  can_mcp  = skill.can_use_mcp("action_exec", consent_granted=True)
"""

from dataclasses import dataclass, field


@dataclass
class RitualState:
    """Represents one step in the letting-go ritual."""

    name: str
    display_name: str
    description: str
    order: int
    requires_consent: bool = False
    is_terminal: bool = False


# Ordered sequence of ritual steps — order values must be 0-based and contiguous
RITUAL_SEQUENCE = [
    RitualState("greeting",      "Welcome",           "Introduce the ritual",                  0),
    RitualState("story_elicit",  "Your story",        "Tell me about the object",              1),
    RitualState("reflection",    "Reflection",        "Hear back what you shared",             2),
    RitualState("consent_gate",  "Your consent",      "Choose to continue",                    3),
    RitualState("letter_gen",    "Memory letter",     "Receive your personalised letter",      4, requires_consent=True),
    RitualState("action_choice", "Choose an action",  "Sell, donate, keep, or release",        5, requires_consent=True),
    RitualState("action_exec",   "Taking action",     "The chosen action is carried out",      6, requires_consent=True),
    RitualState("closure",       "Closure",           "The ritual is complete",                7, is_terminal=True),
]

# Fast lookup by state name
_STATE_INDEX: dict[str, RitualState] = {s.name: s for s in RITUAL_SEQUENCE}


class RitualFlowSkill:
    """
    ADK Agent Skill: pure state-machine logic for the GriefBot ritual.

    All methods are side-effect free — they read state and return values
    but never mutate session data. The orchestrator applies the return values.
    """

    def initial_state(self) -> str:
        """Return the name of the first ritual state."""
        return RITUAL_SEQUENCE[0].name

    def advance(
        self,
        current_state: str,
        event: str = "next",
        consent_granted: bool = False,
    ) -> str:
        """
        Compute the next state given the current state and an event.

        Args:
            current_state   : name of the current ritual state
            event           : "next" to progress, "abort" to jump to closure
            consent_granted : whether the user has passed the consent gate

        Returns:
            The name of the next state to transition to.
        """
        if event == "abort":
            return "closure"

        state = _STATE_INDEX.get(current_state)
        if state is None or state.is_terminal:
            return "closure"

        # Boundary check — don't go past the last state
        if state.order + 1 >= len(RITUAL_SEQUENCE):
            return "closure"

        next_state = RITUAL_SEQUENCE[state.order + 1]

        # Block consent-required states until the user has explicitly opted in
        if next_state.requires_consent and not consent_granted:
            return current_state

        # Special case: if we ARE the consent gate and consent was refused, close
        if current_state == "consent_gate" and not consent_granted:
            return "closure"

        return next_state.name

    def progress(self, current_state: str) -> float:
        """
        Return a 0.0–1.0 progress ratio for the UI progress bar.

        Args:
            current_state : name of the current ritual state

        Returns:
            Float between 0.0 (start) and 1.0 (complete).
        """
        state = _STATE_INDEX.get(current_state)
        if state is None:
            return 0.0
        total_steps = len(RITUAL_SEQUENCE) - 1  # -1 so closure = 1.0
        return min(state.order / total_steps, 1.0)

    def is_complete(self, current_state: str) -> bool:
        """
        Return True if the current state is the terminal closure state.

        Args:
            current_state : name of the state to check

        Returns:
            True if the ritual has concluded.
        """
        state = _STATE_INDEX.get(current_state)
        return state is not None and state.is_terminal

    def can_use_mcp(self, current_state: str, consent_granted: bool) -> bool:
        """
        Return True only when it is safe and permitted to invoke an MCP tool.

        MCP tools may only be called:
          1. In the action_exec state (the only state where ActionRouter runs)
          2. When the user has explicitly granted consent (consent_gate passed)

        This method is the canonical gating check — any code path that wants
        to call an MCP tool should call this first.

        Args:
            current_state   : name of the current ritual state
            consent_granted : whether the user has passed the consent gate

        Returns:
            True if MCP calls are permitted, False otherwise.
        """
        return current_state == "action_exec" and consent_granted

    def all_states(self) -> list[dict]:
        """
        Return a list of all states with their metadata.
        Useful for rendering a step indicator in the UI.
        """
        return [
            {
                "name": s.name,
                "display_name": s.display_name,
                "description": s.description,
                "order": s.order,
                "is_terminal": s.is_terminal,
            }
            for s in RITUAL_SEQUENCE
        ]
