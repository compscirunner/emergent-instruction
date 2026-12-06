# Emergent Instruction

An open-source, self-hostable, browser-based classroom orchestration platform for **human-led, AI-augmented Socratic instruction**.

The instructor leads the investigation rather than serving as an oracle. They pose problems, ask sharp questions and facilitate discussion. The AI runs concurrent individualized inquiry, synthesizes the class's thinking and prepares just-in-time discussion slides from real student responses, so what students think shapes what gets taught next.

The first deployment will be a free adult robotics course at a public library. The software itself is subject-agnostic and works in person, online or hybrid.

> **Status:** a working MVP vertical slice. A full inquiry round runs end to end across the three browser views, using either the offline fake provider or any OpenAI-compatible endpoint. Not yet used with a real class. See the [spec](docs/emergent-instruction-mvp.md) and the [decision log](docs/decisions.md).

## Quick start

Docker (no API key needed; uses the offline demo helper):

```bash
docker compose up --build
# open http://localhost:8000
```

Local development:

```bash
# backend (Python 3.12+, uv)
cd backend && uv sync && uv run uvicorn app.main:factory --factory --reload --port 8000

# frontend (Node 22+), in another terminal; proxies /api and /ws to :8000
cd frontend && npm install && npm run dev
# open http://localhost:5173
```

Then:
1. On the home page, choose **Teach → Create room**. You land on the presenter view.
2. Click **Open projection** and put that window on the projector.
3. Students open `/join`, type the code, and pick their AI and sharing preferences.
4. **Start lesson → Launch inquiry**, then leave the computer alone until the discussion is ready.

No class handy? Fill the room with simulated students:

```bash
uv run --project backend python scripts/simulate.py --code ABC234 --students 12
# or a fully headless round with an automated instructor (load test)
uv run --project backend python scripts/simulate.py --drive --students 50
```

## Using a real model (bring your own key)

Copy `.env.example` to `.env` and set:

```bash
EI_PROVIDER=openai
EI_AI_BASE_URL=https://openrouter.ai/api/v1   # or a LiteLLM / vLLM / llama.cpp / Ollama /v1 endpoint
EI_AI_API_KEY=sk-...
EI_TUTOR_MODEL=...
EI_CURATOR_MODEL=...
EI_AI_DATA_NOTICE="Answers are sent to <provider> to generate questions; <their retention policy>."
EI_INSTRUCTOR_KEY=...   # recommended for any non-local deployment
```

The key stays on the server. Students never need an account. Cost is bounded by turn limits, a per-room token budget, a concurrency cap and timeouts. If the provider fails, the class carries on with deterministic fallbacks.

## How a round works

```
LOBBY → PRESENTING → THINK → [SCAN] → DIALOGUE → REVISE → CURATE → DISCUSSION_READY → DISCUSSION → PRESENTING … → ENDED
```

| Phase | Students | Instructor / projector |
|---|---|---|
| **THINK** | Answer alone; drafts autosave. The tutor is unreachable. | Question and timer, plus an "N/M answered" count |
| **SCAN** (CR-001, only nodes with a rubric) | Brief wait | An assessor maps each anonymous answer to the rubric's concepts, about 20 s. The scan never holds the class: past its deadline the round continues and late results stay private. |
| **DIALOGUE** | Private Socratic questions about *their own* answer, or reflection prompts if they opted out of AI | Progress bars; help requests queue quietly |
| **REVISE** | Revised answer in a separate field. The original is never overwritten. | — |
| **CURATE** | Wait | The curator builds 1–3 slides from real anonymous excerpts (30 s cap, deterministic fallback) |
| **DISCUSSION_READY** | — | Quiet "ready" signal and a private preview. Nothing changes on screen until the instructor clicks **Start discussion**. |

When a node has a `knowledge_scan` rubric, discussion opens with a **knowledge reveal**. It is an anonymous slide showing which key ideas already show up in the room, bands of reasoning ("Fresh explorer" … "Resident wizard"), and coverage. Bands describe answers, not people. Every count is computed on the server from validated per-answer assessments. Any evidence quote the assessor gives must actually appear in the answer, or that claim is downgraded. Groups smaller than `min_public_group_size` get no breakdown, and adjacent bands merge until every bucket holds at least `min_public_band_count` answers. The presenter sees a private card with denominators and can dismiss the scan. Students can opt out of room summaries when they join. The facilitator can also answer the question from a second tab (**Answer as participant**); the room never waits for them.

