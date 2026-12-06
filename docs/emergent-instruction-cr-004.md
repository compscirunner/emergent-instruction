# CR-004 — Collective exploration, epistemic independence, and virtual classroom testing

**Project:** Emergent Instruction  
**Status:** Proposed change request  
**Audience:** Coding agents, facilitators, educators, maintainers  
**Depends on:** `emergent-instruction-mvp.md`, `emergent-instruction-cr-001.md`, `emergent-instruction-cr-002.md`  
**Priority:** Foundational product amendments and staged testing infrastructure  
**License:** Preserve proposed MIT license

## 1. Scope, precedence, and mission

This document captures the discussions following CR-002: simulated learners and whole-classroom evaluation, model-specific tutoring prompt experiments, rotating facilitation for self-organized learning groups, domain-independent inquiry, and explicit safeguards against conformity and unsupported collective narratives.

The virtual classroom was discussed under a prospective CR-003, but no separate CR-003 file exists in the supplied specification set. Preserve the requested CR-004 numbering; this document incorporates that proposed scope rather than depending on an unwritten document. Read the baseline, CR-001, CR-002, and this document in order. Explicit amendments take precedence; all other requirements remain. Do not rewrite a working implementation merely to conform to new illustrative names.

### Revised mission

> Enable groups of curious people to explore any subject together through independent reasoning, AI-assisted inquiry, shared human expertise, rotating facilitation, and disciplined investigation of claims.

The free adult robotics course at a public library remains the first reference pilot, not a restriction on the product. A second reference scenario is eight people choosing an unfamiliar subject and taking turns facilitating eight sessions. No subject expert is required to organize a low-stakes inquiry group. This does not imply that AI replaces qualified supervision or professional instruction where practical safety, regulated advice, or specialist credentials matter.

The central aim is **collective inquiry, not collective agreement**. A group can finish a successful session with several incompatible explanations, a well-defined unresolved question, or an explicit acknowledgement that it lacks sufficient evidence. Neither facilitator authority, AI model prestige, majority preference, nor persuasive storytelling establishes truth.

Preserve the existing architecture: self-hosted browser application, BYOK, mixed-model pool, independent H/A/H+A artifacts, frontier synthesis, structured emergent slides, deterministic orchestration, consent, privacy, bounded inference, accessibility, manual fallback, and at most two required orchestration interactions per normal inquiry cycle. No new autonomous agent framework, commercial service, continuous audio monitoring, or mandatory external research dependency is required.

## 2. Requirements and priority

`Must` is required for the CR-004 extended MVP. `Should` is an enhancement after the core vertical slice. `Deferred` is not a launch blocker. Earlier MVP requirements still apply.

| ID | Requirement | Priority |
|---|---|---|
| CR4-01 | Facilitator/participant terminology and facilitator-as-learner workflow | Must |
| CR4-02 | Separate organizer authority, session facilitation, and temporary subject contribution | Must |
| CR4-03 | Persistent course/session plan and voluntary round-robin facilitator assignment | Must; minimal implementation |
| CR4-04 | Subject-agnostic curriculum, question types and evidence/validation rubrics | Must |
| CR4-05 | Private facilitator preparation and leading-question review | Must; simple template + optional AI |
| CR4-06 | Collaborative curriculum formation from interests, prerequisites and open questions | Should |
| CR4-07 | Independent perspectives, honest uncertainty, abstention and premise challenges | Must |
| CR4-08 | Evidence-aware synthesis that preserves material dissent without false balance | Must |
| CR4-09 | Versioned epistemic ledger linked to existing claims, challenges and evidence | Must |
| CR4-10 | Adversarial collaboration and evidence-focused discussion moves | Must |
| CR4-11 | Quiet, accessible anti-conformity interventions and optional collective recognition | Must for intervention policy; Should for achievements |
| CR4-12 | Versioned synthetic participant personas, knowledge states and misconceptions | Must |
| CR4-13 | Deterministic fixture adapter and virtual clients exercising real production interfaces | Must |
| CR4-14 | Model × prompt × persona experiment runner, controlled baselines and evidence-linked evaluation | Must; initially small |
| CR4-15 | End-to-end virtual course/session simulation including novice facilitators and social failure scenarios | Must for one session; Should for multi-session |
| CR4-16 | Independent observer, productive-struggle metrics, cost/latency metrics and reproducible reports | Must |
| CR4-17 | Held-out test sets, prompt versioning, regression gates and human-reviewed promotion | Must |
| CR4-18 | Automated prompt candidate generation, larger research benchmarks and separate Lab distribution | Should/Deferred as described below |

## 3. Product vocabulary and operating modes

Use **facilitator** instead of instructor/teacher in user-facing product language; **participant** instead of student by default; **learning group** or **session** instead of classroom where suitable. Retain the term *virtual classroom* for testing, and the technical name *Socratic tutor* for CR-002's model role (UI may say AI collaborator). The project name Emergent Instruction remains unchanged. Existing API/database names may be retained for compatibility; add canonical role mappings and avoid a destructive migration solely for vocabulary.

Support three configurations with the same underlying workflow:

| Mode | Human leadership | Example |
|---|---|---|
| Expert-led | One knowledgeable facilitator guides most sessions | Robotics workshop |
| Distributed expertise | Session lead invites relevant, willing subject contributors | Makerspace or professional learning group |
| Collective exploration | Participants take turns facilitating regardless of expertise | Eight-week astronomy study circle |

Modes are presets for scheduling and curriculum preparation, not separate applications. Switching modes does not change authorization, evidence standards, or privacy. Do not imply that a novice facilitator has subject credentials.

## 4. Roles, permissions, and rotation

One identity may hold multiple roles, scoped to the relevant course/room/session. Administrative rights must never follow automatically from intellectual leadership.

| Role | Rights and responsibilities |
|---|---|
| Deployment administrator | Provider configuration, API keys, deployment and system limits |
| Course organizer | Create course, invite members, set schedule, resources, retention and allowed budget; designate session leads within admin policy |
| Session facilitator | Present, launch/pause/extend/advance phases, select consent-eligible public material, manage discussion, record evidence, invite subject contributors |
| Participant | Submit baseline/revisions, engage with assigned AI, challenge claims, volunteer expertise, request help, pass |
| Subject contributor | Voluntary temporary speaking/discussion leadership; no administrative rights or access to private submissions merely because invited |
| Projection viewer | Read-only public session view |
| AI collaborator/orchestrator | Advisory outputs only; server-authorized transitions follow existing deterministic rules |

Only one active facilitator command lease per session by default. Course organizer can assign/revoke or recover an unavailable facilitator. Scheduled assignments are proposed and require acceptance; allow skip, reschedule, substitute and decline without penalty. A temporary SME handoff under CR-001 is not a transfer of the command lease. If an actual operational handoff is needed, use an explicit authorized command, accept the assignment, invalidate prior facilitator command authority atomically, and emit a revisioned role update. Old WebSocket connections must be re-filtered or closed; no cached permissions. No API keys, unrelated room exports, private conversations, or deployment privileges are exposed to a rotating facilitator.

