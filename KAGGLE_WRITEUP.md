# Kaggle Capstone Submission Writeup: GriefBot

**Submission Track:** Concierge Agents  
**Project Name:** GriefBot — A Multi-Agent Ritual for Letting Go of Objects  
**Authors:** Shruti

---

## 1. Executive Summary & Problem Statement

In modern society, consumer culture has made acquiring physical objects frictionless, but our emotional infrastructure has not kept pace. We accumulate and cling to possessions — a childhood toy, an old car, a wardrobe that no longer represents who we are, or a letter from a lost relative — not because they retain functional value, but because letting them go feels like erasing a memory, a relationship, or a past version of ourselves.

Currently, there is no ritual for this. People either store objects indefinitely (cluttering physical and mental space), throw them away with guilt, or list them online with a sterile two-line description, bypassing the necessary emotional closure.

**GriefBot** solves this by establishing a conversational "letting go" ritual. By walking users through a structured reflective conversation, GriefBot helps users articulate the emotional meaning of their objects, writes a personalized memory letter addressed directly to the item, and then routes the item to a concrete real-world outcome: emailing the letter, drafting a marketplace listing, or identifying local charities for donation.

---

## 2. Why an Agentic Approach?

A simple chatbot or form-based application cannot solve this problem. Helping someone process attachment requires:
1. **Empathetic Pacing:** The system must listen, detect nuance, and choose when to ask gentle follow-ups versus when to summarize.
2. **State and Context Management:** The conversation follows a distinct, multi-step psychological sequence (greeting, story elicitation, reflection, consent, creative writing, action routing, and closure).
3. **Task Specialization:** Empathetic elicitation, creative letter generation, and external tool integration represent distinct cognitive tasks. Forcing a single large language model (LLM) prompt to handle all these components simultaneously degrades output quality, increases prompt injection risks, and makes external API integration brittle.

By designing GriefBot as a **multi-agent system**, we decouple emotional counseling from structured metadata extraction, creative writing, and real-world execution.

---

## 3. Architecture & Key Concepts

GriefBot's architecture is built around three core concepts from the course: a multi-agent delegation pattern, a custom ADK Agent Skill, and a strict local security/consent layer.

```
                  ┌──────────────────────────────────────────────────────┐
                  │                   GriefBot System                    │
                  │                                                      │
                  │  User ──► Orchestrator Agent (ADK)                   │
                  │               │                                      │
                  │   ┌───────────┼───────────────┐                      │
                  │   ▼           ▼               ▼                      │
                  │ Storyteller  Memory Writer  Action Router            │
                  │  (elicit)   (generate)      (route)                  │
                  │                                                      │
                  │  ─── Security Layer ─── (PII redaction + consent) ── │
                  │                                                      │
                  │  ADK Skill    [Gmail MCP | eBay MCP | Charity MCP]   │
                  │  (ritual)                                            │
                  └──────────────────────────────────────────────────────┘
```

### Concept 1: Multi-Agent System (ADK)
GriefBot orchestrates four specialized agent nodes:
* **`GriefBotOrchestrator`**: The session owner and central coordinator. It maintains the in-memory state, sequences the user's progress, and handles state transitions.
* **`StorytellerAgent`**: A dedicated elicitation agent that converses with the user using `gemini-2.5-flash` to extract three key details: the object's identity, its emotional meaning, and why the user is ready to let go. It outputs clean JSON for the orchestrator.
* **`MemoryWriterAgent`**: A creative copywriter agent. Once metadata is extracted, it processes the emotional context to draft a 150–250 word first-person letter addressed directly to the object (e.g., *"Dear red bicycle..."*).
* **`ActionRouterAgent`**: A dispatcher agent responsible for translating the user's final decision (email the letter, sell, donate, or release) into tool calls.

### Concept 2: Composed ADK Agent Skill (`RitualFlowSkill`)
To maintain clean separation of concerns, the core state-sequencing rules are encapsulated in `RitualFlowSkill`. This custom Agent Skill manages:
* Transition gates (e.g., ensuring progress is blocked at the `consent_gate` until explicit validation occurs).
* Real-time progress calculations (0.0 to 1.0) bound to the REST API to feed progress bars in user interfaces.
* Policy gates that block the Orchestrator from invoking any MCP tools unless user consent has been verified.

### Concept 3: Strict Security & Privacy Layer
Handling highly emotional, personal memories requires premium data safety:
1. **Prompt Injection Guard (`validate_input`)**: Inspects every incoming message for adversarial patterns or system-prompt override attempts before passing them to sub-agents.
2. **PII Redaction (`redact_pii`)**: Automatically scans object profiles using pattern-matching regex. It redacts names, emails, addresses, and phone numbers (e.g., replacing them with `[EMAIL]`, `[NAME]`) before data is sent to external API integrations or LLM letter generation.
3. **Consent Gate (`validate_consent`)**: A security barrier. If a user inputs an ambiguous or negative response at the consent screen, the system immediately routes to `closure` and wipes the session.
4. **Ephemerality**: All session data is stored in memory (`_sessions` cache) and completely deleted the moment the session completes or aborts.

---

## 4. The Build & Technologies Used

* **Language & SDK**: Python 3.12+ powered by the modern, official **Google GenAI SDK (`google-genai`)** utilizing `gemini-2.5-flash` for all conversational, structured JSON generation, and text-generation tasks.
* **Backend Framework**: **FastAPI** with `Lifespan` context management to ensure secure environment validation.
* **Model Configuration**:
  * Storyteller: Configured with `response_mime_type="application/json"` to enforce structured schema parsing.
  * Memory Writer: System instructions set to write exclusively in the first person, ensuring emotional alignment.
* **Testing Suite**: Built using **pytest** and **anyio** to run asynchronous tests. It mocks all remote API endpoints, permitting offline code testing and continuous integration checks.
* **Deployability**: Containerized using **Dockerfile** and ready for instant deployment to serverless nodes like **Google Cloud Run**.

---

## 5. Conclusion & Value Proposition

GriefBot showcases how multi-agent frameworks can be applied to deeply human, qualitative problems. By decomposing the emotional ritual into discrete steps, utilizing a custom ADK Skill for flow management, and locking down data privacy with a dedicated security layer, GriefBot provides a safe, empathetic space for users to let go of the past and make room for the future.
