# Architecture decisions

Decisions made while building the first vertical slice. Where one differs from the [MVP specification](emergent-instruction-mvp.md), the reason is recorded here, as §12 of the spec asks.

## ADR-1: A modular monolith with a single worker

FastAPI serves the REST API, the WebSocket and the built frontend from one process. SQLite runs in WAL mode. The WebSocket hub, the rate limiter and the per-room locks all live in memory. To scale horizontally, those three need a shared bus and shared coordination (for example Redis), and SQLite needs to become Postgres. A library class of 30–50 students is well within one worker. The load script ran 50 simulated students through a full round on one laptop.

## ADR-2: The deterministic engine owns every transition

`backend/app/services/engine.py` is the only code that changes room state.
- Every mutation takes the room's `asyncio.Lock` and runs in one DB transaction.
- Instructor commands carry `expected_revision`. A stale revision gets a 409. A repeated `idempotency_key` replays without applying the command twice.
- A scheduler ticks every 0.5 s. It ends phases at their deadline, or early once everyone is finished and the minimum time has passed. After a restart it picks up active rooms and settles any overdue phases.
- AI output is advisory only:
  - Tutor replies are stored as dialogue turns.
  - Curator output becomes *candidate* slides.
  - The projection only changes when the instructor advances.
  - A curation result that arrives after the phase or snapshot has changed is discarded. A test covers this.

## ADR-3: Notifications over WebSocket, state over REST

WebSocket events are only "something changed" signals. On every event or reconnect, the client re-fetches its role-filtered snapshot. That makes reconnect trivial and means private data never goes out in a broadcast.

## ADR-4: Bearer tokens instead of cookies (deviation)

The spec suggests HTTP-only cookies "where feasible". The MVP uses opaque bearer tokens kept in `localStorage`, one per room and role. The server stores only SHA-256 hashes. Because there are no cookies, there is no CSRF surface. The tradeoff is that an XSS bug could read a token. That is mitigated because slides are rendered from structured data as React text nodes, with no `dangerouslySetInnerHTML` and no generated HTML.
- The projection capability travels in the URL **fragment** (`/p/{room}#key=…`), so it never reaches server or proxy logs.
- WebSocket auth is the first message on the socket, never the URL.
- The WebSocket rejects cross-origin connections.

## ADR-5: Endpoint shapes (deviation)

- Students join by code with `POST /api/join`, because they know the code, not the room id. The code is only for finding the room. The join returns an unguessable token.
- Participant actions are scoped to the caller: `POST /api/rooms/{id}/me/act/{action}` and `/me/dialogue`, `/me/help`, `/me/consent`. Each body carries `round_id`, so a stale tab can't write into a new round.
- The live OpenAPI document is at `/docs` and `/openapi.json`.

## ADR-6: Consent and what the curator sees

Each student sets two flags independently: **AI tutor** and **anonymous sharing**.
- The AI curator receives only responses whose authors allowed both. Text from anyone who opted out of AI is never sent to a model.
- The deterministic fallback uses no AI, so it may quote anyone who allowed sharing.
- Anonymous labels ("Response A") come from a hash of snapshot id and participant id, so they can't be mapped back to join order.
- The model never writes quotations. It cites snapshot-local ids (`r3`), and the server inserts the exact excerpt. Unknown ids reject the whole output, and the room falls back.

## ADR-7: Bridges use prepared content

When the curator bridges to a lesson node, the slide body is the lesson's own `anchor` text, not model output. Generated text is used only if the node has no anchor, and the slide is then marked "AI-written summary; check before relying on it".

## ADR-8: Honest fake provider

`providers/fake.py` is deterministic text heuristics over real responses, not a model:
- the most contrasting pair by word overlap
- expected misconceptions matched by keywords
- question sentences become open questions

It goes through the same validation as a real provider, and the UI labels it "offline demo helper". It lets a fresh checkout run a convincing demo with no keys, and keeps CI free of paid APIs.

## ADR-9: Inference adapter

The adapter speaks the OpenAI chat-completions API, with `response_format: json_object`:
- One malformed output is retried, within the deadline.
- 429 and 5xx responses get bounded, jittered backoff.
- There is a global concurrency semaphore and a per-room token budget.
- The tutor and curator can use different models.
- The key comes only from the server environment and never reaches the browser or the logs. A test checks this.
- Note: upstream providers may still bill for retried requests.