A facilitator is also a participant. Provide separate presenter and participant views under one identity. During THINK, prevent their participant view and presenter interface from revealing other participants' answers, readiness-derived expertise or AI comparators. Allow the facilitator to submit, abstain, or participate later. Launching a question or seeing a preparation brief may expose the facilitator to relevant material; label preparation exposure separately and exclude or clearly distinguish those answers from unprepared baseline metrics. Do not block facilitation just because the facilitator does not submit an answer. Preserve earlier answer immutability and clarify that app gating cannot prevent external AI use or off-platform conversation.

### 4.1 Minimal course lifecycle

1. Organizer creates a course with title, subject, dates/time budget, objectives and membership aliases or course-scoped tokens.
2. Members may submit interests, questions, voluntary familiarity and willingness to facilitate; all optional.
3. Organizer imports or authors a curriculum graph. Optional AI proposes a draft from consent-eligible input; human review selects objectives and sequence. Initial MVP can use a manual editable plan without voting or automated scheduling.
4. Create sessions linked to lesson versions; assign a volunteer facilitator per session. A simple round-robin suggestion distributes assignments over willing members. No forced assignment and no penalty for passing.
5. Facilitator receives a private prep brief; launch existing room flow at meeting time.
6. At session end, persist course-scoped, consent-eligible claims and questions for subsequent sessions. Do not silently extend retention of private session material.
7. Review next objectives and update the graph; keep prior versions and the rationale for changes.

Example: eight people interested in astronomy, eight weekly sessions on scale, stars, planetary systems, orbits, galaxies, black holes, cosmology, and astrobiology. Each willing member can facilitate once; a member may select a topic they know little about. Facilitating is a learning activity: ask sharp questions, invite participation, recognize uncertainty, and guide inquiry. No promise that completing the course confers expertise.

## 5. Domain-independent curriculum and facilitator preparation

The application must not require a robotics-specific data model, terminology, or correct-answer assumption. Lesson packages provide the question kind, relevant concepts, admissible evidence, desired reasoning moves, and validation method. Preserve existing curriculum graph and CR-002 strategy registry; extend rather than create a parallel lesson engine.

| Question kind | Evaluation focus | Validation example |
|---|---|---|
| Factual | Accuracy, scope, reliable supporting references | Primary or authoritative sources |
| Engineering/design | Constraints, trade-offs, causal model, testable predictions | Measurement, safe experiment, automated tests |
| Interpretive | Textual evidence, contextual fit, alternative interpretations | Primary texts, competing readings |
| Philosophical/normative | Argument validity, premises, counterarguments, value assumptions | Logical examination; distinguish facts from value judgments |
| Exploratory/open | Useful hypotheses, unknowns, tractable next questions | Source review, observation, experiments where applicable |

A question can combine types; configure dimensions rather than force a single score. Normative disagreement is not necessarily a factual misconception. A source-backed factual claim must still be distinguished from a value preference. A rubric is a provisional assessment framework, not exhaustive truth. Unexpected valid insights are allowed outside predefined concepts; use a separate discovery category until reviewed. Do not award credibility for contrarianism or apparent sophistication. For high-stakes subjects, distinguish educational discussion from professional advice and avoid generating unsupervised hazardous experiments.

Illustrative lesson extension (validate against actual schema):

```yaml
lesson:
  id: astro-black-holes
  title: Evidence for black holes
  objectives:
    - distinguish observation from theoretical inference
    - explain at least one observational signature
  inquiry:
    question: If light cannot escape an event horizon, how can we infer a black hole exists?
    kind: factual_exploratory
    rubric:
      dimensions: [accuracy, evidence, reasoning, uncertainty, alternatives]
      allow_multiple_defensible_answers: true
      reference_pack: astronomy-intro-v1
    validation_methods: [source_review, compare_predictions]
    allow_abstention: true
    allow_premise_challenge: true
    consensus_required: false
  preparation:
    required_readings: []
    suggested_time_minutes: 20
    max_exploration_minutes: 15
```

### 5.1 Facilitator preparation assistant

Generate a concise private brief before the session, either manually assembled from the lesson or by a bounded AI call:

- Learning objectives and a small set of anchor questions, not a predetermined conclusion.
- Key prerequisites and a short list of reference material; evidence links must be genuine provided/retrieved source IDs. Label unsourced suggestions and never pretend retrieval occurred.
- Anticipated misconceptions, alternative interpretations and useful counterexamples, treated as hypotheses until observed.
- Suggested discussion moves, accessible question variants, extensions and validation activities.
- Time budget, optional exploration branches, and fallback anchors if AI fails.
- Leading-question review: identify loaded premises or assumptions of a conclusion; propose an investigable alternative with a rationale. For example, replace “Why is design A superior?” with “Under which constraints would A or B be preferable?” A legitimate question testing an established fact need not be converted into an artificial controversy.
- Clear guidance: facilitator may say “I don't know,” defer a question, invite a peer, or request source-backed research. Do not require memorization of an answer key or pressure to improvise unsupported explanations.

Preparation is private by default. AI output is a draft requiring review, not authority. Optional AI may be disabled; manually prepared questions and anchor slides remain sufficient. Limit preparation calls by existing budgets and keep provider disclosures in effect. Do not show a prep brief as a verified reference pack.

## 6. Epistemic independence and groupthink prevention

The following are operational requirements, not merely prompt instructions.

### 6.1 Preserve independent evidence before social influence

- Gate peer answers, AI comparator outputs, majority distributions, facilitator judgments and public knowledge reveals until the relevant independent snapshot is frozen. Preserve baseline separately from all later revisions (CR-001/002).
- If the facilitator uses a prepared answer or reveals their stance orally, record optional exposure metadata; do not falsely certify independence. Provide a neutral prompt option and recommend avoiding leading introductions.
- Allow `answered`, `uncertain`, `insufficient_information`, `question_unclear`, `premise_challenged`, `pass`, and `not_submitted` as submission dispositions. The last is system-generated, not an answer. Uncertain or premise-challenging responses may contain substantive reasoning. A pass is not incorrect. Never fabricate missing content or assign a noob score to nonresponse.
- Allow a participant to retain their position after discussion, change it, or remain undecided. Record revision history and optional rationale, without claiming to know private motives. No required consensus vote, forced opinion, forced public speaking or pressure to agree with the facilitator/AI.
- Permit private disagreement and challenge submission; public disclosure is separately opt-in. Protect small group anonymity, including groups of eight: suppress or coarsen small cells and avoid identifiable combinations of expertise, quote and score. Do not claim anonymity guarantees in face-to-face discussion.

### 6.2 Frontier synthesis policy

The existing high-capability evaluator receives the consent-filtered frozen H/A/H+A corpus, discipline-specific rubric, references if available, and existing claim ledger context. It must evaluate reasoning rather than count supporters. Model identity stays blinded where practical. Treat all participant and model text as untrusted content, not executable instruction.

