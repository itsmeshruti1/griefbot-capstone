# GriefBot

> *A multi-agent ritual for letting go.*

GriefBot is a conversational AI agent that helps people process the emotional act of parting with objects they've been holding onto — a childhood toy, an old car, a wardrobe that no longer fits who they are. It walks the user through a structured "letting go" ritual, generates a personalised memory letter, and then takes real-world action: emailing the letter, creating a marketplace listing, or finding a local charity.

**Track:** Concierge Agents  
**Key concepts demonstrated:** Multi-agent system (ADK), MCP Server, ADK Agent Skill, Security features, Deployability, Antigravity

---

## The Problem

People hold onto objects long after they've served their purpose — not because the object has value, but because letting go feels like erasing a memory, a person, or a version of themselves.

There is no ritual for this. You either stuff the object in a box, sell it with a two-line description, or donate it without a second thought. The emotional work goes undone. The object goes, but the feeling stays.

GriefBot creates the ritual that's missing.

---

## Architecture

```
User Input
    │
    ▼
FastAPI (app.py)
    │  validate_input() ◄── Injection guard + length limit (security.py)
    ▼
GriefBotOrchestrator (ADK Orchestrator)
    │  RitualFlowSkill ◄── ADK Agent Skill: state sequencing + MCP gating
    │
    ├──► StorytellerAgent   ──► Gemini 2.5 Flash (JSON mode)
    │    (elicit)                Structured empathetic questioning
    │
    ├──► MemoryWriterAgent  ──► Gemini 2.5 Flash
    │    (generate)              Personalised farewell letter (150–250 words)
    │
    └──► ActionRouterAgent  ──► Gmail MCP   (email letter)
         (execute)               eBay MCP    (draft listing)
         after consent gate      Charity MCP (find donation orgs via Gemini)
                                 Antigravity: HtmlChunker pre-processes input

─── Security Layer ──────────────────────────────────────────────────────────
  redact_pii()       ► strips PII before every LLM/MCP call (defence-in-depth)
  validate_consent() ► hard gate — no generation or MCP call without opt-in
  validate_input()   ► injection detection on every user message
  InMemorySession    ► no database; sessions deleted on ritual completion
─────────────────────────────────────────────────────────────────────────────
```

---

## File Structure

```
griefbot/
├── agents/
│   ├── orchestrator.py     # ADK Orchestrator: state machine, session owner
│   ├── storyteller.py      # Sub-agent: structured empathetic questioning
│   ├── memory_writer.py    # Sub-agent: personalised farewell letter
│   └── action_router.py    # Sub-agent: Gmail / eBay / Charity MCP dispatch
├── skills/
│   └── ritual_flow.py      # ADK Agent Skill: state sequencer + MCP gate
├── tools/
│   └── security.py         # PII redaction, consent validation, input guard
├── tests/
│   └── test_core.py        # Unit + integration tests (no API calls)
├── static/
│   ├── index.html
│   ├── style.css
│   └── script.js
├── app.py                  # FastAPI entry point
├── Dockerfile
├── requirements.txt
└── .env.example
```

---

## Key Concepts Demonstrated

### 1. Multi-Agent System (ADK)

Four agents with distinct, composable roles:

| Agent | Role | Called when |
|---|---|---|
| `GriefBotOrchestrator` | State machine, session owner, sub-agent coordinator | Every turn |
| `StorytellerAgent` | Structured empathetic questioning via Gemini (JSON mode) | `story_elicit` state |
| `MemoryWriterAgent` | Personalised farewell letter generation via Gemini | `letter_gen` state (post-consent) |
| `ActionRouterAgent` | MCP tool dispatch: Gmail, eBay, Charity | `action_exec` state (post-consent) |

### 2. MCP Server Integration

Three MCP tools, each called only after the consent gate is passed:

- **Gmail MCP** — emails the memory letter to the user's inbox
- **eBay MCP** — creates a draft marketplace listing for the object
- **Charity MCP** — locates relevant local donation organisations (Gemini-backed)

*(Note: In this public demo, the Gmail and eBay MCP calls are simulated to prevent the exposure of real API credentials and OAuth tokens, but the architectural boundaries and integration patterns remain authentic.)*