CR-002 adds teaching strategies on top of this:
- **Help ladder.** In DIALOGUE, students can press **Give me a hint**, **Explain the basics** or **Make it harder**. The server picks a rung on a 1–5 ladder: a clarifying question, an analogy, a smaller sub-problem, a plain explanation of the missing basics, or a worked example on a *related* problem. The tutor follows that rung. It never writes the answer to the actual question. Students never see their level.
- **Show Call.** Discussion can project one real, anonymous answer that the author agreed to share, with a question that invites the room to build on it.
- **Screens down.** DISCUSSION is screens-down by default: private tutoring stops. The presenter can also turn this on at any time, for example for a physical demo. Help requests still get through.
- **Retrieval rounds.** `type: retrieval` lesson nodes ask a question to answer from memory, with no AI. They run THINK, then the optional scan, then CURATE, then DISCUSSION_READY, with no extra clicks. They are recorded as a separate kind of round.
- **Notes.** The presenter can type an observation or open question into the backlog.

Lessons switch these on and off with `policy.strategies`. Only strategy ids already in the registry are accepted; a lesson cannot add prompts or code.

The instructor can pause, extend, advance, skip the AI, swap in simple slides, choose the next lesson node, or end at any time. None of that needs the AI.

## Lessons

Lessons are small YAML graphs. See [`lessons/robotics-feedback.yaml`](lessons/robotics-feedback.yaml). Files in `lessons/` load at startup, and more can be posted to `POST /api/lessons/import`. On import the graph is checked:
- every link points to a node that exists
- there are no cycles
- every required objective is reachable from the start node
- durations fall within allowed ranges

Lessons contain no executable content.

## Repository layout

```
backend/app/{api,domain,services,providers,db}/   FastAPI app, state engine, providers
backend/tests/                                    pytest: lifecycle, privacy, failures, load
frontend/src/{routes,components,slides,session,api}/  React views: home, join, student, presenter, projection
lessons/                                          lesson fixtures
scripts/simulate.py                               simulated students / load test
docs/                                             spec + architecture decisions
```

## Checks

```bash
cd backend && uv run ruff check app tests && uv run mypy app && uv run pytest
cd frontend && npm run typecheck && npm test && npm run build
```

## Milestones

CR-001 ([`docs/emergent-instruction-cr-001.md`](docs/emergent-instruction-cr-001.md)):
- [x] **Slice 1, knowledge scan:** rubric in lesson YAML, the SCAN phase, the assessor (fake plus BYOK), server-side aggregation, the anonymous reveal, small-cell suppression, and facilitator-as-participant.
- [ ] Slice 2, comparator · Slice 3, human routing and invitations · Slice 4, curriculum and reflection · Slice 5, hardening.

CR-002 ([`docs/emergent-instruction-cr-002.md`](docs/emergent-instruction-cr-002.md)):
- [x] **Slice 1, strategies:** the typed registry, the help ladder, Show Call and discussion-move tags, screens-down mode, retrieval rounds, and facilitator notes.
- [ ] Slice 2, model pool · Slice 3, corpus and comparators · Slice 4, synthesis · Slice 5, reciprocal reasoning · Slice 6, hardening.

MVP:

- [x] **Foundation:** repo, CI, Compose, migrations, fake provider, and a keyless demo.
- [x] **Live classroom:** instructor, student and projection views, the state machine, and reconnect.
- [x] **Tutor:** the provider interface, BYOK, a bounded dialogue, opt-out, and cost caps.
- [x] **Emergent slides:** the curator, validated slide schema, anonymized excerpts, and fallback.
- [~] **Adaptive curriculum:** done: the YAML graph, branch recommendations, objective coverage, the open-question backlog. Still to do: exploration time budgets.
- [~] **Pilot hardening:** done: the 50-client simulation, failure tests, retention, export and delete. Still to do: Playwright e2e, an accessibility audit, and deployment docs for TLS and library Wi-Fi.

## License

[MIT](LICENSE)
