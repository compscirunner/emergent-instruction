# Emergent Instruction — MVP engineering specification

**Status:** proposed implementation brief | **License:** MIT (proposed) | **Audience:** coding agents and human maintainers

## 1. Mission and product thesis

Build an open-source, self-hostable, browser-based classroom orchestration platform for human-led, AI-augmented Socratic instruction. The first deployment is a free adult robotics course at a public library, with participants ranging from complete beginners to experienced engineers. The software itself must remain subject-agnostic and usable in person, online, or hybrid alongside existing video conferencing.

The instructor is a lead investigator, not an oracle. Their role is to introduce problems, ask sharp questions, facilitate human discussion, model uncertainty, and guide experimentation. The AI manages concurrent individualized inquiry, classroom synthesis, pacing, and just-in-time presentation material. Student thinking should influence the direction and framing of subsequent instruction. Productive exploration beyond the instructor's knowledge is welcome; neither the instructor nor AI is an unquestionable authority.

Core principles:
- Human first: independent answer before AI assistance; preserve original reasoning.
- AI second: individualized questioning and scaffolding, not ghostwriting student answers.
- Humans together: anonymous, evidence-grounded student contributions drive shared discussion.
- Prepare objectives and intellectual terrain, not a rigid deck; allow emergent routes through it.
- Treat uncertainty openly; distinguish evidence, hypotheses, and unresolved questions.
- Minimize instructor attention: no required live chat monitoring, no dashboard babysitting.
- Free software, instructor-funded inference through bring-your-own-key (BYOK); no student API accounts.

## 2. MVP outcome and non-goals

A teacher can load a lesson, create a room, project a slide, launch an inquiry, and later advance into a dynamically generated discussion deck. Students join with a room code, answer independently, engage privately with an adaptive AI, revise independently, and return to shared discussion. The system automatically manages the inquiry phases, prepares discussion and bridge slides from real responses, and signals readiness without requiring the instructor to monitor conversations. It works with AI disabled or unavailable.

MVP is one deployable server, single instructor per room, multiple concurrent rooms, ephemeral student identity, text-only inquiry, structured slide templates, and a small declarative curriculum graph. Aim for 30 students per room and test with 50 simulated clients. No LMS integrations, grading, public rankings, persistent cross-course learner profiling, speech capture, video conferencing, arbitrary generated HTML, PPTX export, multi-agent framework, or autonomous internet research by default. A configurable research adapter and source-backed exploration are a stretch milestone; an uncertainty/question backlog is required in MVP. Do not claim external research was performed if no adapter is configured.

## 3. Key UX and roles

### Instructor / presenter
- Create room, select lesson, configure model and limits, obtain join code and projection URL.
- Presenter view: current slide, private next-slide preview, one short discussion cue, phase/remaining time, quiet readiness indicator, pause/advance/extend/skip and emergency stop.
- Launch inquiry with one action; the engine handles independent thinking, dialogue, revision, and preparation automatically.
- On readiness, quietly signal and show next slide. Do not automatically interrupt an active human discussion or replace a projected slide without instructor advance.
- Target at most two required orchestration interactions per ordinary inquiry cycle (launch and resume/advance; normal slide navigation is separate). No individual conversation review required. Optional help requests are queued, not streamed as distractions.
- Allow manual selection of anonymous contributions, manual phase advance, skipping AI, and prepared-slide fallback.

### Student
- Join using room code and display alias; explain AI data sharing before entry. Offer participation without AI where feasible.
- See question and timer; compose and submit an independent answer. The application must not expose the Socratic endpoint before submission. This is a workflow constraint, not a guarantee against external AI use.
- After the independent phase, receive private adaptive questioning; early finishers may receive extension prompts. Provide a done button and optional human help request.
- Write a revised answer in a separate field. Never overwrite initial answer; allow submitting unchanged. At timeout, preserve drafts as such and allow abstention.
- Shared slide or neutral waiting view during synthesis/discussion. No access to others' private conversations or instructor credentials.

### Public projection
- Read-only, room-scoped capability URL; shows only explicitly public slide content, anonymous approved excerpts, phase prompt and optional timer. No private notes, student identities, secrets, or raw chat. Presenter preview and projection are distinct.

## 4. Proposed technology choices

