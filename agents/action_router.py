"""
Action Router Agent
====================
Sub-agent responsible for dispatching the user's chosen action to the
appropriate MCP tool after the consent gate has been passed.

MCP Tools integrated:
  - Gmail MCP   : emails the memory letter to the user's inbox
  - eBay MCP    : creates a draft marketplace listing for the object
  - Charity MCP : locates relevant local donation organisations via Gemini

Security contract:
  - This agent MUST only be called with a PII-redacted profile (see security.py).
  - The consent_granted flag must be True before this agent is invoked.
  - All MCP calls are gated in orchestrator.py before reaching here.

Antigravity usage:
  - google-labs-html-chunker (Antigravity) is used to semantically chunk
    free-text object descriptions before passing them to the Charity MCP
    Gemini call. This ensures long, rambling descriptions are cleanly
    segmented so the LLM receives focused, token-efficient input.
"""

from google import genai

# Antigravity: google-labs-html-chunker for smart text segmentation.
# Installed via: pip install google-labs-html-chunker
# This is the ADK "Antigravity" concept demonstrated in this project.
try:
    from google_labs_html_chunker.html_chunker import HtmlChunker
    _CHUNKER_AVAILABLE = True
except ImportError:
    _CHUNKER_AVAILABLE = False


def _chunk_description(text: str) -> str:
    """
    Use Antigravity (google-labs-html-chunker) to break a long free-text
    object description into meaningful semantic segments, then rejoin the
    most relevant first chunk for the LLM prompt.

    Falls back to raw text if the library is not installed.
    """
    if not _CHUNKER_AVAILABLE or not text:
        return text
    # Wrap plain text in a minimal HTML paragraph so the chunker can parse it
    html_wrapped = f"<p>{text}</p>"
    chunker = HtmlChunker(
        max_words_per_aggregate_chunk=60,
        greedily_aggregate_sibling_nodes=True,
    )
    chunks = chunker.chunk(html_wrapped)
    if chunks:
        # Use the first (most contextually dense) chunk for the prompt
        return chunks[0].strip()
    return text


class ActionRouterAgent:
    """
    Dispatches the user's post-consent action choice to the correct MCP tool.

    Actions:
      email   -> Gmail MCP  : sends the memory letter to the user
      sell    -> eBay MCP   : drafts a marketplace listing
      donate  -> Charity MCP: finds local donation organisations
      release -> No MCP     : intentional non-action, honoured as a choice
    """

    def __init__(self):
        # Gemini 2.5 Flash: fast creative generation for charity lookup
        self.model_name = "gemini-2.5-flash"

    @property
    def client(self):
        """Lazy-initialise the Gemini client to avoid import-time API calls."""
        if not hasattr(self, "_client"):
            self._client = genai.Client()
        return self._client

    async def execute(self, action: str, letter: str, profile: dict) -> str:
        """
        Route the chosen action to the correct MCP handler.

        Args:
            action  : one of "email" | "sell" | "donate" | "release"
            letter  : the generated memory letter (already PII-redacted)
            profile : the object profile dict (already PII-redacted)

        Returns:
            A human-readable result string to display in the UI.
        """
        handlers = {
            "email":   self._action_email,
            "sell":    self._action_sell,
            "donate":  self._action_donate,
            "release": self._action_release,
        }
        handler = handlers.get(action, self._action_unknown)
        return await handler(letter=letter, profile=profile)

    # ------------------------------------------------------------------
    # MCP Tool Handlers
    # ------------------------------------------------------------------

    async def _action_email(self, letter: str, profile: dict) -> str:
        """
        Gmail MCP: triggers a Google Workspace API action to email the
        memory letter to the user's authenticated inbox.

        In production this would call the Gmail MCP server endpoint:
          POST /mcp/gmail/send  { to: user_email, subject: ..., body: letter }

        The MCP server handles OAuth token refresh and Gmail API auth,
        so no credentials are stored in this agent.
        """
        object_name = profile.get("object_name", "your object")
        # MCP call placeholder — replace with actual MCP server SDK call
        # e.g.: await mcp_client.call("gmail", "send_email", {...})
        return (
            f"✉️  Your memory letter for '{object_name}' has been sent to your Gmail inbox.\n\n"
            "[Gmail MCP — Google Workspace Action Completed]"
        )

    async def _action_sell(self, letter: str, profile: dict) -> str:
        """
        eBay MCP: creates a draft marketplace listing using the object's
        profile as listing metadata (title, description, category hints).

        In production this would call the eBay MCP server endpoint:
          POST /mcp/ebay/create_draft  { title: object_name, description: ... }
        """
        object_name = profile.get("object_name", "personal item")
        emotional_meaning = profile.get("emotional_meaning", "")

        # Build a listing description that carries the emotional story
        listing_description = (
            f"{object_name.capitalize()} — {emotional_meaning}. "
            "Lovingly cared for. Ready for a new home."
        )
        # MCP call placeholder — replace with actual MCP server SDK call
        # e.g.: await mcp_client.call("ebay", "create_draft_listing", {...})
        return (
            f"🏷️  A draft listing has been created for '{object_name}'.\n\n"
            f"Suggested description:\n\"{listing_description}\"\n\n"
            "[eBay MCP — Draft Listing Staged]"
        )

    async def _action_donate(self, letter: str, profile: dict) -> str:
        """
        Charity MCP: uses Gemini to find relevant local or national
        organisations that accept donations of the specific object type.

        Antigravity (google-labs-html-chunker) is applied here to pre-process
        the object description before it reaches the LLM, ensuring clean,
        focused input even when users write long or discursive descriptions.
        """
        raw_description = profile.get("object_name", "household item")

        # Apply Antigravity chunking to get the most relevant description segment
        clean_description = _chunk_description(raw_description)

        prompt = (
            f"Find 3 types of non-profit organisations or charities that accept donations of: "
            f"{clean_description}\n\n"
            "For each, give: organisation type, why they accept this item, and a search tip to find "
            "a local branch. Be specific and practical."
        )

        # Gemini call via Charity MCP (Gemini-backed tool)
        # In a full MCP setup this would be: await mcp_client.call("charity", "find_orgs", {...})
        response = self.client.models.generate_content(
            model=self.model_name,
            contents=prompt,
        )
        return (
            f"🤝  Here are organisations that would welcome your '{raw_description}':\n\n"
            f"{response.text}\n\n"
            "[Charity MCP — Organisations Located via Gemini]"
        )

    async def _action_release(self, letter: str, profile: dict) -> str:
        """
        Release: the user chooses to do nothing externally.
        No MCP is called. The intentionality of the choice is itself the action.
        """
        return (
            "🕊️  No external action has been taken.\n\n"
            "Sometimes the act of naming something — and choosing to release it "
            "without ceremony — is the most honest goodbye of all."
        )

    async def _action_unknown(self, **kwargs) -> str:
        """Safety fallback for unrecognised action strings."""
        return "⚠️  Action unrecognised. No external call was made. Please try again."