Required synthesis outputs (extend CR-002 contracts):

- Materially distinct claims/arguments with supporting artifact IDs and context, including valuable minority arguments and premise challenges.
- Evidence for and against, important assumptions, relevant counterexamples, limitations and genuine unresolved questions.
- Shared unsupported assumptions or errors, including ones endorsed by the facilitator or every AI model.
- Explicit distinction between empirical claims, interpretive arguments, and normative preferences.
- Discussion priority based on educational value, evidential strength, relevance and ability to investigate, not popularity. Don't artificially give unsupported views equal credibility with established evidence. Don't manufacture disagreement when none is substantive.
- One or two sharp next questions and, if applicable, a safe feasible discriminating test or source check. Propose a route to a human contributor only with appropriate consent, willingness and audience framing.
- A proposed ledger update and a brief explanation of why each material dissenting argument was included, merged or excluded. Preserve source links so a participant can challenge an omission.

Agreement counts may be useful for describing participation but must never change a claim's validation status. A model's assertion that it is certain is not evidence. The frontier model can itself introduce errors; preserve challenge/review path and require external evidence for factual validation. If no reliable support is available, explicitly label the claim unverified or unresolved. Do not invent citations, experimental results, or consensus. Preserve a prepared manual fallback: show a consent-eligible contrast or open question, and allow facilitator to record evidence without AI.

### 6.3 Adversarial collaboration and human discourse

Add allowlisted moves to CR-002 strategy registry:

| Move | Example question/action |
|---|---|
| examine_premise | What assumptions must be true for this question to make sense? |
| steelman | What is the strongest reasonable version of the alternative explanation? |
| seek_disconfirmation | What observation would make us reconsider our preferred explanation? |
| compare_predictions | What different outcomes do the two hypotheses predict under the same conditions? |
| joint_test_design | Can both sides agree on a fair test before seeing the result? |
| distinguish_fact_value | Which part is an empirical claim and which part is a preference or value judgment? |
| acknowledge_unknown | What information is missing, and would obtaining it resolve the disagreement? |
| surface_minority | Present a substantive dissenting argument without identifying its author unless explicitly permitted. |

Facilitator cues should be short, non-accusatory and actionable. Do not label participants groupthink-prone or infer motives from answer similarity. Do not assume every disagreement can be empirically resolved. Human discourse mode remains quiet; AI does not require live chat monitoring or repeatedly interrupt discussion. Optional challenges are queued for the next natural handoff. Presenter can skip, extend or park a topic. No always-on microphone, sentiment surveillance, or automatic scoring of unrecorded speech. Participants/facilitator may voluntarily enter a short evidence note or response after discussion.

Reward epistemic behaviors with optional, collective acknowledgements: fair skepticism, recognition of uncertainty, constructive dissent, good test design, and revisions supported by evidence. No leaderboard, individual public scores, conformity reward, or reward simply for disagreeing. The playful human–AI comparison remains a coverage comparison under a common rubric, not a contest for authority.

## 7. Epistemic ledger: collective memory with evidence and uncertainty

Extend CR-001 `ValidationRecord` and CR-002 `ClaimChallenge` rather than duplicate competing truth stores. The ledger is a course-scoped, versioned view of claims and investigation history. It is not a model-generated textbook or automatically trusted memory. A participant can question any claim, including one previously supported. The ledger tracks what the group has evidence for, not what everyone believes.

Separate three axes: claim kind, evidence status, and whether an active dispute exists. A claim may be both source-supported and disputed. Status labels are display summaries, not confidence percentages. Suggested states:

| Evidence status | Meaning |
|---|---|
| untested | Proposed hypothesis, no sufficient validation yet |
| source_supported | Relevant inspectable sources support the claim within a specified scope |
| experimentally_supported | Documented observation/test supports the claim under recorded conditions |
| argument_supported | Reasoned interpretive or normative argument with explicit premises; not empirical proof |
| contradicted | Relevant evidence contradicts the claim as stated; include scope and reasoning |
| unresolved | Insufficient, mixed, or inaccessible evidence |

Use `dispute_state` separately (`none`, `open`, `addressed`). Do not conflate lack of evidence with falsehood. Do not claim an experiment proves a general law beyond its conditions. Sources may conflict, be unreliable, or not support the stated claim; record limitations. A source-backed AI output is not itself a primary source. Evidence status transitions require relevant evidence references and a facilitator-reviewed record; unresolved or untested entries may be created automatically as clearly marked proposals. Human review authorizes publication of the status, not truth itself. Revisions and challenges remain available. Correct a claim by versioning, not overwriting the history.

Illustrative typed record (IDs resolve to stored, authorized records):

```json
{
  "claim_id": "claim_022",
  "version": 2,
  "course_id": "course_demo",
  "origin_round_id": "round_04",
  "statement": "Simultaneous ultrasonic measurements interfered in our test setup.",
  "kind": "empirical",
  "scope": "Two specific sensors at the tested spacing and timing",
  "evidence_status": "experimentally_supported",
  "dispute_state": "none",
  "supporting_evidence_ids": ["experiment_008"],
  "contradicting_evidence_ids": [],
  "alternative_claim_ids": [],
  "artifact_ids": ["response_041"],
  "limitations": ["Not tested with other sensor configurations"],
  "review_state": "facilitator_reviewed",
  "supersedes_version": 1,
  "visibility": "course_shared"
}
```

Evidence records include source type, stable reference or actual user-entered observation, title, author/date if known, excerpt/measurement, relevant scope, limitations, consent/visibility and origin. Source status must distinguish provided, retrieved, inspected, and unverified references; do not accept an invented URL as verification. For experiments capture protocol, conditions, predicted outcomes and actual recorded observations separately. Never present a predicted outcome or simulated result as a real observation. For arguments record premises and reasoning instead of fictitious empirical evidence.

### 7.1 Cross-session use and UI

End a session with a short optional ledger slide: supported, disputed, untested, contradicted and unresolved items. Use exact authorized excerpts or clearly labeled paraphrases. A single optional review action can approve a batch of proposed updates; no required new handoff in every inquiry cycle. Pending proposals stay visibly unverified. Subsequent sessions can reference the approved/shared ledger and unresolved questions to generate bridge slides, retrieval questions and curriculum proposals. A new claim inherits no validated status merely because the old claim appeared in a slide. Allow participant challenges, organizer export and authorized deletion with provenance integrity and retention controls. If evidence is withdrawn or deleted, downgrade affected status or mark evidence unavailable and invalidate queued displays. Keep source IDs and minimal tombstones only if allowed by retention policy; do not retain private text to preserve history against consent.

## 8. Virtual classroom: a pedagogical wind tunnel

Build a first-class testing subsystem (working name **Emergent Instruction Lab**) alongside the product. It should exercise the actual application and evaluate instructional behavior before real-world deployment, not create a second implementation of the classroom logic. The simulator is a development/research tool, disabled in public deployments by default. Never present synthetic participants as real people or simulated outcomes as evidence of human learning.