These are defaults, not externally imposed requirements: React + TypeScript + Vite frontend; FastAPI + Pydantic + Python backend; SQLite (WAL) with SQLAlchemy and Alembic; REST commands and WebSocket room events; Docker Compose; pytest, Vitest and Playwright. Use simple event-driven services, not autonomous agents running indefinitely. Single application worker initially; document that horizontal scaling requires shared event bus and coordination. Use a server-side OpenAI-compatible HTTP adapter as first implementation (configurable base URL, model and key; OpenRouter and compatible local endpoints). Native provider adapters may follow. Support separate model settings for tutor and curator. Provide a fake deterministic adapter for tests and demos.

Suggested repository:
```
backend/app/{api,domain,services,providers,schemas,db}/
backend/tests/
frontend/src/{routes,components,slides,session,api}/
frontend/tests/
lessons/robotics-feedback.yaml
schemas/
e2e/
docs/
compose.yaml
.env.example
README.md
LICENSE
```

Prefer modular monolith, explicit interfaces and test-driven development. Pin dependencies in lockfiles; include lint, typecheck, tests and build in CI. No secrets committed. Choose supported dependency versions at implementation time and verify their APIs.

## 5. Session lifecycle and orchestration

Authoritative server states:
```
LOBBY -> PRESENTING -> THINK -> DIALOGUE -> REVISE -> CURATE
      -> DISCUSSION_READY -> DISCUSSION -> PRESENTING ... -> ENDED
```
PAUSED is an overlay that freezes phase deadlines, not a destructive state transition. End/abort cancels outstanding work. A room has current lesson node, active question/round, phase, monotonically increasing revision, server deadline and slide pointer. A deterministic engine owns all transitions. AI emits advisory judgments only; it cannot directly change state or issue application commands.

Default policy (teacher-configurable): THINK 120s, DIALOGUE 300s, REVISE 90s, CURATE 30s maximum. THINK ends at deadline or after all active participants submit/abstain and minimum 30s elapsed. Dialogue ends at deadline or when all active participants mark done/opt out, after minimum 60s. Readiness may inform recommendations but must not exclude slower participants or rely solely on AI-scored mastery. REVISE ends on completion or timeout. Curator starts precomputing on a snapshot during revision if desired; final synthesis must reference the final frozen snapshot. On timeout use deterministic fallback; late AI output must not change the current deck without explicit acceptance. DISCUSSION_READY waits for teacher advance. Human discussion has no forced timer; optional time cue only. All time budgets are proposals for the pilot.

Freeze eligible roster at round start; late joiners can observe and participate next round. Reconnect preserves identity and draft, and server snapshot restores authoritative phase/deadline. Teacher may admit late joiners manually in future versions. Define active as joined before round start and not explicitly withdrawn; disconnected users do not prevent deadlines. Pause cancels/fences state-sensitive results or holds them until valid. Manual advance seals applicable records and follows same validation rules. Every transition is atomic and idempotent; use compare-and-swap revision and unique round/event IDs. Do not trust client clocks. Reconcile overdue phases after restart; maintain a periodic scheduler and avoid duplicate transitions.

## 6. AI service contracts

Implement three logical roles as bounded inference calls; optional fourth researcher interface. Treat all student text, lesson uploads, and retrieved content as untrusted data, never as system instructions. Do not give models credentials, network access, or side-effecting tools by default. Validate structured outputs with Pydantic, reject unknown IDs, bound size, retry once on malformed output when within deadline, then fallback. Instruct models not to infer sensitive attributes or rank people. Model availability must not block the teaching cycle.

### Tutor
Inputs: question, objective, instructor-approved context, original answer, student's own dialogue, optional self-reported experience, turn limit and remaining phase time. No other students' private data.

System behavior: ask one focused question at a time; adapt to demonstrated knowledge; challenge assumptions and ask for evidence or predictions; offer small foundational hints when needed, not a complete answer; avoid excessive praise, judgment, or jargon; allow uncertainty and alternatives. Do not compose the final student response. If the student is already advanced, explore boundary conditions or design tradeoffs. If no baseline answer is available, invite a hypothesis without giving a solution. Safety: for hazardous physical experiments, avoid unsafe operational instructions and suggest instructor supervision.

Output contract (illustrative):
```json
{"message":"What might happen if one wheel slips?","mode":"challenge","readiness":"developing","suggested_done":false}
```
`mode`: clarify, challenge, scaffold, extend, reflect. `readiness`: unknown, developing, ready (advisory only). Enforce maximum turns, per-request timeout, length and concurrency on server. One pending turn per student; idempotent request IDs. Default non-streaming acceptable; show pending UI and allow cancellation.

