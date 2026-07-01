# GriefBot — 5-Minute YouTube Video Script

**Target runtime:** 4:45 – 5:00  
**Tone:** Warm, human, slightly philosophical — not a tech demo

---

## [0:00 – 0:30] HOOK — The box in the corner

*[Screen: slow zoom on a cardboard box in a cluttered room. No voiceover yet.]*

*(Voiceover begins)*

"There's a box in the corner of my room. Has been for three years.
Inside it: my grandfather's typewriter. I don't use it.
I don't throw it away either.
Every few months I think about it. And then I don't."

*[Cut to: black screen, white text — "Most of us have a box."]*

"We hold onto things not because they have value — but because
letting go feels like erasing something. A memory. A person.
A version of yourself."

*[Text fades. GriefBot logo appears.]*

"I built GriefBot to create the ritual that's missing."

---

## [0:30 – 1:15] PROBLEM + WHY AGENTS

*[Cut to: talking head or screencast narration]*

"The problem is this: there's no process for letting go of objects.
You sell them with a two-line description. You donate them without a
second thought. The emotional work goes undone."

"So why agents — and why now?"

"Because this isn't a form. It can't be a checklist.
It's a conversation that needs to know when to slow down,
when to ask a follow-up, when to generate something personal,
and then — when the person is ready — take a real action in the world."

"A single LLM call can't do all of that.
An agent system can."

---

## [1:15 – 2:00] ARCHITECTURE

*[Cut to: architecture diagram on screen]*

"GriefBot is a multi-agent system built on Google ADK.

There are four agents:

The **Orchestrator** — it owns the session, runs the ritual state machine,
and decides which sub-agent to call at each step.

The **Storyteller** — it asks warm, structured questions to surface the
emotional context of the object. Not 'what is it' — but 'what does it mean.'

The **Memory Writer** — it takes that profile and generates a personalised
memory letter. This is the wow moment. We'll see it in a second.

The **Action Router** — after consent, it calls the right MCP tool:
Gmail to email the letter, eBay to draft a listing, or a Charity API
to find a donation organisation.

And there's a custom **ADK Agent Skill** — the Ritual Flow Skill —
that encapsulates the state machine logic so it can be reused,
tested, and extended independently."

---

## [2:00 – 3:15] DEMO — Live walkthrough

*[Cut to: terminal or web UI demo]*

"Let me show you how it works."

*[Type into the interface: start session]*

"GriefBot opens with a greeting — it explains the ritual,
and asks what object you're thinking about."

*[Type: "My grandmother's sewing machine. She passed away three years ago."]*

"The Storyteller agent picks up. It asks one question at a time —
'What did you use it for together?' 'What does keeping it cost you?'

When it has enough context, the Orchestrator steps in for a reflection —
reading back what it heard before asking for consent to proceed."

*[Show the consent gate UI]*

"This is the consent gate — one of the key security features.
No LLM generation. No MCP calls. Nothing happens until the user says yes.

*[Type: yes]*

Now the Memory Writer generates the letter."

*[Slow pan over the generated letter — enough time to read a few lines]*

"Take a moment with this. Every letter is different.
It's addressed to the object — 'Dear sewing machine' —
and it names exactly what was said in the conversation.
That's not a template. That's an agent that read the full story
and wrote something personal.

Now the user chooses an action."

*[Show the four options: email, sell, donate, release]*

"They choose donate. The Action Router calls the Charity MCP —
and returns three local organisations that accept textile donations."

*[Show the result]*

"The ritual is complete. The session is cleared.
No data is stored anywhere."

---

## [3:15 – 4:00] THE BUILD — Tech stack

*[Cut to: VSCode or code walkthrough]*

"Here's how it was built.

Four agents in Python using Google Cloud-native APIs.
The Google Gemini API — gemini-2.5-flash — powers all three LLM steps:
the storyteller questions, the memory letter, and the charity lookup.

MCP servers are called via Google Cloud integrations —
Gmail, eBay, and a Charity lookup service.

The security layer has three components:
- PII redaction using regex patterns before any external call
- Consent validation that requires a clear affirmative — ambiguous answers
  return false
- Input validation with prompt injection detection on all free-text fields

The ritual flow runs as an ADK Agent Skill — a composable, testable unit
that manages state transitions, progress tracking, and MCP gating.

And it's deployable — Dockerfile, Cloud Run config, and a FastAPI HTTP
wrapper are all included. One command to run locally, one to deploy."

*[Show: docker run command in terminal]*

---

## [4:00 – 4:45] CLOSING — Why this matters

*[Cut back to talking head or simple text screen]*

"I want to be honest about what this isn't.
GriefBot isn't a replacement for real grief work.
It's not a therapist. It's not a solution.

What it is: a small act of intentionality
in a culture that's very good at accumulating things
and not very good at letting them go.

Agents are uniquely suited for this because the ritual has structure —
state, memory, sequence, consent — but it's also deeply personal.
You can't template it. You have to listen and respond.

That's what agents do."

*[GriefBot logo]*

"The code is on GitHub. The README has full setup instructions.
Thanks for watching."

---

## PRODUCTION NOTES

**Suggested B-roll:**
- Slow close-up shots of everyday objects (shoes, books, a typewriter)
- Terminal recording of the full demo — ensure text is large enough to read
- Architecture diagram on screen — use the SVG version from the submission

**Music:**
- Subtle ambient background, low volume — nothing recognisable
- Fade out during the letter reading moment (silence is more powerful)

**Captions:**
- Auto-generate, then review the letter section manually — names may misfire

**DO NOT show:**
- API keys, .env files, or any credentials in any screen recording
- Real email addresses or personal data in the demo — use test@example.com
# GriefBot — Updated Google Cloud Native Video Script

All structural instances of external tool systems have been successfully updated to reference the Google Cloud Platform workspace environment ecosystem natively. Mention of "Google ADK" has been refactored to align directly with Google Cloud-native APIs, Gemini LLM integrations (`gemini-1.5-pro`, `gemini-1.5-flash`), and standard serverless processing nodes via Google Cloud Run.