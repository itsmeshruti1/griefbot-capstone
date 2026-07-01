"""
GriefBot Web API — FastAPI Entry Point
========================================
Serves the GriefBot REST API and static web frontend.

Responsibilities:
  1. Lifespan management — configure Gemini credentials, clear sessions on shutdown
  2. In-memory session store — zero persistence, sessions deleted on completion
  3. Input validation — every message passes through validate_input() before
     reaching the orchestrator (prompt injection guard + length limit)
  4. Request routing — POST /chat delegates to GriefBotOrchestrator
  5. Progress reporting — ritual_skill.progress() surfaces 0.0–1.0 for the UI bar
  6. Static file serving — mounts static/ as the root so the web UI loads at /

Security features demonstrated:
  - validate_input()   : injection detection + length guard (tools/security.py)
  - redact_pii()       : applied inside orchestrator before LLM/MCP calls
  - validate_consent() : hard gate inside orchestrator before any generation
  - No persistence     : _sessions dict cleared per-completion and on shutdown
  - Credentials        : loaded from environment only, never hardcoded

Key concepts demonstrated (ADK course):
  - Multi-agent system : GriefBotOrchestrator → [Storyteller, MemoryWriter, ActionRouter]
  - ADK Agent Skill   : RitualFlowSkill (progress, state sequencing, MCP gating)
  - MCP Server        : Gmail, eBay, Charity tools in ActionRouterAgent
  - Deployability     : Dockerfile + Cloud Run deploy command in README
  - Antigravity       : google-labs-html-chunker in ActionRouterAgent._action_donate()
  - Security          : three layers detailed above
"""

import os
import uuid
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from tools.security import validate_input
from agents.orchestrator import GriefBotOrchestrator

# Load .env file if present (no-op in production where env vars are injected)
load_dotenv()

# ---------------------------------------------------------------------------
# In-memory session store
# ---------------------------------------------------------------------------
# Sessions are keyed by UUID and stored only in this dict.
# They are deleted when the ritual completes (is_complete=True) and the entire
# dict is cleared on application shutdown (see lifespan context manager).
_sessions: dict[str, dict] = {}

# Single orchestrator instance shared across all sessions.
# GriefBotOrchestrator is stateless between sessions — all state lives in
# the session dict, not on the orchestrator itself.
_orchestrator = GriefBotOrchestrator()


# ---------------------------------------------------------------------------
# Application lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup: detect credentials and set MOCK_MODE accordingly.
    Shutdown: clear the in-memory session store.

    MOCK_MODE=True  → all Gemini and MCP calls are bypassed with canned
                       responses, so the UI can be tested without credentials.
    MOCK_MODE=False → real Gemini calls and MCP tool dispatches are made.
    """
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")

    if not api_key or any(kw in api_key.lower() for kw in ("dummy", "mock", "test")):
        print("[GriefBot] No valid API key found — starting in MOCK_MODE.")
        print("[GriefBot] Set GEMINI_API_KEY in .env to enable real Gemini calls.")
        os.environ["MOCK_MODE"] = "True"
        os.environ["GEMINI_API_KEY"] = "mock_key"
    else:
        print("[GriefBot] API key found — starting in REAL MODE.")
        os.environ["MOCK_MODE"] = "False"
        os.environ["GEMINI_API_KEY"] = api_key

    yield

    # Shutdown: clear all session data from memory
    _sessions.clear()
    print("[GriefBot] Session store cleared. Shutdown complete.")


# ---------------------------------------------------------------------------
# FastAPI application
# ---------------------------------------------------------------------------

app = FastAPI(
    title="GriefBot",
    description=(
        "A multi-agent ritual for letting go of objects. "
        "Built with Google ADK, Gemini, and MCP tools."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — allow the static frontend (served at /) to call /chat
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    """Incoming chat message from the client."""

    message: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="The user's message text.",
    )
    session_id: str | None = Field(
        default=None,
        description=(
            "UUID of an existing session. "
            "Omit to start a new session."
        ),
    )


class ChatResponse(BaseModel):
    """GriefBot's reply, with ritual metadata for the UI."""

    reply: str = Field(..., description="The agent's response text.")
    session_id: str = Field(..., description="Session UUID — persist this client-side.")
    ritual_state: str = Field(..., description="Current ritual state name.")
    progress: float = Field(..., description="Ritual progress (0.0 – 1.0).")
    is_complete: bool = Field(..., description="True when the ritual has ended.")


class HealthResponse(BaseModel):
    """Simple liveness check for Cloud Run / load balancers."""
    status: str
    mode: str


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------

@app.get("/health", response_model=HealthResponse, tags=["meta"])
async def health():
    """
    Liveness endpoint.
    Returns 200 with the current operating mode (MOCK or REAL).
    Used by Cloud Run health checks and the Docker HEALTHCHECK instruction.
    """
    mode = "MOCK" if os.getenv("MOCK_MODE") == "True" else "REAL"
    return HealthResponse(status="ok", mode=mode)


@app.get("/ritual/states", tags=["meta"])
async def get_ritual_states():
    """
    Return the full ordered list of ritual states with metadata.
    Useful for building step-indicator UI components and for judges
    inspecting the ADK Agent Skill structure.
    """
    return {"states": _orchestrator.ritual_skill.all_states()}


@app.post("/chat", response_model=ChatResponse, tags=["ritual"])
async def chat(req: ChatRequest):
    """
    Main conversation endpoint.

    Flow:
      1. Retrieve or create the session.
      2. Run validate_input() — blocks injections and oversized payloads.
      3. Delegate to GriefBotOrchestrator.run().
      4. Read updated state and progress from the session.
      5. Delete the session from memory if the ritual is complete.
      6. Return ChatResponse to the client.
    """
    # Step 1: retrieve or create session
    session_id = req.session_id or str(uuid.uuid4())
    if session_id not in _sessions:
        _sessions[session_id] = _orchestrator.create_session()

    session = _sessions[session_id]

    # Step 2: input security validation (injection guard + length limit)
    is_valid, reason = validate_input(req.message)
    if not is_valid:
        # Return 400 with the reason — client should display this to the user
        raise HTTPException(status_code=400, detail=reason)

    # Step 3: delegate to the orchestrator (sub-agents, state machine)
    reply = await _orchestrator.run(session, req.message)

    # Step 4: read updated ritual state and compute UI progress
    current_state = session.get("ritual_state", "closure")
    is_complete = session.get("completed", False)
    progress = round(_orchestrator.ritual_skill.progress(current_state), 2)

    # Step 5: clean up completed sessions — no data lingers after closure
    if is_complete and session_id in _sessions:
        del _sessions[session_id]

    # Step 6: return structured response
    return ChatResponse(
        reply=reply,
        session_id=session_id,
        ritual_state=current_state,
        progress=progress,
        is_complete=is_complete,
    )


# ---------------------------------------------------------------------------
# Static frontend
# ---------------------------------------------------------------------------

# Mount AFTER API routes so /chat and /health take precedence
app.mount("/", StaticFiles(directory="static", html=True), name="static")