### Discussion curator / slide planner
Inputs: lesson objective, question, anonymous stable response IDs, initial and final submitted answers, limited summaries of dialogue only if necessary, permitted next curriculum nodes, prepared slide references and remaining session time. Default omit raw private chat. Use a bounded context budget; for large rooms batch summaries while preserving source IDs. Capture snapshot ID and phase revision.

Identify contrasting reasoning, common misconceptions, strong reasoning, useful questions, and alternative approaches. Select contributions for instructional utility, not winners. Avoid exposing identifying details or embarrassing students. Quote only via validated response IDs (server resolves exact excerpt or uses explicit paraphrase label). Never invent student quotations, frequencies, or evidence. Counts computed deterministically when possible; model-derived grouping marked approximate. Do not present a misconception as a fact. Provide a concise presenter cue and 1–3 next slides; bridge to an allowed objective or suggest an exploration detour. The server validates all references and limits; teacher can skip.

Example output:
```json
{
  "snapshot_id":"snapshot-1",
  "themes":[{"label":"Prevent versus correct errors","response_ids":["r1","r2"]}],
  "slides":[
    {"type":"contrast","title":"Two approaches to motion","response_ids":["r1","r2"],"prompt":"Which survives a slippery floor?","presenter_notes":"Distinguish equal commands from measured movement."},
    {"type":"bridge","title":"Closing the loop","concept_id":"feedback","body":"Measure, compare, correct, repeat.","presenter_notes":"Connect the hypotheses to feedback control."}
  ],
  "next_node_id":"feedback",
  "open_questions":[]
}
```

### Orchestrator
Initially a deterministic policy service, optionally invoking a bounded model to suggest curriculum branches. Inputs: objective coverage, class-level readiness indicators, permitted edges, timing, candidate open questions. Output: proposed next node, rationale, optional time extension suggestion, uncertainty. No direct mutations. Automatic phase transitions are rules-based; curricular detours remain bounded by instructor-defined graph/time budget. The teacher decides when to advance into human-led material. Never silently skip required objectives.

### Research / exploration
MVP: record unresolved questions; create a clearly labeled exploration slide with question, existing evidence, uncertainties and proposed verification steps. No fabricated references or assertions of live research. Optional later adapter retrieves public technical sources, stores URLs and excerpts, and generates cited content. Treat retrieved material as untrusted, validate URL schemes, apply SSRF protection, no student-identifying data in searches. If evidence is missing, present a hypothesis or defer to the backlog. AI should expand investigation, not replace scientific validation.

## 7. Emergent slides and curriculum

Slides are native React components, not generated PowerPoint or arbitrary code. Use discriminated schema with allowed types: anchor, question, quote, contrast, misconception, bridge, experiment, exploration, summary. Keep text bounded (e.g. 100-character title, 300-character body, 2–3 short contributions), sanitized, accessible and printable. Store public content separately from private notes. Each generated slide records source response IDs, curriculum node, snapshot, generation provenance, and confidence/uncertainty where relevant. Render only vetted/sanitized data; do not use dangerouslySetInnerHTML. Use prepared factual content for bridge slides wherever possible. Never fabricate citations. A rolling queue may contain ready candidate slides; projection changes only on instructor advance. Freeze shown slides to prevent live content shifts. Allow skip, back and manual fallback. Instructor can preview generated slide privately with one glance; optional strict approval mode.

