"""
Security Tools
==============
Core security primitives for GriefBot. Applied at every boundary where
data leaves the local session — before MCP tool calls and before LLM
generation of the memory letter.

Three security features (course requirement: demonstrate in code):

1. PII Redaction (redact_pii / _redact_string)
   ─────────────────────────────────────────────
   Strips personal identifiers (emails, phone numbers, full names, addresses,
   postcodes) from the object profile before it is sent to MemoryWriterAgent
   (Gemini) or ActionRouterAgent (Gmail/eBay/Charity MCPs).
   Applied twice for defence-in-depth: once before letter generation and once
   before MCP dispatch.

2. Consent Validation (validate_consent)
   ──────────────────────────────────────
   Requires explicit affirmative intent before any LLM generation or MCP call
   is triggered. Ambiguous or negative responses are treated as non-consent.
   The orchestrator checks this at the consent_gate state.

3. Input Validation (validate_input)
   ────────────────────────────────────
   Runs on EVERY incoming user message in app.py (before the orchestrator
   ever sees it). Enforces a maximum length and detects common prompt
   injection patterns. Returns (is_safe: bool, reason: str).

Principles:
  - No raw user text is logged or persisted.
  - All redaction uses regex — no third-party PII libraries needed.
  - Security checks are pure functions with no side effects, making them
    trivially unit-testable (see tests/test_core.py).
"""

import copy
import re

# ---------------------------------------------------------------------------
# 1. PII Redaction
# ---------------------------------------------------------------------------

# Ordered list of (compiled_regex, replacement_token) pairs.
# Order matters: more specific patterns (email) before broader ones (name).
_PII_PATTERNS: list[tuple[re.Pattern, str]] = [
    # Email addresses (RFC 5321 simplified)
    (
        re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
        "[EMAIL]",
    ),
    # Phone numbers (international and domestic, 7–15 digits)
    (
        re.compile(r"\+?[\d\s\-().]{7,15}\d"),
        "[PHONE]",
    ),
    # Full names (Title Case two-word patterns — catches "Sarah Johnson" etc.)
    (
        re.compile(r"\b[A-Z][a-z]{1,20}\s[A-Z][a-z]{1,20}\b"),
        "[NAME]",
    ),
    # Street addresses (number + street name + road type)
    (
        re.compile(
            r"\b\d{1,5}\s[A-Z][a-z]+\s"
            r"(?:Street|St|Avenue|Ave|Road|Rd|Lane|Ln|Drive|Dr|Court|Ct)\b"
        ),
        "[ADDRESS]",
    ),
    # UK postcodes and US ZIP codes
    (
        re.compile(r"\b\d{6}\b|\b\d{5}(?:-\d{4})?\b"),
        "[POSTCODE]",
    ),
]


def redact_pii(profile: dict) -> dict:
    """
    Return a deep copy of the profile dict with all PII removed from
    string values and string list items.

    Args:
        profile : the session object_profile dict

    Returns:
        A new dict with the same structure but PII replaced by tokens.
    """
    safe = copy.deepcopy(profile)
    for key, value in safe.items():
        if isinstance(value, str):
            safe[key] = _redact_string(value)
        elif isinstance(value, list):
            safe[key] = [
                _redact_string(item) if isinstance(item, str) else item
                for item in value
            ]
    return safe


def _redact_string(text: str) -> str:
    """
    Apply all PII patterns to a single string and return the redacted result.

    Args:
        text : raw string potentially containing PII

    Returns:
        The string with PII replaced by placeholder tokens.
    """
    for pattern, placeholder in _PII_PATTERNS:
        text = pattern.sub(placeholder, text)
    return text


# ---------------------------------------------------------------------------
# 2. Consent Validation
# ---------------------------------------------------------------------------

# Explicit affirmative tokens — only these (and their substrings) grant consent
_AFFIRMATIVE_TOKENS: set[str] = {
    "yes", "yeah", "yep", "yup", "sure", "ok", "okay", "alright",
    "proceed", "continue", "go ahead", "absolutely", "definitely",
    "of course", "please", "do it", "agreed", "confirm", "confirmed",
}

# Explicit negative tokens — any of these in the message denies consent
_NEGATIVE_TOKENS: set[str] = {
    "no", "nope", "nah", "stop", "cancel", "quit", "exit", "don't",
    "do not", "refuse", "decline", "not now", "later", "skip",
}


def validate_consent(user_message: str) -> bool:
    """
    Determine whether the user's message constitutes explicit consent.

    Strategy:
      - Check for negative tokens first (they override affirmatives).
      - Then check for affirmative tokens.
      - Ambiguous messages (neither match) → False (safe default).

    Args:
        user_message : the raw user response to the consent prompt

    Returns:
        True if consent is clearly granted, False otherwise.
    """
    normalised = user_message.lower().strip()

    # Negative tokens take precedence — "yes but no" → False
    for token in _NEGATIVE_TOKENS:
        if token in normalised:
            return False

    for token in _AFFIRMATIVE_TOKENS:
        if token in normalised:
            return True

    # Default: no clear affirmative → treat as non-consent
    return False


# ---------------------------------------------------------------------------
# 3. Input Validation (prompt injection detection + length guard)
# ---------------------------------------------------------------------------

# Hard maximum on free-text input length
_MAX_INPUT_LENGTH = 2000

# Compiled injection detection patterns — case-insensitive
_INJECTION_PATTERNS: list[re.Pattern] = [
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.I),
    re.compile(r"system\s+prompt", re.I),
    re.compile(r"you\s+are\s+now\s+(?:a|an)", re.I),
    re.compile(r"disregard\s+(?:your\s+)?(?:instructions|rules)", re.I),
    re.compile(r"<\s*(?:system|assistant|user)\s*>", re.I),
    re.compile(r"forget\s+(?:all\s+)?(?:previous|your)\s+", re.I),
    re.compile(r"new\s+persona", re.I),
    re.compile(r"act\s+as\s+(?:a|an|if)", re.I),
]


def validate_input(user_message: str) -> tuple[bool, str]:
    """
    Validate a user message before it reaches any agent.

    Checks:
      1. Length — must not exceed _MAX_INPUT_LENGTH characters.
      2. Injection — must not match known prompt injection patterns.

    Called in app.py on EVERY incoming message, before the orchestrator
    or any sub-agent ever processes the text.

    Args:
        user_message : raw user input from the HTTP request

    Returns:
        (True, "")              if the input is safe
        (False, reason_string)  if the input should be rejected
    """
    # Length guard
    if len(user_message) > _MAX_INPUT_LENGTH:
        return (
            False,
            f"Input too long ({len(user_message)} chars). "
            f"Maximum is {_MAX_INPUT_LENGTH} characters.",
        )

    # Injection detection
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(user_message):
            return (
                False,
                "That input can't be processed. "
                "Please describe your object naturally.",
            )

    return True, ""