## ADR-10: Knowledge scan (CR-001 slice 1)

- **Placement.** SCAN runs between THINK and DIALOGUE, only on inquiry nodes with an enabled `knowledge_scan` rubric and when `policy.knowledge_scan_enabled` is on. Nodes without a rubric keep the MVP phase graph unchanged (AC-13); tests run against a rubric-free fixture by default.
- **What gets assessed.** Only *submitted* initial answers from AI-consenting participants. Abstained and missing answers are never scored and get no row. Opted-out answers are frozen with `reason=ai_opt_out` but never sent. The model sees snapshot-local ids (`a1`…), never aliases or participant ids.
- **Trust boundary.** Assessor output is rejected wholesale if the snapshot id or rubric version mismatches, or if any answer id is unknown or duplicated. An unknown or duplicated concept id makes that answer unassessed. Any supported, partial or misconception claim whose excerpt cannot be found verbatim in the answer (after normalizing whitespace, case and quotes) is downgraded to `uncertain`. Missing concepts become `uncertain`. Counts are always computed from these rows, never taken from the model.
- **Deadline.** Answers go out in concurrent batches of 12. When `scan_seconds` runs out, the tick marks the scan `timeout` and the round moves on. Results that arrive late are stored, but they appear only on the presenter card and in a later reveal candidate, never as a sudden change on screen. `advance` or `skip_ai` during SCAN marks it `skipped`, and late results are discarded.
- **Public reveal.** It uses only answers whose authors kept `aggregate_consent`. Below `min_public_group_size` it shows a qualitative prompt only. Bands are merged into adjacent buckets that partition every answer, each holding at least `min_public_band_count`, so no small cell can be recovered by subtraction. Concept status is shown as text as well as colour. A misconception is never hidden because someone else got the concept right (`mixed`).
- **Withdrawal.** Changing consent rebuilds or discards an unpublished reveal candidate. Slides already shown stay frozen.
- **Tutor focus.** In DIALOGUE the tutor gets the descriptions of concepts *this student's own* answer did and did not show, so it can steer with questions. Peers' data never reaches it.
- **Facilitator as participant (CR1-01).** One linked participant identity per room, created or re-issued from the presenter view. Re-issuing invalidates the old token. It is excluded from the "everyone's done" early-advance checks, so it can never hold up the room. It holds no instructor powers.
- **Offline fake assessor.** It matches keywords against stemmed concept text and always cites verbatim sentences. It is labelled as a heuristic in `uncertainty` and in provenance (`fake:fake-assessor`).

## ADR-11: Strategy registry and the help ladder (CR-002 slice 1)

- **Registry.** The registry is a fixed allowlist in `app/domain/strategies.py`. Lessons set `policy.strategies.overrides.<known id>.enabled` and `max_scaffold_level`, and nothing else: an unknown id or extra key fails validation. `independent_draft` and `revision` are required and cannot be disabled. `peer_route`, `exit_reflection` and `challenge_ai` are registered but have no behaviour until later slices. A model can only *suggest*. The server drops slide types and move tags whose strategy is disabled (`misconception` needs `culture_of_error`, `show_call` needs `public_reasoning`, the knowledge reveal needs `collective_reveal`). If nothing permitted is left, it falls back to the simple slides.
- **The ladder is decided on the server.** `next_scaffold()` is deterministic and uses the previous tutor turn's level and strategy, the learner's button (`hint`, `explain_basics` or `harder`), signals that the learner is stuck, a substantive reply, and readiness or own-scan focus. It does not climb one rung per message. The model gets the level and guidance as advice. Level and strategy are stored per tutor turn, with no private text in those fields. Learners never see them.
- **Screens down.** `room.quiet` is the presenter's toggle, and DISCUSSION counts as quiet while `human_discourse` is on. Dialogue requests then fail with `409 quiet_mode` *before* any model call. Help requests are never silenced. Launching a new inquiry clears the toggle; that launch is the "authorized resume". The timer is not paused, so pause it separately if needed.
- **Retrieval.** `type: retrieval` nodes create `Round.kind = "retrieval"`. After THINK (and SCAN if a rubric is present) they go straight to CURATE. No tutor, no reflection prompts, no REVISE. `skip_ai` in THINK goes straight to CURATE. `retrieval_kind` (transfer or delayed) and `revisits` are labels for later analysis. Nothing links people across sessions.
- **Show Call.** A `show_call` slide takes exactly one snapshot id. The server inserts the verbatim anonymous excerpt; the ids are checked against the consent-filtered snapshot like every other quoted slide.
- **Not done in this slice:** an end-of-session REFLECT phase or exit ticket, comprehension pulses, voluntary invitations and peer routing (CR-001 slice 3), and reciprocal challenge moves (CR-002 slice 5).