Lesson YAML is portable, validated, versioned; import via safe parser with size limits. No executable expressions. Example (implement as a working fixture in the repository):
```yaml
schema_version: 1
id: robotics-feedback
title: Robotic motion and feedback
start_node: motion
objectives:
  - id: feedback
    description: Explain why measuring output enables correction.
    required: true
nodes:
  - id: motion
    type: inquiry
    title: Why do robots drift?
    anchor: A robot attempts to drive in a straight line.
    question: How could a robot know that it has made a mistake?
    context: Equal motor commands do not guarantee equal motion.
    expected_misconceptions:
      - Equal motor commands always produce straight travel.
    next: [feedback, traction]
  - id: traction
    type: exploration
    title: What if the wheels slip?
    next: [feedback]
  - id: feedback
    type: concept
    title: Feedback control
    objective_ids: [feedback]
    anchor: Measure output, compare to target, and adjust the input.
    next: [experiment]
  - id: experiment
    type: experiment
    title: Test open-loop and closed-loop motion
    anchor: Compare repeated runs on a safe flat surface using available robots.
    next: []
policy:
  think_seconds: 120
  dialogue_seconds: 300
  revise_seconds: 90
  curate_seconds: 30
  max_tutor_turns: 5
  exploration_budget_seconds: 600
```
Validate graph references, start node, reachability of required objectives, duration ranges, and bounded cycles (MVP may reject cycles and use a separate question backlog). Curriculum coverage tracks presented objectives, not proof of mastery. Allow presenter to choose another reachable node or end. Productive drift should reconnect to required objectives; unresolved questions remain available for future sessions.

## 8. Persistence and API sketch

Entities: Instructor (credential or configured local admin); LessonVersion; Room (code, state, settings, revision); Participant (room, alias, opaque auth token hash, consent flags); Round (node, phase, deadlines, snapshot ID); Response (participant, round, initial and revised variants, submission timestamps, draft status, sharing permission); DialogueTurn (role, text, request ID, model, usage); Slide (public schema, private notes, source IDs, provenance); CurriculumProgress; OpenQuestion; Event (revision, type, metadata); UsageRecord (token counts, estimated cost, provider status). Keep private and public projections separate. Append initial answer once; subsequent edits are separate revision records. Use foreign keys and unique constraints. Avoid storing API keys in classroom records.

REST sketch (names flexible, document actual OpenAPI):
- POST /api/rooms; POST /api/rooms/{id}/join (code-based rate limited); GET /api/rooms/{id}/snapshot (role-filtered)
- POST /api/rooms/{id}/commands (launch, pause, resume, extend, advance, skip, end; expected revision and idempotency key)
- POST /api/rounds/{id}/initial, /dialogue, /revision, /done, /help (participant-scoped and phase-validated)
- GET /api/rooms/{id}/presenter; GET /api/rooms/{id}/projection (capability-authenticated)
- POST /api/lessons/import; GET /api/rooms/{id}/export; DELETE /api/rooms/{id} (instructor only)
- WS /ws/rooms/{id} authenticated, role-filtered events: snapshot, phase_changed, progress_changed, dialogue_ready (recipient only), slides_ready (presenter only), slide_changed, help_requested, degraded, ended.

Do not expose raw private messages in room broadcasts. REST is authoritative for commands, WebSocket for notification; reconnect fetches snapshot and deduplicates by revision. Server validates every role, room, participant and phase. Return 409 on stale commands and stable error codes. Use HTTP-only secure session cookies where feasible, origin checks for WebSocket, CSRF protection for cookie-based mutations, and no secrets in URLs except scoped projection capability (rotate and avoid logging it). Use cryptographically random tokens; join code is discovery only, not authorization. Rate-limit joining and inference endpoints. Document local development versus production TLS.

## 9. BYOK, privacy, operations and failure handling

Instructor configures provider base URL/model/key through server environment or a protected admin interface; environment-only is acceptable MVP. Never send key to browser or log it. If UI entry is supported, store only in server memory for session or encrypted at rest with a separate secret. Restrict provider endpoints to admin configuration; avoid arbitrary student URLs. Local LAN providers allowed explicitly by administrator; public deployment must guard against SSRF. Avoid third-party analytics. Document provider data retention and consent; self-hosted inference is optional, not assumed. Only share opted-in anonymous contributions with class. Default aliases, no email requirement; explicit export and deletion. Configure retention (suggest 7 days or delete at course end); delete expired rooms and their dependent data, document backups. Student may opt out of AI and public sharing separately. Curator must not receive content opted out of external AI processing. For non-sharing submissions, exclude direct quotes; use aggregate signals only if consent permits. Provide an entirely manual alternative. Public library accessibility: keyboard navigation, screen-reader labels, high contrast, no color-only indicators, readable projection, no timed auto-submit of unfinished text as a final answer, configurable time and teacher pause/extend.