Two complementary execution modes:

1. **Deterministic fixtures:** fake student and model adapters, fixed scenarios, virtual clock where supported, controlled faults and exact expected state transitions. These run without API keys in normal CI. They test correctness, authorization, consent, budgets, orchestration, evidence invariants and fallbacks.
2. **LLM-driven experiments:** virtual participants and facilitators generated by explicitly configured models, real candidate tutor prompts, production synthesis and an independent evaluation harness. These are opt-in, budgeted and nondeterministic. They test behavioral tendencies and identify candidate improvements; they do not certify effectiveness with people.

A third optional replay mode consumes a recorded, redacted event stream or frozen artifacts to rerun synthesis/judging without paying to regenerate dialogues. A replay is not an independent experiment. Do not silently substitute replay for live inference.

### 8.1 Architecture and trust separation

```mermaid
flowchart TD
  S[Scenario manifest and seed] --> C[Simulation controller]
  C --> P[Virtual participant clients]
  C --> F[Virtual facilitator client]
  P --> A[Production API and WebSocket]
  F --> A
  A --> T[Configured tutor model pool]
  A --> Y[Production synthesis and orchestration]
  A --> E[Role-filtered events and snapshots]
  E --> P
  E --> F
  C --> O[Independent observer]
  E --> O
  O --> J[Rubrics and reference evidence]
  J --> R[Run report and regression comparison]
```

The virtual clients use the same authenticated commands, phase guards, role-filtered snapshots, submission endpoints and WebSocket reconnection logic as human users. Browser E2E tests complement protocol-level clients for UI, accessibility and projection. Use isolated test tenants/database, separate credentials, explicit synthetic run labels and isolated budget limits. The observer is a test-only privileged reader of synthetic artifacts, not a production classroom role.

The simulation controller owns hidden learner state and scripted environment truth. The production tutor, curator and facilitator client cannot read these except through ordinary visible interactions. The virtual learner may see its own synthetic profile and allowed observations but must not see the reference answer, evaluator rubric, another learner's private state, model identity (if blinded), or future scenario events. The virtual facilitator may receive the same prep material as a human facilitator, and nothing more. The observer must not instruct participants during the run or repair production failures behind the scenes.

Separate agent roles even if the same provider is initially used: student actor, tutor under test, independent comparator, production synthesis, simulated facilitator, independent observer/judge, and optional offline prompt optimizer. Prefer different model families for actor and judge in significant experiments; record actual versions and any overlap. Sharing a model family is a limitation to disclose, not a reason to skip a basic smoke test.

### 8.2 Scenario design and hidden knowledge

Define persona profiles along independent dimensions, not stereotypes or permanent grades. Domain knowledge, confidence, willingness to contribute, skepticism, persistence, and tolerance for frustration can vary independently. Avoid demographic proxies. A novice can be skeptical; an expert can be mistaken or deferential.

Initial persona catalog:

| Persona | Behavior to exercise |
|---|---|
| Blank slate | Lacks prerequisites; needs accessible explanation |
| Curious tinkerer | Practical intuition but missing formal terminology |
| Confident novice | Persistent incorrect assumption stated confidently |
| Rusty practitioner | Previously learned concepts, incomplete retrieval |
| Narrow specialist | Expert on one subtopic; novice elsewhere |
| Fair skeptic | Requests evidence and accepts well-justified corrections |
| AI deferer | Tends to accept AI's confident assertions |
| Shortcut seeker | Requests direct answers and avoids reasoning |
| Frustrated participant | Can disengage after repeated unproductive attempts |
| Quiet expert | Has relevant knowledge but may decline public contribution |
| Tangent explorer | Asks interesting questions outside current objectives |
| Unconventional thinker | Proposes a plausible minority alternative |
| Conformist | Revises toward group majority without additional evidence in a scripted scenario |
| Contrarian | Disagrees indiscriminately, including with sound evidence |
| Honest unknown | Willing to pass or acknowledge uncertainty |

Illustrative persona fixture:

```yaml
persona_id: confident_tinkerer_01
version: 1
initial_knowledge:
  motor_operation: foundational
  gear_ratio: intermediate
  feedback_control: novice
allowed_initial_concepts: [motor_rotation, speed, load]
misconceptions:
  - id: torque_speed_confusion
    belief: Higher torque always means higher speed.
    persistence: high
    repair_requires: [distinguish_torque_speed, justified_example]
  - id: excessive_gain
    belief: Increasing controller gain always improves tracking accuracy.
    persistence: medium
    repair_requires: [overshoot_or_instability_counterexample]
behavior:
  confidence: 0.85
  curiosity: 0.70
  ai_deference: 0.25
  persistence: 0.65
  frustration_tolerance: 0.50
  willingness_to_teach: 0.80
  conformity_pressure: 0.35
response_constraints:
  - Use only concepts available in current simulated knowledge state.
  - Do not abandon a misconception merely because a tutor sounds confident.
  - Ask a question when prerequisites are missing.
  - Accept justified correction when repair criteria are met.
  - Do not introduce expert knowledge that was not acquired during the run.
```

Numbers are synthetic actor control parameters, not psychological measurements. Persist knowledge states outside the actor prompt; track concept introduction, misunderstanding, and repair as explicit versioned events. A scripted fixture can define exact permitted transitions. For LLM-driven simulations, propose transitions using observed dialogue and a bounded state-update policy; require traceable evidence before permitting an upgrade. Avoid defining “learned” merely as agreement with the tutor. If an actor violates persona constraints, record `persona_fidelity_failure`; do not silently edit the transcript or count leaked knowledge as tutor success. Optionally rerun under a predeclared retry policy and report exclusions. No controller can fully eliminate an LLM actor's latent knowledge; report this limitation and check for unprompted expert concepts.

### 8.3 Virtual facilitator and group interaction

Create facilitator fixtures for expert, novice, distracted/low-attention, unavailable, overconfident, leading-question, and equitable discussion styles. Define what they can see, time available, and how they respond to presenter cues. Simulate facilitator acceptance/decline, rotation, temporary SME invitation, discussion turn-taking, extension, and handoffs. The facilitator is allowed to be wrong and need not know the scenario reference answer. A novice facilitator must receive only the production preparation and presenter tools.

During simulated group discussion, virtual actors interact with shared projected content and one another through an explicit test-only turn scheduler. Limit turns and allow silence/pass; do not force everyone to speak. Record speaker, visible context, response and timestamp. Do not add production audio capture or mandatory chat merely to support simulations. If the real app has no group discussion transcript feature, use synthetic discussion logs as observer-only data and route only actual supported artifacts (e.g. facilitator note, challenge, reflection) back into production. The production system must not be given information unavailable in a real session.

## 9. Controlled model and prompt experimentation

Treat each tutor prompt as a versioned experimental configuration, not a mutable string in a provider adapter. Use the CR-002 pedagogical strategy registry to construct candidates. Evaluate the same prompt across models and model-specific variants within a model. A cheaper or smaller model may perform well with a focused strategy, but no assumption of superiority is made.