## ADR-12: Dispositions and the virtual classroom (CR-004 slice 1)

- **Dispositions are a separate column, not new statuses.** `initial_status` keeps its meaning (`draft`, `submitted`, `abstained`), so every existing gate and count still works. `initial_disposition` records the intent: `answered`, `uncertain`, `insufficient_information`, `question_unclear`, `premise_challenged` or `pass`. A disposition with text counts as submitted; without text it counts as abstained. `abstain_initial` is the legacy name for `pass`. The server sets `not_submitted` on unsubmitted drafts when THINK closes. Revisions get `revised_disposition`: `changed`, `retained`, `undecided` or `pass`. Migration 0004 backfills from the old statuses and infers nothing new.
- **What gets scored.** Only `answered` and `uncertain` go to the knowledge assessor. The other dispositions are counted (`not_scored`, plus the `dispositions` breakdown) and never banded, so a premise challenge can't come out as "Fresh explorer". The tutor and the curator receive the disposition, and the prompts say these are contributions, not errors.
- **Facilitator exposure.** An answer from the facilitator's participant identity is stamped `exposure = facilitator_prepared` and left out of the scan's baseline (`facilitator_excluded`). It is not proof of independence either way; it records that they'd seen the lesson notes.
- **Vocabulary.** User-facing text says facilitator, participant and session. API and database names (`instructor_token`, `role: "instructor"`, the `/s/` route) stay as they are, so nothing needs a migration just to rename things (CR-004 §3).
- **The virtual classroom is test-only code under `backend/simulation/`.** It builds the production app in-process with an injected virtual clock, a temporary SQLite database and a recording wrapper around the AI adapter. Virtual clients use only the public HTTP API with their own tokens. Hidden persona state and observer-only reference data never leave the controller. The observer proves this by searching every recorded model input for a canary string and the persona ids, and a test injects a leak to show the check catches it. There is no simulation-control endpoint in the app.
- **Personas vs scenarios.** The catalog (15 personas from §8.2) holds topic-independent actor dials and consent defaults. Topic knowledge, forbidden terms, misconceptions and scripts live in each scenario, so the same personas work for any subject. Using a forbidden term is recorded as a `persona_fidelity_failure`, and the transcript is left unedited.
- **Hard failures vs metrics.** Phase-sequence errors, hidden-state leaks, THINK-phase visibility leaks, unconsented quotes on slides and 5xx responses fail the run whatever the metrics say. Leakage and repair are string or script proxies reported as `uncertain` findings for a human to review.
- **Real models under test.** `--provider openai` swaps the fake adapter for the configured OpenAI-compatible model. The actors stay scripted. The first run against a local Qwen (llama.cpp) found 7–8 of 28 tutor replies rejected for a missing `mode`. The cause was the adapter replaying earlier tutor turns as `{"message": ...}` only, which the model then copied. Earlier turns are now replayed with `mode` and `readiness`, and the rerun had 0 of 30 rejected. Generic `EI_AI_EXTRA_BODY` carries server switches such as `enable_thinking: false`; it cannot override `model`, `messages` or `response_format`.
- **Model I/O logging.** The adapter has an optional per-attempt hook that records the messages sent and the raw reply, including rejected replies with their validation errors. Simulation runs always save it. Production saves it only with `EI_AI_IO_LOG`, because it duplicates participant text outside room retention and deletion. Accepted tutor questions and replies were already stored per room as `DialogueTurn`.
- **Not done in this slice:** LLM-driven actors and experiments (`--live` refuses to run), replay/compare, held-out scenario sets, courses and rotation (M2), and the claim ledger (M3).

## ADR-13: Model pool and blind assignment (CR-002 slice 2)

