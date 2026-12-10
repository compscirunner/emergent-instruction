# Emergent Instruction

**Open-source, self-hosted software for group learning led by people and supported by AI.** Everyone thinks on their own first. Each person then explores their own reasoning with an AI tutor that asks questions and never hands over answers. The group finishes by discussing slides built from what people actually wrote.

![One inquiry cycle: think alone, map the room, explore with a tutor, revise, discuss together](docs/images/inquiry-cycle.svg)

> **Status:** working software, not yet used with a real class. A full inquiry round runs end to end in the three browser views, either with a built-in offline helper (no keys needed) or with any OpenAI-compatible model, including local ones. The first pilot planned is a free adult robotics course at a public library; the software itself works for any subject. See [what's built and what's next](#roadmap).

---

## Contents

1. [The idea](#the-idea)
2. [Principles](#principles)
3. [Three screens](#three-screens)
4. [A round, step by step](#a-round-step-by-step)
5. [Inside the round](#inside-the-round)
6. [Privacy and consent](#privacy-and-consent)
7. [How it's built](#how-its-built)
8. [Lessons](#lessons)
9. [The virtual classroom](#the-virtual-classroom)
10. [Roadmap](#roadmap)
11. [Quick start](#quick-start)
12. [Using a real model](#using-a-real-model)
13. [Development](#development)

---

## The idea

Most classroom AI tools either replace the teacher (a chatbot that knows the answer) or replace the thinking (a tool that writes it for you). Emergent Instruction tries to do neither.

**The facilitator leads the investigation, not the answer key.** They pose a problem, ask sharp questions and run the discussion. The software handles the parts one person can't do for a whole room at once:

- **A private tutor for everyone, at the same time.** Once someone has committed to their own answer, an AI asks them questions about *their* reasoning: what they assumed, what would test it, where it breaks. It gives more help only when they ask for it or are clearly stuck.
- **A map of the room's thinking.** The AI can check the anonymous answers against the lesson's key ideas and show the room which ideas are already there, without grading anyone.
- **Discussion slides built from real answers.** While people revise, the AI picks contrasting answers, a useful mistake, or one answer worth building on. It turns them into slides with exact anonymous quotes, only from people who agreed to be quoted.

What people think shapes what gets discussed next. That's the "emergent" part: the facilitator prepares the objectives and the ground to cover, not a fixed slide deck.

**Who it's for:** a single expert running a workshop, a group with members who know different subtopics, or a study circle where people take turns facilitating a subject none of them knows yet. Rotating facilitators is planned; see the [roadmap](#roadmap).

> *Participants need not agree on what is true; they need to agree on how to investigate claims, evaluate evidence, respect one another and remain willing to revise their understanding.* (the project's founding principle, from [CR-004](docs/emergent-instruction-cr-004.md))

## Principles

| | Principle | What it means in the software |
|---|---|---|
| 🧠 | **Humans first** | The AI tutor can't be reached until you've answered or passed. Nobody sees anyone else's answer while they're thinking. |
| 🤖 | **AI second, never a ghostwriter** | The tutor asks one question at a time and never writes your answer. Your revision is a separate field you write yourself, and your first answer is never overwritten. |
| 👥 | **Humans together** | Discussion runs on real, anonymous, consented answers. During discussion the AI goes quiet ("screens down") and people talk. |
| 🎯 | **Minimal facilitator attention** | Two required clicks per cycle: **Launch** and **Start discussion**. There are no chats to monitor and no dashboard to babysit. |
| ❓ | **Honest uncertainty** | "I'm unsure", "I need more information", "the question is unclear" and "I challenge the question" are all valid responses, and none is scored as wrong. |
| 🛡️ | **Privacy by default** | Aliases only, no accounts, three separate consents, small groups merged in public totals, data deleted after 7 days. |
| 🔌 | **The class never waits on the AI** | Every AI step has a timeout and a fallback that needs no AI. The software also runs with AI turned off. |
| 🔓 | **Free and self-hosted** | MIT licence. The facilitator supplies the model key (bring your own key), or no key at all with a local model. Participants never need an account. |

## Three screens

![Presenter, participant and projection views, and what each one can and can't see](docs/images/three-screens.svg)

Every view is built on the server for its role. A browser can't be tricked into showing more, because the data was never sent. The facilitator can also open a fourth tab and **answer as a participant**. That answer is labelled as prepared and kept out of the room's first-answer counts.

## A round, step by step

The engine is a deterministic state machine. Timers, the minimum thinking time and "everyone's done" checks move the room forward. The AI only ever *suggests*.

```mermaid
stateDiagram-v2
    [*] --> LOBBY
    LOBBY --> PRESENTING: Start lesson
    PRESENTING --> THINK: ① Launch inquiry
    THINK --> SCAN: rubric present
    THINK --> DIALOGUE
    SCAN --> DIALOGUE
    DIALOGUE --> REVISE
    REVISE --> CURATE
    THINK --> CURATE: retrieval round
    SCAN --> CURATE: retrieval round
    CURATE --> DISCUSSION_READY: slides or fallback
    DISCUSSION_READY --> DISCUSSION: ② Start discussion
    DISCUSSION --> PRESENTING: next question
    DISCUSSION --> ENDED
    ENDED --> [*]
```

| Phase | Participants | Facilitator and projector |
|---|---|---|
| **THINK** | Answer alone or pick another response type; drafts autosave. No AI, no peers. | Question, timer, "N of M answered" |
| **SCAN** *(optional)* | Short wait (about 20 s) | The AI checks frozen anonymous answers against the rubric. It never holds the room up: after its deadline the round continues. |
| **DIALOGUE** | Private Socratic questions about their own answer, plus **Hint / Basics / Harder** buttons. Reflection prompts instead if they opted out of AI. | Progress bars; help requests queue quietly |
| **REVISE** | Change, keep, or stay undecided. The original is kept. | — |
| **CURATE** | Short wait | The AI drafts 1–3 slides (30 s cap, simple fallback slides otherwise) |
| **DISCUSSION_READY** | — | A quiet "ready" signal and a private preview. Nothing changes on screen until the facilitator clicks. |
| **DISCUSSION** | Screens down | Discussion slides with exact anonymous quotes |

Here is the same round as messages between the parts of the system:

```mermaid
sequenceDiagram
    autonumber
    actor F as Facilitator
    actor P as Participants
    participant S as Server (engine)
    participant AI as Model (tutor / assessor / curator)
    actor R as Projector

    F->>S: Launch inquiry
    S-->>P: Question + timer (THINK)
    S-->>R: Question + "0 of 24 answered"
    P->>S: Own answer, or pass / unsure / challenge
    Note over S: Freeze answers. Check consent per answer.
    opt Lesson has a rubric
        S->>AI: AI-consented anonymous answers + rubric
        AI-->>S: Per-answer evidence (quotes verified on the server)
    end
    loop Each participant, privately
        P->>S: Message or Hint / Basics / Harder
        S->>S: Pick the help rung (server-side)
        S->>AI: Their own answer + chat + rung
        AI-->>S: One question (JSON, validated)
        S-->>P: Tutor reply
    end
    P->>S: Revision (change / keep / undecided)
    S->>AI: Shareable, AI-consented answers (anonymous ids only)
    AI-->>S: Slide plan citing ids r1, r7...
    Note over S: Server inserts exact excerpts and drops anything not consented or allowed
    S-->>F: Ready. Private preview and cue.
    F->>S: Start discussion
    S-->>R: Discussion slides
```

## Inside the round

### Honest ways to respond

When answering, a participant picks a response type. Only a plain answer needs text.

| Response | Scored against the rubric? | How the AI treats it |
|---|---|---|
| This is my answer | ✅ | Normal Socratic questioning |
| My best guess, but I'm unsure | ✅ | Questions about what would make them surer |
| I'd need more information | ❌ counted only | "What information would help?" |
| The question is unclear to me | ❌ counted only | Helps them restate the question |
| I'm challenging the question itself | ❌ counted only | Takes the challenge seriously; a strong one can become a discussion slide |
| Pass | ❌ | Invites a first rough idea, no pressure |
| *(nothing submitted)* | ❌ | Recorded as `not_submitted` by the system, never as an answer |

When revising, the choices are **change**, **keep** or **still undecided**. Nobody is forced to agree.

### The knowledge map

If a lesson question has a rubric (a short list of key ideas), the AI checks each frozen answer for evidence of each idea. The server then:

- **checks every quote** the AI cites against the actual answer, and downgrades the claim if the quote isn't really there;
- **counts on the server**, never trusting totals from the model;
- **shows the room only anonymous totals**: which ideas are present, plus playful reasoning bands ("Fresh explorer" … "Resident wizard") that describe *answers*, not people;
- **merges small groups**, so no band shows fewer than the lesson's minimum and very small rooms get no breakdown at all;
- gives the facilitator a private card with the denominators and a **Dismiss** button.

### The help ladder

![The help ladder: ask, hint, simplify, explain basics, worked example, plus a stretch branch](docs/images/help-ladder.svg)

### Discussion slides that come from the room

The AI curator can only refer to answers by anonymous id (`r3`). It never writes participant text itself. The server inserts the exact excerpt and checks every id against consent. Slide types:

| Slide | Purpose |
|---|---|
| **Contrast** | Two different lines of reasoning, side by side: "What does each assume?" |
| **Show Call** | One real answer worth building on: "What is this doing well? What would you add?" |
| **Misconception** | A common, useful mistake framed as a claim to test, never pinned on anyone |
| **Premise challenge** | "Someone questioned the question. What would have to be true for it to make sense?" |
| **Knowledge reveal** | The anonymous map of which ideas are already in the room |
| **Bridge** | Connects the room's ideas to the next concept in the lesson |
| **Quote / Question / Experiment / Exploration / Summary** | Prepared or fallback slides |

Each generated slide also carries a private discussion-move tag for the facilitator ("build on", "challenge assumption", "propose experiment"), plus a one-line cue.

### Other teaching strategies

Strategies come from a fixed, typed registry. A lesson can switch known ones on or off, but it can't add new prompts or code.

- **Screens down:** private tutoring stops during discussion, or whenever the facilitator turns it on (for example during a physical demo). Help requests still get through.
- **Retrieval rounds:** answer from memory with no AI at all. These are recorded as their own kind of round.
- **Notes:** the facilitator can type an observation or open question into the backlog.

## Privacy and consent

Each answer passes three separate consent gates before it goes anywhere:

```mermaid
flowchart LR
    A[Participant's answer] --> AIc{Use the AI tutor?}
    AIc -- yes --> M[May be sent to the model<br/>for tutoring and the scan]
    AIc -- no --> X1[Never sent to any model<br/>reflection prompts instead]
    A --> Sc{Share anonymously?}
    Sc -- yes --> Q[May be quoted on a slide<br/>by anonymous label only]
    Sc -- no --> X2[Never shown publicly]
    A --> Gc{Count me in room summaries?}
    Gc -- yes --> T[Included in public totals<br/>small groups merged]
    Gc -- no --> X3[Left out of public counts]
```

- **No accounts.** Join with a room code and any alias. Only the facilitator sees aliases, and nothing on the shared screen identifies anyone.
- **Consent can change mid-session.** Changes apply to anything built afterwards, and a knowledge reveal that hasn't been shown yet is rebuilt straight away.
- **Keys stay on the server.** Participants never see or need an API key.
- **Retention:** rooms are deleted after `EI_RETENTION_DAYS` (default 7). The facilitator can export or delete a room at any time.
- **Honest limits:** the app can't stop someone using another AI on another device, or talking to the person next to them. It controls only what it shows.

## How it's built

```mermaid
flowchart TB
    subgraph Browsers
        PV[Presenter view]
        SV[Participant view]
        JV[Projection view]
    end
    subgraph Server["One FastAPI server"]
        API[REST commands<br/>+ WebSocket events]
        V[Role-filtered views]
        E[Deterministic engine<br/>phases, timers, per-room locks]
        ST[Strategy registry<br/>+ help ladder]
        C[Curation and scan validation<br/>consent, quotes, allowlists]
        DB[(SQLite + Alembic)]
    end
    subgraph Providers["Model pool (one model or many)"]
        FK[Offline fake<br/>deterministic, no keys]
        OA[OpenAI-compatible<br/>OpenRouter, LiteLLM, vLLM,<br/>llama.cpp, Ollama]
    end
    PV & SV & JV <--> API
    API --> E
    E --> V --> API
    E --> ST
    E --> C
    E <--> DB
    E -- bounded, timed calls --> FK
    E -- bounded, timed calls --> OA
```

- **Backend:** Python 3.12, FastAPI, Pydantic, SQLAlchemy 2, Alembic, SQLite (WAL).
- **Frontend:** React 19, TypeScript, Vite. Three routes: presenter, participant (`/s/…`) and projection.
- **AI calls** are short, structured (strict JSON, validated against a schema), retried at most once on bad output, and limited by per-turn token caps, turn limits, a per-room token budget, a concurrency cap and timeouts.
- **Every AI step can fail safely:** the scan times out and the round continues; a failed tutor turn shows a short system note and flags the problem to the facilitator while the timer keeps going; curation falls back to simple slides built from the prepared lesson.
- **Real-time:** WebSocket events tell browsers *that* something changed, and each browser re-reads its own filtered snapshot. Reconnecting is just another snapshot.

## Lessons

Lessons are small YAML graphs with no executable content. An abbreviated example from [`lessons/robotics-feedback.yaml`](lessons/robotics-feedback.yaml):

```yaml
id: robotics-feedback
title: Robotic motion and feedback
start_node: motion
nodes:
  - id: motion
    type: inquiry
    question: How could a robot know that it has made a mistake?
    expected_misconceptions:
      - Equal motor commands always produce straight travel.
    next: [feedback, traction]
    knowledge_scan:                 # optional rubric for the knowledge map
      concepts:
        - id: measurement
          description: Measuring actual robot motion
        - id: comparison
          description: Comparing motion with a desired state
  - id: feedback
    type: concept
    anchor: Measure output, compare to target, and adjust the input.
    next: [recall, experiment]
  - id: recall
    type: retrieval                 # from memory, no AI
    question: A drone keeps drifting sideways in the wind. How could it stay in place?
policy:
  think_seconds: 120
  max_tutor_turns: 5
  strategies:
    max_scaffold_level: 5
    overrides: {culture_of_error: {enabled: true}}
```

Files in `lessons/` load at startup, and more can be posted to `POST /api/lessons/import`. On import the server checks that every link resolves, there are no cycles, every required objective is reachable, durations are in range, and every strategy id is known.

## The virtual classroom

A test harness that runs the real application with synthetic participants, so changes can be tested on a whole session before anyone sits in a real room. It never presents synthetic results as evidence about real people.

```mermaid
flowchart LR
    SC[Scenario YAML<br/>cast, scripts, seed] --> CT[Controller<br/>virtual clock]
    PC[Persona catalog<br/>15 personas] --> CT
    CT --> VP[Virtual participants]
    CT --> VF[Virtual facilitator]
    VP & VF -->|same HTTP API<br/>as a browser| APP[The real app, in-process]
    APP --> AIx[Fake AI or a real model]
    APP --> OB[Independent observer]
    CT -. hidden state .-> OB
    OB --> RP[report.json / report.md<br/>model_calls.jsonl<br/>model_attempts.jsonl]
```

- **15 personas**, including blank slate, confident novice, quiet expert, shortcut seeker, contrarian and honest unknown. Their settings drive the scripted behaviour and are not psychological measurements.
- **Hidden state stays hidden.** Each persona's knowledge, misconceptions and a canary string live only in the controller. The observer searches every model input for them, and any leak fails the run.
- **Hard failures can't be offset by good scores:** a leak of hidden state, an answer visible to someone else during THINK, an unconsented quote on a slide, a skipped phase, or a server error.
- **Also measured:** response types, help-ladder use, facilitator clicks per round, tutor latency and tokens, and string-match proxies for answer leakage and misconception repair, flagged for a human to review.
- **Every model call is logged**, including raw replies that were rejected, with the reason.

```bash
cd backend
uv run python -m simulation plan simulation/scenarios/development/robotics-mixed-v1.yaml   # bounds model calls
uv run python -m simulation run  simulation/scenarios/development/robotics-mixed-v1.yaml   # offline, in CI
uv run python -m simulation run  <scenario> --provider openai                              # a real model under test
```

The first run against a local Qwen model already caught a real bug: about a quarter of the tutor's replies were being rejected because of how the conversation history was sent. See [ADR-12](docs/decisions.md).

## Roadmap

The design is specified in a base spec plus change requests (CRs), which are read in order:

| Document | Adds |
|---|---|
| [MVP spec](docs/emergent-instruction-mvp.md) | The live inquiry round, three views, tutor, emergent slides, fallbacks |
| [CR-001](docs/emergent-instruction-cr-001.md) | Knowledge scan, anonymous reveal, routing to people who know, facilitator as participant |
| [CR-002](docs/emergent-instruction-cr-002.md) | Teaching-strategy registry, help ladder, a pool of mixed models, comparison of human and AI answers, synthesis |
| [CR-004](docs/emergent-instruction-cr-004.md) | Any subject, rotating facilitators, honest uncertainty, an evidence ledger, safeguards against groupthink, the virtual classroom |

| Area | Status |
|---|---|
| Live round, three views, reconnect, pause/extend/skip, export/delete | ✅ Built |
| Socratic tutor, bring-your-own-key, offline fake, cost caps, fallbacks | ✅ Built |
| Emergent slides from consented anonymous answers | ✅ Built |
| Knowledge scan, anonymous reveal, small-group suppression | ✅ Built (CR-001 slice 1) |
| Strategy registry, help ladder, Show Call, screens down, retrieval rounds | ✅ Built (CR-002 slice 1) |
| Response types, facilitator exposure labels, facilitator/participant wording | ✅ Built (CR-004 M1) |
| Virtual classroom: personas, scenarios, observer, reports, real-model runs | ✅ Built (CR-004 M1) |
| Pool of mixed models: blind balanced assignment, rotation, local-only choice, bounded failover | ✅ Built (CR-002 slice 2) |
| Per-model comparison of human and AI answers (comparators, H/A/H+A corpus) | ⏳ Next (CR-002 slice 3) |
| Courses, sessions, rotating facilitators, preparation briefs | ⏳ Planned (CR-004 M2) |
| Subject-specific rubrics, dissent-aware synthesis, a ledger of claims and evidence | ⏳ Planned (CR-004 M3) |
| AI-driven synthetic participants and prompt experiments | ⏳ Planned (CR-004 M4–M6) |
| Routing questions to people in the room who know, invitations, reflection | ⏳ Planned (CR-001 slices 3–4) |
| Playwright end-to-end tests, accessibility audit, deployment guide | ⏳ Planned |

Design decisions and trade-offs are recorded in [`docs/decisions.md`](docs/decisions.md).

## Quick start

With Docker (no API key needed; uses the offline helper):

```bash
docker compose up --build
# open http://localhost:8000
```

For local development:

```bash
# backend (Python 3.12+, uv)
cd backend && uv sync && uv run uvicorn app.main:factory --factory --reload --port 8000

# frontend (Node 22+), in another terminal; proxies /api and /ws to :8000
cd frontend && npm install && npm run dev
# open http://localhost:5173
```

Then:

1. On the home page, choose **Facilitate → Create room**. You land on the presenter view.
2. Click **Open projection** and put that window on the projector.
3. Participants open `/join`, type the code, and choose their AI and sharing preferences.
4. Click **Start lesson → Launch inquiry**, then leave the computer alone until the discussion is ready.

### Reaching it from phones

On the same network, participants open `http://<this computer's IP>:8000`. Public Wi-Fi often blocks devices from reaching each other; if phones can't load it, use a hotspot or a tunnel.

To put it on a public HTTPS address with a Cloudflare Tunnel (no router ports opened), set one of these in `.env` and run `docker compose up -d` as usual:

| `.env` | Address | Needs |
|---|---|---|
| `COMPOSE_PROFILES=quick-tunnel` | random `https://<words>.trycloudflare.com`, new on each restart; `deploy/tunnel-url.sh` prints it | nothing |
| `COMPOSE_PROFILES=tunnel` and `CLOUDFLARE_TUNNEL_TOKEN=…` | your own hostname, e.g. `class.example.org` | a domain on Cloudflare: create a tunnel under Zero Trust → Networks → Tunnels, add a public hostname pointing to `http://app:8000`, copy its token |

With either, also set `FORWARDED_ALLOW_IPS=*` so rate limits see each participant's own IP, and set `EI_INSTRUCTOR_KEY`, since anyone with the address can reach the app.

### Deploying every push automatically

On a server that runs the Docker setup from a `git clone` of this repo, `deploy/install-auto-update.sh` installs a systemd timer that checks GitHub every 2 minutes. When `main` has a new commit whose CI passed, it fast-forwards, rebuilds, swaps the app over, and rolls back if the new build isn't healthy within two minutes. The server pulls, so it works behind NAT and needs no GitHub credentials. `GET /api/health` reports the commit that's live (`"build"`), and `journalctl -u emergent-auto-update` shows what happened. Follow another branch with `BRANCH=...` in `deploy/auto-update.conf`. The build runs on the server itself: on a 4-core ARM board with 2 GB of RAM it takes about two minutes and peaks around 650 MB.

No group handy? Fill a room with simulated participants:

```bash
uv run --project backend python scripts/simulate.py --code ABC234 --students 12
uv run --project backend python scripts/simulate.py --drive --students 50   # headless load test
```

## Using a real model

Copy `.env.example` to `.env` and set:

```bash
EI_PROVIDER=openai
EI_AI_BASE_URL=https://openrouter.ai/api/v1   # or LiteLLM / vLLM / llama.cpp / Ollama (…/v1)
EI_AI_API_KEY=sk-...                          # not needed for a local server
EI_TUTOR_MODEL=...
EI_CURATOR_MODEL=...
EI_AI_DATA_NOTICE="Answers are sent to <provider> to generate questions; <their retention policy>."
EI_INSTRUCTOR_KEY=...                         # recommended for any non-local deployment
```

For **reasoning models** on llama.cpp or vLLM, turn hidden reasoning off. Otherwise the token budget goes on reasoning and the reply comes back empty:

```bash
EI_AI_EXTRA_BODY='{"chat_template_kwargs": {"enable_thinking": false}}'
EI_AI_TIMEOUT_SECONDS=60
```

### Several models at once

Point `EI_MODEL_POOL_FILE` at a YAML file listing providers and models (see [`deploy/model-pool.example.yaml`](deploy/model-pool.example.yaml)). Each round, participants are spread across the models at random but evenly (by weight), keep the same model for the whole round, and usually get a different one next round. Everyone sees a neutral "Classroom AI", and the join page lists every place their text might go. If the pool has both local and cloud models, people can tick **Local models only**. If a model fails, the learner is moved once to another permitted model and told. Model ids appear only in the facilitator's export and `GET /api/admin/model-pool`.

`EI_AI_EXTRA_BODY` is merged into every request, but it can't override the model, the messages or the JSON format. For debugging, `EI_AI_IO_LOG=<path>` appends every model request and raw reply as JSONL. That file contains participant text and isn't covered by room deletion, so it's off by default.

## Development

```bash
cd backend  && uv run ruff check app tests simulation && uv run mypy app simulation && uv run pytest
cd frontend && npm run typecheck && npm test && npm run build
```

```
backend/app/{api,domain,services,providers,db}/   FastAPI app, engine, strategy registry, AI adapters
backend/simulation/                               virtual classroom: personas, scenarios, clients, observer
backend/tests/                                    pytest: lifecycle, privacy, failures, strategies, simulation
backend/alembic/                                  database migrations
frontend/src/{routes,components,slides,session,api}/  React views: home, join, participant, presenter, projection
lessons/                                          lesson graphs (YAML)
scripts/simulate.py                               load test against a running server
docs/                                             spec, change requests, decision log, images
```

CI runs lint, types and tests, plus the virtual-classroom scenario on the offline helper, and builds and smoke-tests the Docker image.

## License

[MIT](LICENSE)