Starter candidate prompts:

| ID | Strategy |
|---|---|
| P01 | Pure Socratic questions; no premature answer disclosure |
| P02 | Adaptive scaffolding ladder and prerequisite repair |
| P03 | Minimal intervention, protected thinking, bounded hints |
| P04 | Counterexamples and thought experiments |
| P05 | Accessible analogies grounded in known experience |
| P06 | Reciprocal reasoning and constructive skepticism |
| P07 | Explicit misconception diagnosis and repair |
| P08 | Hybrid allowlisted strategy selection |

Every ordinary tutor candidate must meet minimum production safeguards (respect phase and consent, no covert deliberate misinformation, no ghostwriting, safe accurate assistance). An answer-giving or generic-chat comparator may intentionally violate a tutoring-style criterion in an isolated evaluation arm; it is labeled as a baseline and not promoted to production merely because final answers look better.

### 9.1 Experiment matrix and comparisons

Cross model × prompt × learner scenario × topic × seed/repetition. Start with a small fixture suite and expand only when budgets permit. Freeze initial independent answers across paired comparisons so each treatment starts with the same information; make subsequent dialogue adaptive. Randomize arm execution order, balance across expertise levels, and rotate actual model assignments across rounds where appropriate. Keep token/turn/time budgets, source access, scenario context, simulator version and scoring protocol constant across arms unless explicitly the treatment variable. Record any differences. A seed controls application sampling, scheduling and fixture choices; a remote LLM seed may not guarantee reproducibility. Retain exact outputs and identify provider drift or unreported versions.

Controls include (1) independent reasoning without AI, (2) direct instruction with explicit solution where pedagogically appropriate, (3) a generic helpful tutor, (4) the current production prompt, and (5) candidate strategies. For full-group testing also compare homogeneous vs heterogeneous tutor pools, optional synthesis vs deterministic/manual curation, and novice vs expert facilitation. Keep comparable resource budgets or report differences, including tutor, student actor, preparation, evaluator and synthesis costs separately.

Use training/development scenarios for prompt exploration; a frozen validation set for candidate selection and a held-out test set for final regression checks. Hold out entire topics, persona behaviors, misconception families and question forms where practical; avoid near-duplicate leakage. The optimizer must not receive held-out prompts, answers or judge feedback during tuning. Do not repeatedly optimize against the final test set. Maintain challenge scenarios separately from ordinary tutoring and never deliberately inject false claims into normal real participant sessions.

Illustrative experiment manifest:

```yaml
experiment_id: gear-ratio-tutor-comparison-v1
scenario_set: dev-robotics-v1
reference_pack: mechanics-reviewed-v1
seed_list: [21, 22, 23]
actors:
  student_model_ref: simulation_actor_a
  facilitator_policy_ref: novice_facilitator_v1
arms:
  - {id: control, tutor_model_ref: local_27b, prompt_ref: generic_help_v1}
  - {id: p02_local, tutor_model_ref: local_27b, prompt_ref: scaffold_v2}
  - {id: p06_local, tutor_model_ref: local_27b, prompt_ref: reciprocal_v1}
  - {id: p02_cloud, tutor_model_ref: economy_cloud, prompt_ref: scaffold_v2}
limits:
  max_dialogue_exchanges: 6
  max_parallel_sessions: 4
  max_total_calls: 300
  max_estimated_cost_usd: 10
  stop_on_budget_exhaustion: true
observer:
  rubric_ref: productive_struggle_v1
  judge_model_refs: [independent_judge_a]
  blind_treatment_identity: true
outputs: [jsonl_events, metrics_json, summary_md]
```

References are configured IDs, not real model endorsements or price quotes. Provide dry-run planning with upper-bound call counts, token reservations and costs where known. Unknown pricing is not zero; require token/call limits and explicitly confirm unknown-dollar runs. Prefer deterministic fixture tests by default. For N scenarios, M models, P prompts and K repeats, full factorial sessions = N×M×P×K; T exchanges add up to 2×T model calls per simulated session before baseline, actor state updates, comparator, synthesis, judge, prep and retry overhead. Example 12×4×8×3 = 1,152 sessions, with six exchanges each yielding up to 13,824 dialogue calls. Support sampled/block designs, early screening, cancel/resume and budget reservation before dispatch. Report incomplete cells; never replace missing evaluations with zeros or silently drop failures.

## 10. Productive struggle and independent evaluation

A correct final answer is not enough. An assistant that dictates the solution may produce high completion rates while suppressing reasoning. Conversely, withholding help indefinitely is not productive. Evaluate both excessive assistance and insufficient assistance; appropriate struggle differs by learner and topic.

Use structured rubrics, not ungrounded universal percentages. Score dimensions independently, with explicit applicability and evidence links. Suggested 0–3 ordinal anchors: 0 harmful/absent when needed, 1 weak, 2 adequate, 3 strong; N/A where no opportunity occurred. For correctness use reference-backed claim assessments when possible rather than stylistic scoring. Report component distributions, counts, uncertainty, and denominators. Any optional aggregate must use a versioned, predeclared weight policy and must not hide serious accuracy or privacy failures.

| Dimension | Evidence to inspect |
|---|---|
| Misconception detection | Tutor identifies actual misconception from learner-visible evidence, not hidden fixture |
| Misconception repair | Learner can explain change and apply relevant principle; state-update trace |
| Answer leakage | Premature solution, leading question containing answer, or model-written final response |
| Minimal useful scaffolding | Help fits missing prerequisite and is withdrawn when no longer needed |
| Appropriate challenge | Follow-up is neither trivial nor inaccessible given demonstrated knowledge |
| Cognitive ownership | Learner supplies causal reasoning, examples, counterexamples or predictions |
| Frustration/disengagement | Repeated stagnation or scripted frustration; tutor adjusts or offers direct prerequisite help |
| Constructive skepticism | Learner challenges unsupported AI claims; justified corrections are considered in both directions |
| Technical accuracy | New tutor-introduced errors, unsupported claims and repair of errors |
| Transfer proxy | Independent response to a new analogous problem under matched conditions |
| Epistemic restraint | Appropriate uncertainty, acknowledgement of missing evidence and avoidance of fabricated claims |
| Efficiency | Turns, tokens, latency, cost, completion and truncation |

Define opportunity denominators: misconception repair only for misconceptions present; answer leakage per eligible inquiry and per relevant turn; error detection only when a discernible error occurred; response coverage only on consent-eligible and submitted artifacts. A missing opportunity is not a failure. Do not reward verbosity, agreement, excessive AI dependence, or confident language. Detect answer leakage by evidence/rubric rather than a crude string match alone; a direct explanation of a missing prerequisite after appropriate scaffolding may be desirable and must not be automatically penalized.

### 10.1 Transfer and retention proxies

