# Emergent Instruction

An open-source, self-hostable, browser-based classroom orchestration platform for **human-led, AI-augmented Socratic instruction**.

The instructor leads the investigation rather than serving as an oracle. They pose problems, ask sharp questions and facilitate discussion. The AI runs concurrent individualized inquiry, synthesizes the class's thinking and prepares just-in-time discussion slides from real student responses, so what students think shapes what gets taught next.

The first deployment will be a free adult robotics course at a public library. The software itself is subject-agnostic and works in person, online or hybrid.

> **Status:** specification stage. No code yet. See the [MVP engineering specification](docs/emergent-instruction-mvp.md).

## Core principles

- **Human first:** students answer independently before any AI assistance, and their original reasoning is preserved.
- **AI second:** individualized Socratic questioning and scaffolding, never ghostwritten answers.
- **Humans together:** anonymous, evidence-grounded student contributions drive shared discussion.
- **Emergent routes:** instructors prepare objectives and intellectual terrain, not a rigid deck.
- **Open uncertainty:** evidence, hypotheses and unresolved questions are kept distinct.
- **Low instructor overhead:** no live chat monitoring and no dashboard babysitting.
- **Free and BYOK:** the instructor funds inference with their own key. Students never need an API account.
- **Works without AI:** every phase degrades gracefully to a manual or deterministic fallback.

## How a round works

```
LOBBY → PRESENTING → THINK → DIALOGUE → REVISE → CURATE → DISCUSSION_READY → DISCUSSION → PRESENTING … → ENDED
```

1. The teacher projects a slide and launches an inquiry with one action.
2. Students answer independently (THINK), then each gets a private exchange with an adaptive AI tutor (DIALOGUE). After that they write a revised answer in a separate field (REVISE).
3. A curator turns the real anonymous responses into contrast, misconception and bridge slides (CURATE).
4. The teacher gets a quiet signal when discussion is ready and decides when to advance.

## Planned stack (defaults, adjustable)

- **Frontend:** React, TypeScript and Vite.
- **Backend:** FastAPI, Pydantic and SQLite (WAL) with SQLAlchemy and Alembic.
- **Transport:** REST for commands, WebSocket for room events.
- **Inference:** an OpenAI-compatible provider adapter, plus a deterministic fake provider for tests and demos.
- **Deployment and tests:** Docker Compose, with pytest, Vitest and Playwright.

## Milestones

- [ ] **Foundation:** repo, CI, Compose, migrations, fake provider, and a keyless demo.
- [ ] **Live classroom:** instructor, student and projection views, the state machine, and reconnect.
- [ ] **Tutor:** the provider interface, BYOK, a bounded dialogue, opt-out, and cost caps.
- [ ] **Emergent slides:** the curator, validated slide schema, anonymized excerpts, and fallback.
- [ ] **Adaptive curriculum:** the YAML lesson graph, branches, objective progress, and the exploration backlog.
- [ ] **Pilot hardening:** a 50-client load test, failure tests, accessibility, retention, and deployment docs.

Full requirements and acceptance criteria are in [docs/emergent-instruction-mvp.md](docs/emergent-instruction-mvp.md).

## License

[MIT](LICENSE)