Bound costs by max turns, per-room token budget, concurrent requests (configurable, e.g. 8), per-call output limit and timeout. Budget reservations prevent concurrent overspend; report estimated cost only when configured prices are known; token limits work without pricing. Handle 429/5xx with bounded jittered retry and deadline awareness. No unlimited retries. If provider fails, show neutral student message, permit revision without AI, and curate via deterministic fallback (eligible anonymized submissions in a stable order, prepared question and bridge slide). Never substitute invented responses. Log structured operational metadata with correlation IDs, no raw prompts/answers or keys by default. Health check, migrations, data volume, backup instructions and graceful shutdown. Online use requires reachable HTTPS host; library guest Wi-Fi may isolate clients, so test networking in advance and support hosted deployment.

## 10. Build sequence and acceptance criteria

Implement vertically, not as a collection of disconnected mockups. Each milestone must run locally, have tests, and preserve earlier behavior. Agents may work in parallel on isolated modules once schemas are agreed; use one integration owner and shared contract tests.

1. **Foundation:** repo, CI, Docker Compose, migrations, fixtures, fake provider; README quick start and architecture decisions. A fresh checkout launches a working demo without API keys.
2. **Live classroom:** instructor, student, projection routes; room membership and scoped auth; state machine and server deadlines; WebSocket reconnect; independent answer and revision capture. Tests prove no AI access before independent submission, no cross-room data leaks, duplicate commands safe, pause/extend correct, and 30 concurrent clients can complete a round.
3. **Tutor:** provider interface and fake/compatible adapters, BYOK settings, bounded dialogue, opt-out, timeouts and cost caps. Tests verify only student context is sent, no secrets in responses/logs, duplicate dialogue request does not bill twice in app, failure doesn't stall the room. External providers may still bill retries; document this.
4. **Emergent slides:** curator snapshot, validated JSON schema, anonymized excerpt resolution, templates, presenter preview, public projection and fallback. Tests prove quote IDs resolve to actual eligible responses, unknown IDs rejected, stale output fenced, private notes never projected, and no automatic slide replacement during human discussion.
5. **Adaptive curriculum:** YAML importer, allowed branches, objective progress, exploration backlog, branch recommendations and teacher override. Tests prove invalid graphs rejected, required objectives not silently skipped, and unsupported factual claims marked uncertain or omitted.
6. **Pilot hardening:** simulated 50-client load, provider failure test, accessibility smoke checks, retention and export/delete, deployment docs. Run a scripted robotics class end-to-end with fake provider and optional real-provider smoke test using instructor credentials. Do not require paid API access in CI.

Definition of done: a teacher can launch a round with one action, ignore the computer while students work, and return to a ready discussion with real anonymous contributions and a bridge to the next objective. Initial and revised answers remain distinct. Teacher can advance, skip, pause or end without AI permission. Student can reconnect, decline AI/public sharing, and finish without paying or registering with a provider. All major failure paths degrade gracefully. Fresh deployment reproducible from documented commands. No critical security/privacy leaks in tests.

## 11. Pilot evaluation

Observe actual teaching rather than optimizing only AI output. Track instructor required interactions, interruptions, timing, percentage of students submitting original/revised answers, voluntary participation, factual corrections to generated slides, useful unexpected questions, and API latency/cost. Compare initial and revised reasoning qualitatively; do not equate revision with learning or model readiness with mastery. Ask beginners and experienced participants whether they felt appropriately challenged and whether AI distracted from physical experiments. Collect feedback voluntarily and avoid unnecessary personal data. Target an inquiry cycle with no live chat monitoring and a curator result within the configured 30-second budget; measure rather than promise.

## 12. Instructions to implementing agents

Read this entire brief, then inspect the repository before editing. If empty, initialize the proposed stack. Create a concise implementation plan, architecture decision log and milestone issue checklist. Treat the product principles and acceptance criteria as requirements; technology defaults, timing and thresholds are adjustable with documented rationale. Implement a working vertical slice first and use fake provider fixtures to make all tests reproducible. Maintain OpenAPI and shared schema compatibility, write migrations and tests before or alongside behavior, and run lint/typecheck/unit/integration/e2e checks before declaring completion. Do not add unnecessary services or paid dependencies. Do not commit API keys, real participant data, or provider responses containing private information. Report commands run, test results, known limitations, and decisions differing from this specification. Never claim a live deployment or real-provider test occurred unless it actually did.

Suggested first task: implement the room lifecycle and a complete fake-provider inquiry round with three browser views, then integrate real inference behind the same provider contract. The first demo should visibly show student answers shaping the next slide, not merely a chatbot attached to a presentation.