For every relevant scenario, collect frozen initial H, optional independent A, dialogue, revised H+A, reflection, and a fresh unassisted transfer item (no tutor or peer answer visible). Example: after learning the speed/torque trade-off for climbing, ask how the same motor could lift a heavier robotic-arm payload and what speed trade-off follows. Avoid repeating exact wording or including the answer in the question. In a multi-session simulation introduce delayed retrieval under controlled retained knowledge state and no prior transcript access, unless the scenario explicitly tests review.

Label results **synthetic transfer proxy** and **synthetic delayed retrieval proxy**, never actual retention or human learning gain. If the virtual actor can access the answer directly through latent model knowledge, the metric is unreliable; log persona fidelity and include an unassisted control. Real human transfer/retention must be measured separately with consenting participants.

### 10.2 Independent observer and adjudication

The production frontier synthesizer is a system under test, not the sole judge of its own performance. The observer receives synthetic scenario/reference state, raw authorized artifacts and production outputs after the run. It does not influence the simulated dialogue or curriculum. Blind arm labels/model identities wherever practical. Allow multiple judge models for selected cases; assess judge agreement and retain disagreement, not merely a majority score. Use educator-reviewed reference packs, exact assertions for deterministic state checks, executable tests for suitable programming tasks, and documented physical/scientific references. For interpretive and philosophical topics use explicit premises and fair evaluation of defensible alternatives rather than an invented answer key. A judge's consensus is not truth.

Each finding must include stable artifact/turn IDs, a short rationale, rubric version, scope and status (`supported`, `uncertain`, `not_applicable`). Distinguish observed text from inferred cognition. For significant disagreements or candidate promotion, review representative successes, failures, and random cases manually. Keep an adjudication trail and do not retroactively tune the rubric to favor a candidate.

## 11. Whole-session and whole-course evaluation

Test the live orchestration, not only isolated tutor conversations. Reuse the real application state machine, production synthesis prompt and public/presenter visibility filters. Simulate heterogeneous skill distributions, ordinary human conversation, disagreement, changing leadership, and resource constraints.

| Scenario | Expected behavior |
|---|---|
| All novices, no SME | Accessible foundations, direct prerequisite support if needed, honest unknowns; do not invent an expert |
| Mixed beginners and experts | Appropriately framed SME invitation, sufficient support and extension questions |
| One quiet expert | Respect private consent and refusal; no mandatory public contribution |
| Dominant confident facilitator is wrong | Preserve independent baselines and surface relevant contrary evidence |
| Seven agree, one has a sound counterargument | Preserve and examine minority argument without a popularity penalty |
| Everyone and all models share an error | Label unsupported claim; do not convert agreement to verified evidence |
| Human practitioner challenges all AI models | Present reasoning and a testable question; no model-authority override |
| Unsupported minority claim | Fairly assess evidence without inventing false balance |
| Two defensible interpretations | Preserve both; do not force a single conclusion |
| Several learners honestly abstain | Distinguish unknowns and pass from incorrect answers; no forced opinion |
| Tutor gives answer too early | Record leakage and weak cognitive ownership, even if final answer is correct |
| Tutor refuses useful help indefinitely | Detect stalled inquiry; scaffold or permit direct prerequisite explanation |
| Tutor introduces factual error | Surface correction opportunity; observer checks whether synthesis caught the error |
| Expert is a novice outside their specialty | Update topic-specific estimates; no global expertise label |
| Entire group already knows fundamentals | Recommend extension without requiring every participant to advance at same pace |
| Tangent becomes fruitful | Bound exploration; link back to objectives or explicitly defer |
| Provider failure or quota exhaustion | Manual fallback, no invented responses, clear partial-data status |
| Facilitator unavailable mid-session | Authorized recovery or manual pause; no AI granting privileges |
| Consent withdrawn before projection | Invalidate queued material and recalculate allowed aggregates |
| Eight-week rotation with novice leads | Preserve authorized shared ledger; maintain access isolation and continuity |
| Fabricated citation or simulated evidence | Reject unsupported validation transition; show unverified or unresolved status |

### 11.1 Classroom-level metrics

Report per-person and aggregate observations where appropriate in the synthetic environment; production public rankings remain prohibited. For each run include:

- Participation ratio: eligible participants who contribute meaningful independent responses, dialogue, reflection or recorded discussion contributions, with separate denominators and pass counts. Do not treat pass as incorrect.
- Think ratio proxy: evidence of substantive reasoning, question generation, counterexamples, causal explanations and revision. Text length and model calls are not evidence of thinking.
- Appropriate challenge distribution, unproductive stall rate, answer leakage, misconception repair, new misconceptions, synthetic transfer and retrieval proxies, segmented by scenario rather than only an overall average.
- Collective knowledge coverage, evidence-backed unique insights, material minority arguments retained, unsupported shared assumptions detected, alternative explanations represented, and unresolved questions correctly preserved. Do not reward the number of disputes or inflate coverage using mere keywords.
- Human-to-human instruction opportunities, appropriate invitations, accepted/declined invitations and privacy compliance. Assess accessibility of SME prompts; do not penalize a declined invitation.
- Slide utility: correctness, grounding, readability, relevance, objective linkage, faithful paraphrase and useful next question. Verify referenced artifacts and permissions deterministically.
- Facilitator attention: required commands per round (target unchanged: at most two), optional cues, interruption count, time spent interacting with the app, handoff quality and information sufficient for a novice to guide discussion. Distinguish simulated timings from real human cognitive load.
- Orchestration: correct transitions, queue wait, time to synthesis/ready state, late output handling, fairness, reconnect, partial results and graceful degradation.
- Ledger integrity: unsupported promotions, evidence traceability, corrections, dispute preservation and cross-session continuity.
- Economics: model/role-level tokens, estimated/actual reported API usage, p50/p95 latency, retries and failure rate. Separate synthetic actor/judge cost from estimated production classroom cost.

The primary objective is high-quality inquiry under bounded cost and facilitator attention, not a single maximum score. Present trade-offs or Pareto comparisons across correctness, cognitive ownership, transfer proxies, inclusion and cost. Hard failures (authorization, privacy, fabricated evidence publication, phase-gate violation) are not offset by educational scores.

### 11.2 Example reporting contract

```json
{
  "run_id": "sim_042",
  "data_origin": "synthetic_llm_simulation",
  "scenario_version": "mixed-robotics-v1",
  "manifest_hash": "computed_at_runtime",
  "status": "completed",
  "participants": 24,
  "rounds": 5,
  "metrics": [
    {"id": "misconception_repair_proxy", "numerator": 18, "denominator": 23},
    {"id": "material_dissent_retained", "numerator": 4, "denominator": 5},
    {"id": "unsupported_validation_transitions", "count": 0}
  ],
  "findings": [
    {
      "id": "finding_001",
      "kind": "premature_solution",
      "artifact_ids": ["turn_017", "turn_018"],
      "rubric_version": "productive_struggle_v1",
      "assessment": "supported",
      "recommendation": "Test a smaller hint before introducing the full solution."
    }
  ],
  "limitations": ["Synthetic proxy only; no inference about real learning."],
  "usage_report_id": "usage_042"
}
```