- **The pool is server configuration, not lesson content.** `EI_MODEL_POOL_FILE` points at a YAML file of providers (endpoint, where the data goes, a plain-language disclosure) and model entries (weight, concurrency, optional participant cap and per-room token cap). Keys are referenced by environment-variable *name*; a key-shaped value is rejected. Validation rejects duplicate ids, unknown providers, non-http(s) endpoints, hosts outside `allowed_hosts`, and `extra_body` that tries to set `model`, `messages` or `response_format`. See `deploy/model-pool.example.yaml`.
- **One-model compatibility.** Without a pool file, the existing `EI_PROVIDER` settings become a one-entry pool (`legacy`). Every pre-pool test passes unchanged, and a single model is reported as `single_model`, never as a blind comparison.
- **Assignment.** At launch, each consenting participant gets a model for the whole inquiry round. Targets come from largest-remainder apportionment by weight, and a capped model's overflow is re-apportioned by weight among the rest. Most-constrained participants (local-only) are placed first. With rotation on, a different model from last round is preferred when the counts allow. The algorithm is a pure function seeded by the round id, and the result is persisted (`model_assignments`), so reconnects and restarts don't reshuffle. Equal weights differ by at most one (tested for 1–30 participants). Retrieval rounds get no assignment. Someone who turns AI on mid-round is assigned on first use (`policy = late`).
- **Privacy choice.** Join and consent accept `ai_scope = any | local`. A local-only participant is only ever routed to `destination: local` models, failover included. If the pool has no local model they get reflection prompts and a note, not a cloud call. Narrowing the scope mid-round drops an assignment the new scope doesn't permit.
- **Blind by default.** Participants see "Classroom AI" (or a per-round pseudonym such as "AI Heron" with `identity: pseudonym`). Model ids never appear in participant, projection or presenter snapshots; the presenter gets counts only, so the person leading discussion isn't nudged by which model helped whom. Model ids appear only in the facilitator export and `GET /api/admin/model-pool` (redacted: no keys, no env var names, gated by the instructor key when one is set).
- **Failover is bounded.** With `failover: pool`, a failed tutor call (or an exhausted per-model token cap) moves the learner once per round to the least-loaded other model their scope permits, and the same request is retried there. A system turn tells the learner, `switched_from`/`switch_reason` are recorded so the pairing can be excluded from clean comparisons, and the presenter sees a degraded note. A second failure doesn't switch again. `failover: manual` never switches.
- **Roles and budgets.** `roles.curator` (slide preparation, the synthesis role) and `roles.assessor` (knowledge scan) name pool models; usage rows record the pool entry for every call. `budget.synthesis_reserve_tokens` is held back from tutoring so slide preparation always has room. Each model has its own concurrency semaphore in addition to the global one.
- **Provenance without fabrication.** Migration 0005 adds the table and nullable `pool_model` columns with no backfill: earlier rounds keep unknown provenance (AC2-01).
- **Not in this slice:** the end-of-round model reveal (slice 5 may start with aggregate aliases), per-model comparators and the H/A/H+A corpus (slice 3), cost rates and price reporting (tokens only, so cost is never reported as zero), voluntary familiarity blocks (CR2-16), and the fixture-based quality check a model must pass before enabling (§11.2).

## Not yet implemented

- **Playwright e2e:** the three-view flow has been verified by hand in a real browser, but not automated. API-level end-to-end tests cover the same rules.
- **Curator precompute during REVISE:** the spec allows it as an option. Curation starts at CURATE.
- **Streaming tutor replies:** replies are non-streaming, with a pending state in the UI.
- **Admin UI for provider settings:** settings are environment-only, which the spec accepts for the MVP.
- **Research adapter:** this is a stretch goal in the spec. Exploration slides and the open-question backlog exist; no external lookup happens.
- **Manual late-joiner admission:** late joiners observe and join the next round.
- **CR-002 slices 3–6:** per-model comparators with the H/A/H+A corpus, frontier synthesis, reciprocal reasoning and challenges, and hardening. CR-002 replaces CR-001's single comparator with one per model, so CR-001 slice 2 is folded into CR-002 slice 3.
- **CR-001 slices 2–5:** the comparator, human routing and invitations, curriculum adaptation from scan results, reflection snapshots, and their hardening. Assessment currently runs on initial answers only (`stage="initial"`).
- **Strict approval mode:** generated slides are always previewed before they can be shown, but there is no extra approval step.