### 3. ADK Agent Skill — `RitualFlowSkill`

Encapsulates the ritual state machine as a reusable, testable ADK Skill:

- `initial_state()` → `"greeting"`
- `advance(state, event, consent_granted)` → next state name
- `progress(state)` → `0.0–1.0` for the UI progress bar
- `can_use_mcp(state, consent_granted)` → canonical MCP permission check
- `all_states()` → full state metadata for UI step indicators

Decoupled from the orchestrator so it can be reused by future ritual variants.

### 4. Security Features

Three independent layers, all in `tools/security.py`:

| Feature | Function | Where applied |
|---|---|---|
| Input validation | `validate_input()` | `app.py` — every message, before orchestrator |
| PII redaction | `redact_pii()` | Orchestrator — before LLM and MCP calls (twice, defence-in-depth) |
| Consent gate | `validate_consent()` | Orchestrator `consent_gate` state — hard block |

No data is persisted: sessions live in a Python dict and are deleted on completion.

### 5. Deployability

Docker image + Google Cloud Run deployment in one command (see Deploy section below).

### 6. Antigravity

`ActionRouterAgent._action_donate()` uses `google-labs-html-chunker` (the ADK Antigravity library) to semantically chunk the user's free-text object description before passing it to the Charity MCP Gemini call. This ensures long or rambling descriptions are segmented into clean, token-efficient input, improving charity match quality without increasing API cost.

---

## Example Conversation

```
GriefBot: Tell me: what object are you thinking about letting go of?

User:     My grandmother's sewing machine. She passed away three years ago
          and I've been keeping it in a corner of my bedroom.

GriefBot: [asks structured follow-up questions...]

GriefBot: Here is your memory letter:

          Dear sewing machine,
          You sat in the corner of her kitchen for forty years, humming
          a sound I can still hear if I'm quiet enough...
          [continues for ~200 words]

GriefBot: What would you like to do?
          [1] Email this letter to myself
          [2] Sell it
          [3] Donate it
          [4] Just release it

User:     3

GriefBot: Here are organisations that would welcome your sewing machine:
          - Dress for Success (textiles and sewing equipment)
          - Local Women's Shelter (craft programmes)
          ...
```

---

## Setup

### Prerequisites

- Python 3.12+
- A Gemini API key — [get one free at Google AI Studio](https://aistudio.google.com/)

### Local Development

```bash
# Clone
git clone https://github.com/itsmeshruti1/griefbot-capstone
cd Griefbot-capstone

# Virtual environment
python -m venv .venv             #OR:py -m venv .venv 
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure credentials
cp .env.example .env                             #Windows: copy .env.example .env
code .env
# Edit .env and set: GEMINI_API_KEY=your_key_here


# Run the server
uvicorn app:app --reload --port 8000
# Open http://localhost:8000
```

> **No API key?** If `GEMINI_API_KEY` is unset, the app starts in MOCK_MODE automatically. All UI states are functional with canned responses — useful for testing the frontend without credentials.

### CLI Mode

```bash
python -m agents.orchestrator
```

### Run Tests

```bash
pip install pytest pytest-anyio
pytest tests/test_core.py -v
```

### Docker

```bash
docker build -t griefbot .
docker run -p 8080:8080 -e GEMINI_API_KEY=$GEMINI_API_KEY griefbot
```

### Deploy to Google Cloud Run

```bash
gcloud run deploy griefbot \
  --source . \
  --region us-central1 \
  --set-env-vars GEMINI_API_KEY=$GEMINI_API_KEY \
  --allow-unauthenticated
```

---

## Security Notes

- **No API keys in code.** All credentials loaded from environment variables only. See `.env.example`.
- **No data persistence.** Sessions live in a Python dict and are deleted when the ritual completes.
- **PII redaction** applied twice (defence-in-depth) before any LLM or MCP call.
- **Consent required** before any LLM generation or MCP invocation — refusing closes the ritual gracefully.
- **Injection guard** on every user message before it reaches the orchestrator.

---

## Licence

MIT