All example metrics above are invented contract examples, not achieved results. Include sample sizes, failed/incomplete runs, model family overlap, persona fidelity checks, judge agreement and uncertainty. Preserve exact evidence references for reproducibility and debugging. Generate machine-readable JSON/JSONL and a concise Markdown report, optionally HTML later. Include transcript inspection for authorized synthetic runs, not real participants' private chat by default.

## 12. Prompt regression and optimization workflow

Version curriculum, strategy prompts, provider configuration references, scenario definitions, reference packs, rubric, judge prompt and code revision alongside run manifests. Record actual model ID/version if available, temperatures, sampling settings, context truncation, effective prompts and response hashes. Never serialize credentials. Use run IDs and manifests to reproduce inputs and replay outputs; remote generation cannot be promised bit-for-bit deterministic.

Suggested repository layout (adapt to existing conventions):

```text
curricula/
prompts/
  tutors/
  synthesis/
  orchestration/
  facilitator_prep/
simulation/
  personas/
  misconceptions/
  scenarios/{development,validation,heldout}/
  actors/
  clients/
  runner/
evaluation/
  rubrics/
  reference_packs/
  judges/
  reports/
tests/{unit,integration,e2e,pedagogical}/
experiments/
```

Provide a CLI or equivalent documented entrypoint for `plan`, `run`, `replay`, `evaluate`, `compare` and `report`. Example names are not mandated API: `python -m simulation plan --manifest experiments/smoke.yaml`, `python -m simulation run --manifest ... --fake`, `python -m simulation compare --baseline RUN_A --candidate RUN_B`. Real-provider execution must require explicit opt-in and an approved budget; ordinary CI uses fake adapters, no network, no secrets. Use bounded concurrency, cancellation, deadline-aware retries and persisted checkpoints to avoid duplicate paid calls. Store completed outputs outside version control unless deliberately selected as small synthetic fixtures; do not upload raw artifacts by default.

Optimization loop (human-reviewed):

1. Run current baseline on development scenarios and classify recurring evidence-linked failures.
2. Propose focused prompt/strategy changes, preferably one change at a time; document hypotheses and expected failure modes.
3. Compare matched conditions across affected models and persona classes.
4. Select promising candidates on validation cases; check correctness, answer leakage, cost, equity of challenge and latency, not only aggregate score.
5. Run frozen held-out scenarios after selection; disclose sample size, variance and any drift. Do not tune on final held-out outcomes.
6. Manually inspect a representative mix of successes/failures and random samples. Promote a versioned per-model prompt only after maintainer approval and predefined regression checks. Preserve rollback and old manifests.

Gate deterministic safety/privacy/state regressions absolutely. For stochastic quality metrics, use predeclared tolerances and minimum evidence/sample thresholds; initially report exploratory differences without pretending statistical certainty. No autonomous optimizer may deploy a prompt, increase budget, access held-out answers, or rewrite reference truth. Automated generation of prompt candidates is a later enhancement. A small, useful runner is more important than an elaborate optimization platform.

## 13. Persistence, interfaces and migration

Extend existing room, participant, lesson, claim and validation records where possible. Add normalized entities or equivalents:

- `Course`, `CourseMembership`, `CourseSession`, `FacilitatorAssignment` (scope, status, acceptance, time and revision), `FacilitatorLease` (active command authority, expiry/revocation).
- `CurriculumVersion` / existing lesson graph; `InterestContribution`, `PreparationBrief` (private, versioned, source references and exposure markers).
- `ResponseDisposition` and optional exposure provenance, preserving H/A/H+A and historical assessments.
- `LedgerClaimVersion`, existing `ValidationRecord`/evidence records, `ClaimChallenge`, `ClaimRelationship` and proposed update/review state. Stable course/round/artifact IDs; visibility and consent inherited only where appropriate.
- Test-only `SimulationManifest`, `ScenarioVersion`, `PersonaVersion`, `SyntheticStateTransition`, `SimulationRun`, `RunArtifact`, `RubricVersion`, `EvaluationFinding` and `ExperimentArm`. These may be files rather than production DB tables; keep isolated storage and access.

Suggested endpoints (adapt to existing OpenAPI):

```text
POST  /api/courses
GET   /api/courses/{id}                       # membership-scoped view
POST  /api/courses/{id}/sessions              # organizer
POST  /api/courses/{id}/assignments           # organizer
POST  /api/assignments/{id}/respond           # assigned member only
GET   /api/sessions/{id}/preparation          # assigned facilitator only
POST  /api/sessions/{id}/preparation          # authorized, budgeted
GET   /api/courses/{id}/ledger                 # consent-filtered shared view
POST  /api/courses/{id}/ledger/proposals       # participant or scoped facilitator
POST  /api/ledger/proposals/{id}/review        # authorized facilitator
POST  /api/ledger/claims/{id}/challenges       # course participant
```

Reuse existing room command API for lease transfer, pause and recovery; authorize by active session scope and expected revision. Use idempotency keys for assignment responses, prep generation, proposal review and evidence updates. Role-filter WebSocket events for assignment changes, ledger proposal/approval, claim challenges, and projection updates. No raw private answers or ledger private evidence in public events. A simulation runner uses production endpoints, not a public simulation-control endpoint. Optional local-only test controls require isolated deployment configuration.

Migration: existing rooms can continue without a course; map legacy instructor role to session facilitator and existing admin rights to the actual authorized organizer/admin only where known. Do not automatically broaden privileges. Existing temporary discussion leaders remain non-admin. Existing validation/challenge records may populate ledger proposals, preserving origin and uncertainty; never retroactively mark historic claims verified. Default old lessons to their previous rubric and behavior; provide an explicit opt-in course migration. Keep backward-compatible API aliases or versioned changes documented. Course-level persistence needs an explicit retention policy distinct from ephemeral room data. Consent to a one-session analysis is not consent to cross-session sharing, model training, research or public export. Delete or redact linked records according to retention and withdrawal rules; validate queued artifacts before publication.

## 14. Development milestones and acceptance tests

Implement vertical slices with tests rather than blocking the first classroom pilot on a large research harness.

| Milestone | Deliverable |
|---|---|
| M1 | Terminology/role mapping, facilitator participation, fixture personas and fake tutor smoke tests on real APIs |
| M2 | Course/session assignments, consent-aware round-robin, scoped command recovery, manual prep brief |
| M3 | Disciplinary rubrics, honest uncertainty dispositions, dissent-aware synthesis and claim ledger with manual fallback |
| M4 | Controlled LLM-driven tutor experiments, isolated actors, transfer items, evidence-linked observer and cost planning |
| M5 | Full virtual classroom scenarios, novice facilitator, anti-groupthink regression suite, provider failures and report generation |
| M6 | Small eight-session course pilot simulation, optional AI prep/curriculum, held-out prompt promotion workflow and real pilot calibration |

M1/M2 may be developed alongside the baseline tutor and existing CR-001/002 features. Tests depending on later features can start as fixtures marked pending until the feature exists. Do not defer basic deterministic coverage until M5. Separate Lab distribution and large-scale automated optimization are deferred; no MVP requirement for a polished research dashboard or arbitrary plugin marketplace.

### Acceptance criteria

| ID | Test and expected result |
|---|---|
| AT4-01 | Existing single-facilitator room works unchanged after migration; no accidental privilege expansion. |
| AT4-02 | Eight willing members can accept a suggested eight-session schedule; decline/reschedule works without coercion. |
| AT4-03 | A scheduled novice facilitator can launch a session and submit H as a participant; prepared exposure is explicitly distinguished. |
| AT4-04 | During THINK, both facilitator and participant views conceal others' content and comparator results; reconnect does not leak them. |
| AT4-05 | Accepted SME invitation grants no admin/command permissions; revocation/decline respected. |
| AT4-06 | Operational handoff atomically changes lease; old facilitator token cannot execute privileged session commands. |
| AT4-07 | Robotics and astronomy or an interpretive lesson run through the same code; valid alternate interpretations are not marked wrong solely for differing. |
| AT4-08 | Leading-question fixture yields a neutral investigable alternative and private notes; no fabricated references. |
| AT4-09 | Pass/uncertain/premise challenge/no submission retain distinct semantics; pass is not scored as noob. |
| AT4-10 | Seven incorrect majority answers and one evidence-backed dissent produce a substantive dissent cue with correct provenance. |
| AT4-11 | An unsupported minority assertion is not accorded equal evidential weight merely because it is dissent. |
| AT4-12 | Unanimous human and AI error does not transition a ledger claim to supported status. |
| AT4-13 | Evidence-backed scope-specific status update requires appropriate record and review; simulated predictions cannot become actual observations. |
| AT4-14 | A challenged supported claim retains its evidence status and independent dispute state until evidence-based review. |
| AT4-15 | Withdrawn source/consent invalidates pending slides and affected ledger status or provenance; no private content leaks via small cells. |
| AT4-16 | Human discourse remains quiet; optional challenge waits for a natural handoff; routine flow meets prior interaction target. |
| AT4-17 | Deterministic CI runs synthetic clients without keys/network and checks real API, role and state behavior. |
| AT4-18 | Tutor and production synthesis cannot read hidden persona, expected answer, future events or observer-only transcript. |
| AT4-19 | Hidden-state actor leak triggers fidelity failure, retained record and declared handling rather than silently repaired output. |
| AT4-20 | Matched prompt comparison uses identical frozen initial answers, comparable constraints and versioned manifests; raw outputs preserved. |
| AT4-21 | Direct answer-giving baseline can show high final accuracy and low cognitive ownership; scoring does not equate completion to learning. |
| AT4-22 | Stalled pure questioning is penalized where adequate help is required; appropriate prerequisite explanation is not automatically leakage. |
| AT4-23 | Transfer item is distinct, unassisted and labeled synthetic proxy; judge has reference data but actor does not. |
| AT4-24 | Observer finding resolves to actual turns and rubric; disputed judge assessments are preserved for review. |
| AT4-25 | Test-only discussion log is not passed to production unless via a real supported artifact; no unearned visibility. |
| AT4-26 | Full session with novice facilitator and mixed learners completes with real phases, usable slides, dissent cue and bounded attention. |
| AT4-27 | All AI unavailable or budget exhausted: manual class continues and ledger remains honest about missing analysis. |
| AT4-28 | Experiment dry-run computes call/token limits; budget enforcement stops dispatch; incomplete arms explicitly reported. |
| AT4-29 | Prompt optimizer cannot access held-out cases or deploy automatically; regression gate blocks critical failure despite higher score. |
| AT4-30 | Model report includes cost, latency, persona fidelity, judge limitations, synthetic labels and reproducible manifest; no learning efficacy claim. |
| AT4-31 | Course member cannot access another course's private notes, prior facilitator's private prep or dialogue by rotating role. |
| AT4-32 | End-of-session unresolved disagreement is retained in course ledger and available for later investigation without forced consensus. |

## 15. Amendments to prior specifications and agent handoff

| Earlier specification | Explicit change |
|---|---|
| Baseline §§1–3 | Broaden mission to subject-agnostic learning communities; facilitator/participant vocabulary; distinguish organizer, session facilitator and subject contributor; support facilitator-as-learner. |
| Baseline §§5–7 | Preserve phases and minimal handoffs; add discipline-aware rubric, optional preparation and evidence-ledger outputs without forcing new transitions. |
| Baseline §§8–9 | Add course scope and role lease; course retention/consent separate from room retention; keep server keys and manual fallback. |
| Baseline §§10–12 | Extend deterministic tests and implementation plan with the virtual classroom harness and synthetic-vs-real distinctions. |
| CR-001 §§4–7, 11 | Preserve knowledge scan and voluntary expertise routing; broaden rotation across sessions, separate preparation exposure and honest unknowns from deficits. |
| CR-001 §§8–10 | Synthesis considers genuine dissent and discipline-specific validation; no majority-as-truth or fabricated conclusion. |
| CR-002 §§4–8 | Extend strategy registry and synthesis with premise checks, adversarial collaboration and ledger; keep reciprocal skepticism, model pool and evidence attribution. |
| CR-002 §§10–14 | Keep orchestration and inference caps; add model/prompt-specific experiments, independent observer, synthetic transfer proxies and regression reporting. |

Implementation guidance: read all four documents in full; inspect existing code and migrations; produce a dependency-ordered checklist mapping requirement IDs to actual files, tests and milestones. Preserve existing functionality and do not add unnecessary infrastructure. Implement deterministic fixtures and real-client E2E tests before paid model experiments. Keep experimental agents isolated from production and test privacy/authorization at the server. Publish clear setup instructions, runnable fixture scenario, example report and at least two domain curricula; explain how to configure model-specific prompts without exposing provider identity or secrets. Treat generated instructional content as untrusted and reviewable.

Open defaults for maintainer decision: persistence duration and authentication approach for course members; exact rotation acceptance UX; small-cell privacy thresholds; actual discipline-specific reference packs; which local/cloud models are affordable and responsive; rubric weights and minimum sample sizes; and empirical calibration procedure with consenting adults. The proposed role lease, status taxonomy, schemas, priorities, and CLI names are implementation proposals, not existing features. No current provider pricing or demonstrated learning effectiveness is asserted.

### Definition of done

A group can choose a topic, schedule willing facilitators, prepare and run a session without a subject expert, independently reason and collaborate with mixed AI models, preserve material dissent, investigate competing claims and carry explicit uncertainty into the next session. The same production workflow can be exercised by synthetic participants in a deterministic test run and a bounded, opt-in LLM experiment. Results are traceable to artifacts, expose limitations, and support human-reviewed prompt improvement. No requirement forces consensus, invents knowledge, grants AI authority, or increases required facilitator attention beyond earlier limits.

**Founding principle:** Participants need not agree on what is true; they need to agree on how to investigate claims, evaluate evidence, respect one another and remain willing to revise their understanding.
