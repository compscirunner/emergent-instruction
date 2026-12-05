# CR-001 — Collective knowledge mapping and adaptive human instruction

**Project:** Emergent Instruction  
**Baseline:** `emergent-instruction-mvp.md` (or `SPECIFICATION.md` if renamed in the repository)  
**Status:** Proposed change request  
**Priority:** Core MVP extension, with explicitly optional enhancements  
**Audience:** Coding agents and human maintainers

## 1. Purpose and scope

Extend the original MVP from individualized AI-assisted inquiry and emergent slides into a system that discovers the knowledge already present in a classroom, connects people who can teach one another, and uses AI to investigate gaps in collective human understanding.

The initial deployment remains a free adult robotics course at a public library. Participants may have very different backgrounds. The designated instructor is a lead facilitator, not necessarily the most knowledgeable person on every topic. Instructional leadership can rotate naturally as relevant expertise emerges. AI should mediate productive human-to-human exchanges, not replace them.

The new core workflow is:

> Independent human answers → collective knowledge scan → playful group reveal → adaptive private inquiry → appropriately framed human-to-human questions → emergent slides and shared discussion → validation and reflection.

An independent AI answer provides a second perspective, allowing the class to compare demonstrated human knowledge with AI-generated reasoning. It is not an authoritative answer key. Neither humans nor AI should be assumed correct without evidence.

This is a delta specification, not a replacement for the baseline. Preserve baseline requirements unless explicitly amended here. Preserve BYOK, provider independence, MIT as the proposed license, self-hosting, accessibility, privacy, instructor overrides, deterministic orchestration, bounded inference, and manual fallback. No new autonomous agent framework or paid dependency is required.

## 2. New product principles

- Everyone is a learner; anyone may voluntarily become a teacher for a particular topic.
- Assess the evidence in an answer, not a person's intelligence, credentials, or overall ability.
- Human independent reasoning must remain distinct from AI-assisted reasoning.
- Prefer a useful human contribution over an AI explanation when an appropriate volunteer is available.
- Adapt the question posed to an expert to the needs of the audience, not merely to the expert's maximum technical ability.
- A knowledge gap means insufficient demonstrated evidence, not that the room lacks the knowledge or that AI necessarily possesses it.
- Public assessment should be playful, aggregate, and low-stakes. No individual public rankings, leaderboards, or permanent competence labels.
- The classroom can explore beyond the facilitator's expertise. When evidence is insufficient, record uncertainty or investigate; do not manufacture authority.
- Minimize instructor attention: insights arrive as concise presenter cues and ready-to-present slides, not an additional live dashboard.

## 3. Requirements and traceability

| ID | Requirement | Priority |
|---|---|---|
| CR1-01 | Independent human baseline includes optional facilitator participation | Must |
| CR1-02 | Topic-specific assessment and concept-level collective knowledge mapping | Must |
| CR1-03 | Anonymous, playful classroom knowledge reveal | Must |
| CR1-04 | Independent AI comparator using the same question and evaluation rubric | Must, gracefully degradable |
| CR1-05 | Optional volunteered expertise and discussion willingness | Must |
| CR1-06 | Private suggestion and consensual human discussion leadership handoff | Must |
| CR1-07 | Adaptive question routing from learner need to human contributor | Must |
| CR1-08 | Knowledge-aware emergent slides and bounded lesson branching | Must |
| CR1-09 | Post-discussion reflection and comparison with independent baseline | Must |
| CR1-10 | Multi-stage automated comprehension checks during discussion | Should; manual trigger only initially |
| CR1-11 | Cross-session expertise profiles, automated research, complex group matching | Deferred |

## 4. Independent baseline and evaluation rubric

### 4.1 Baseline capture

Reuse the existing THINK phase and immutable initial answer. Allow the designated facilitator to open a participant view using a linked participant identity, submit the same independent answer, and voluntarily abstain. Do not count the facilitator twice. Facilitator participation is optional and must never block progress or remove facilitator permissions.

No model-generated answer, hint, comparator result, assessment, or peer response may be exposed to learners during THINK. Existing application gating does not prove that participants did not use external AI. Label results **independent-phase submissions**, rather than claiming verified human-only authorship. Freeze the eligible roster and answer snapshot at the end of THINK. Do not treat abstention, missing response, or draft-only text as low skill. Report missing submissions separately.

### 4.2 Instructor-authored topic rubric

Extend lesson YAML with optional versioned concept rubrics. Use stable concept IDs, short descriptions, evidence criteria, misconception examples, and an instructor-approved reference explanation where available. Use the same rubric version for individual responses, collective coverage, and the AI comparator. Do not create scoring targets after viewing an answer.

Example extension to an inquiry node:

```yaml
knowledge_scan:
  enabled: true
  rubric_version: 1
  concepts:
    - id: measurement
      description: Measuring actual robot motion
      evidence: Describes a sensor or observation of actual movement.
    - id: comparison
      description: Comparing motion with a desired state
      evidence: Explains the difference between intended and observed motion.
    - id: correction
      description: Adjusting actuation based on measured error
      evidence: Connects a corrective action to observed deviation.
    - id: disturbance
      description: External disturbances and uncertainty
      evidence: Identifies why equal motor commands may not yield equal motion.
  reference_explanation: >
    Feedback uses a measurement of actual motion, compares it with a target,
    and adjusts control inputs; external disturbances can change the result.
  comparator_enabled: true
  reveal_enabled: true
```

An inquiry without a configured rubric may continue using the original workflow. Do not display fabricated numerical coverage. A future authoring tool may propose a rubric before class, subject to instructor approval; on-the-fly rubric authoring is not required.

### 4.3 Assessment semantics

For each eligible answer and concept, return one of `supported`, `partial`, `misconception`, `not_demonstrated`, or `uncertain`. `supported` requires evidence consistent with the rubric. `not_demonstrated` is not equivalent to incorrect. Preserve evidence references and uncertainty. If one answer includes contradictory claims, mark the relevant concept uncertain or misconception and preserve both claims for review.

Produce a lightweight ordinal classification of demonstrated reasoning for each answer, not each person. Suggested playful display labels:

| Internal band | Example public label | Evidence anchor |
|---|---|---|
| exploring | Fresh explorer | Tentative or minimal explanation |
| foundational | Curious tinkerer | Relevant intuition or basic concept |
| applied | Competent builder | Coherent explanation and application |
| advanced | Seasoned problem-solver | Multiple connected concepts and limitations |
| expert_like | Resident wizard | Precise reasoning, tradeoffs or boundary conditions |
| unassessed | Not assessed | No eligible answer or insufficient assessment evidence |

Labels configurable; neutral labels available. Short answers may demonstrate advanced reasoning; verbosity, polished language, confidence, or jargon must not inflate scores. No self-reported expertise is needed to score an answer. Never infer professional credentials from an answer. Bands are provisional, topic-specific, and not psychometrically validated grades. The group reveal shows only aggregated counts. Instructor can dismiss or correct inaccurate assessments; never silently revise an already projected slide.

## 5. Collective knowledge state

Introduce a round-scoped aggregate domain model derived from frozen snapshots, not a persistent global student ranking. At minimum record:

- Round ID, phase revision, rubric version, snapshot ID, timestamp, and assessment status.
- Counts of eligible, submitted, assessed, opted-out/unassessed, and absent/abstained participants (with clearly defined denominators).
- Distribution of answer reasoning bands.
- Per-concept aggregate: supported count, partial count, misconception count, uncertain count, relevant source answer IDs, and assessment provenance.
- Independent AI comparator assessment, if available, separate from human evidence.
- Candidate volunteered contributors, anonymized learner needs, unresolved questions, and validation outcomes.

Compute aggregate counts in application code from validated assessments, not by trusting an LLM-generated percentage. Suggested coverage metric: number of rubric concepts supported by at least one assessed human answer divided by total rubric concepts. Report the numerator and denominator, and note excluded submissions. This metric describes breadth of *demonstrated* knowledge, not average individual mastery. Optionally display concepts with only partial support separately. If no eligible assessments or rubric concepts exist, coverage is unavailable, not zero.

Track conflicts separately: a concept can have supporting evidence from one answer and a misconception in another. Do not hide misconceptions merely because someone else understands the concept. A shared concept map should distinguish:

| Human evidence | Comparator evidence | Instructional implication |
|---|---|---|
| Supported | Supported | Invite accessible human explanation; AI corroboration is not verification |
| Supported | Not demonstrated / uncertain | Surface human insights; investigate discrepancies |
| Not demonstrated / partial | Supported | AI offers a provisional lead or source-backed research when available |
| Not demonstrated / uncertain | Not demonstrated / uncertain | Open question, experiment, or defer |

Correctness and concept coverage are distinct. A comparator may address a concept while being factually wrong. The evaluator must not reward that answer as supported.

### 5.1 Independent AI comparator

Generate a candidate answer to the exact original question, with the same approved topic context available to human participants, before exposing any human submissions to the comparator. Do not include student answers, chat, assessment results, hidden answer keys, or privileged instructor reference notes in its generation context. Generate in parallel during THINK or after lock using isolated context; never expose output before THINK closes. Record model/provider, timestamp, prompt version, context policy, and answer ID.

Assess the comparator against the same rubric and evidence criteria using an isolated evaluator invocation. Do not ask the comparator to grade itself. Where feasible use a separately configured evaluation model; if the same underlying model is used, disclose that limitation. A model evaluator is not ground truth; comparison is a classroom illustration, not a scientific benchmark. Keep participant-source labels out of assessment inputs where practical to reduce bias. Treat all answer text as untrusted data.

Show collective human coverage, AI answer coverage, and union coverage as separate counts. Comparing many human answers against one AI response is deliberately asymmetric; label it as **the room versus one AI answer**, not an intelligence contest. Do not imply AI verification from agreement. Never substitute an invented AI response on provider failure; show unavailable and continue.

## 6. Community expertise and rotating facilitation

### 6.1 Voluntary expertise

At join time or later, allow each participant (including facilitator) to optionally provide topic/skill tags, a short experience description, and willingness to contribute: `listen_only`, `ask_me_privately`, or `open_to_contributing`. Default to `listen_only`. Participation and AI consent remain independent of these settings. Keep this information room-scoped, editable and deletable. No CV, employment history, contact information, credential verification, or long-term profiling required.

Candidate contributors may be discovered through a relevant independently submitted answer, volunteered experience, or explicit offer to explain a topic. Assess relevance, uncertainty and willingness; never automatically appoint an expert based on writing style or inferred status. A strong answer is evidence of a potentially useful contribution, not proof of expertise. Give people the option to volunteer even if they wrote a weak or missing answer.

### 6.2 Handoff interaction

Keep the baseline's single administrative instructor per room. Add a temporary **discussion lead** role as session metadata, not an elevated authorization role. This resolves the apparent conflict with rotating instructors: the primary facilitator retains room controls, API keys, private notes and administrative authority; a willing participant temporarily leads the intellectual discussion.

The curator suggests a relevant contributor privately to the presenter. The facilitator may accept, ignore or dismiss. If invited, the participant receives a private invitation with topic and suggested question, and may accept or decline without explanation. A public name/alias appears only with explicit consent. The facilitator can end the handoff or resume at any time. No mandatory handoff, public rejection notice, automatic role escalation, or forced speaking. In the MVP, the discussion lead may speak in person or via the existing meeting software; no audio/video capture and no need to operate the presentation. A simple voluntary in-person confirmation can be recorded by the facilitator instead of requiring extra UI clicks.

## 7. Adaptive question routing

### 7.1 Purpose

Instead of merely asking the most knowledgeable person to explain a topic, generate a question that makes their answer useful to people currently developing understanding. Use the collective knowledge map to select a conceptual gap and the simplest appropriate framing. This is a core addition to the curator, not another continuously running agent.

Inputs: question, approved objectives and reference context, aggregate learner needs, eligible answer evidence, relevant volunteered expertise/willingness, discussion time budget, previously used analogies, and available experiment materials. Use aggregated or minimized learner need summaries; do not pass identifiable private learner chat to the curator or contributor. Honor opt-outs. Do not make assumptions about an individual's ability based on demographics or profession.

Output: a candidate contributor ID (optional), concept ID, public audience-appropriate question, private presenter rationale, optional deeper follow-up, an expected explanation scope, and uncertainty. For each need, choose an instructional route: `human_explanation`, `peer_contrast`, `guided_inquiry`, `ai_hypothesis`, `experiment`, or `defer`. Human invitations are optional; if no willing contributor exists, use another route rather than delaying the class.

Illustrative structured output:

```json
{
  "snapshot_id": "baseline-17",
  "concept_id": "correction",
  "route": "human_explanation",
  "candidate_participant_id": "p7",
  "evidence_response_ids": ["r7"],
  "audience_level": "foundational",
  "public_question": "Imagine a car drifting out of its lane. What happens if the driver corrects too aggressively? How might that apply to our robot?",
  "scope": "Explain overshoot without equations or PID terminology.",
  "presenter_notes": "Introduce a familiar analogy before discussing proportional control. Invite the contributor only if willing.",
  "follow_up": "What might change if the robot responds more gradually?",
  "uncertainty": "Candidate expertise is self-reported and unverified."
}
```

Questions should avoid publicly identifying a learner who struggled, avoid condescension, and not encode the desired answer so strongly that the human explanation becomes pointless. The model can propose intuitive, foundational and advanced follow-ups; start with the level needed by the group and progressively deepen if useful. A beginner's original question can also be routed to an experienced participant as a challenge to conventional assumptions.

## 8. Revised orchestration and phase policy

Amend baseline section 5. Authoritative room lifecycle for an enabled round:

```text
LOBBY -> PRESENTING -> THINK -> SCAN -> DIALOGUE -> REVISE -> CURATE
      -> DISCUSSION_READY -> DISCUSSION -> REFLECT -> PRESENTING ... -> ENDED
```

- THINK: existing independent submission rules; comparator may run privately in parallel.
- SCAN: freeze initial snapshot, assess eligible human answers and comparator independently, derive group knowledge state, prepare reveal and initial tutoring guidance. Suggested maximum 20 seconds, configurable. A teacher may skip or advance; timeout proceeds with partial or unavailable status. Never prolong THINK to wait for AI.
- DIALOGUE: existing private Socratic interaction; adapt using the student's own answer and appropriate rubric criteria. Do not disclose private peer data. Early finishers may get extension prompts.
- REVISE: retain original and revised answers separately. Existing opt-out and timeout policies apply.
- CURATE: use initial snapshot, revised snapshot, aggregate knowledge state and volunteered expertise to generate discussion routing and emergent slides. Suggested 30-second maximum as before. Reuse prior assessments rather than repeatedly sending all raw answers where feasible.
- DISCUSSION_READY: quiet readiness signal. Presenter has preview of reveal, curated questions, and bridge slides; no automatic public replacement of a live slide.
- DISCUSSION: human-led, optional consensual temporary discussion lead. No forced ending. Presenter may skip a question or generated slide. A manual comprehension pulse may be added later; no additional required interactions.
- REFLECT: optional short independent post-discussion response or application/transfer question, suggested 60–90 seconds, automatically closes at deadline or eligible completion. Facilitator's ordinary conclude-discussion command launches this phase if configured. No further required click to close reflection; return to PRESENTING with a quiet results-ready cue. Assessment runs within bounded time; late results are private candidates, not automatic projection changes.

The baseline phase graph remains available when knowledge scan or reflection is disabled. SCAN is a processing state, not a new mandatory instructor action. The reveal is generated at SCAN completion and queued for the next appropriate human handoff; optionally show a preauthorized aggregate reveal during the machine-managed phase, never expose detailed AI answers before independent submission closes. Default present the reveal at the start of DISCUSSION so no extra handoff is needed.

Policy example (additive lesson settings):

```yaml
policy:
  knowledge_scan_enabled: true
  scan_seconds: 20
  comparator_enabled: true
  reveal_mode: presenter_advance
  reflection_enabled: true
  reflect_seconds: 90
  reflection_assessment_seconds: 20
  min_public_group_size: 5
  min_public_band_count: 3
```

Thresholds and timings are pilot defaults, not user-specified values. The deterministic engine owns transitions and uses existing revision fencing, pause/resume, deadlines, idempotency, restart reconciliation, and cancellation. Model outputs advise routes; cannot assign roles, mutate state, change deadlines or skip required objectives. Keep target of at most two required orchestration interactions per typical cycle (launch and conclude/resume, excluding ordinary slide navigation). Human invitations and overrides are optional interactions.

## 9. Emergent slide additions

Extend baseline section 7's discriminated slide schemas with:

| Type | Public content | Private presenter content |
|---|---|---|
| knowledge_reveal | Topic, anonymous reasoning distribution, eligible counts, provisional coverage | Assessment caveats and recommended level |
| knowledge_map | Human-demonstrated concepts, gaps, contradictions | Evidence references and candidate routes |
| comparator | Room vs one AI answer, concept counts/union, uncertainty | Model provenance and evaluation limitations |
| routed_question | Accessible question for shared discussion | Candidate contributor, reasoning, deeper follow-up |
| frontier | Unresolved question, hypotheses, suggested verification | References if actually retrieved, safety notes, time budget |
| reflection_delta | Aggregate initial/revised/reflection comparison, comparable denominators | Limitations and follow-up ideas |

Structured templates only. Counts computed by server; exact quotations resolved from eligible IDs; no arbitrary generated HTML. No individual reasoning bands on projection. No actual candidate participant identity or private invitation state in public payload. Avoid displaying small cells that reveal an individual's assessment; merge adjacent bands or suppress the distribution when needed, without leaking counts through totals, percentages or complementary categories. For very small rooms use qualitative prompts and no detailed breakdown; do not call the display anonymous if members may infer identity. Presenter preview remains separate; all displayed slides freeze until explicitly advanced. Skip or fallback if insufficient data.

For reflection, distinguish initial (independent), revised (AI dialogue may have occurred), and final (after human discussion). Record whether a response is to the same question or a transfer question. Compare only like-for-like cohorts and rubric versions; report matched count and missingness. Improved answer evidence is not proof of causal learning or retention. Do not compute a misleading gain when questions are not comparable.

## 10. AI contracts and implementation architecture

Reuse the baseline provider interface. Add bounded inference operations, not autonomous agents:

1. `generate_comparator(question, public_context)` — isolated candidate answer.
2. `assess_answers(snapshot, rubric)` — validates concept evidence and provisional bands; use bounded batches and output per eligible answer ID. Treat missing/invalid IDs as unassessed.
3. `plan_discussion(snapshot, knowledge_state, expertise)` — extends existing curator with routes, contributor suggestions, and new slide types.
4. `assess_reflection(snapshot, rubric)` — reuse assessor for comparable reflection answers.

Suggested assessor result (illustrative):

```json
{
  "snapshot_id": "s17",
  "rubric_version": 1,
  "assessments": [
    {
      "answer_id": "r7",
      "band": "applied",
      "concepts": [
        {"concept_id": "measurement", "status": "supported", "evidence_excerpt": "measure wheel movement"},
        {"concept_id": "correction", "status": "partial", "evidence_excerpt": "adjust the motor"}
      ],
      "uncertainty": "Does not explain comparison with a target."
    }
  ]
}
```

Validate IDs against snapshot, reject duplicates/unknown enum values, verify evidence excerpts against the original answer (or explicitly label a paraphrase), bound strings and output counts, and fill absent concept assessments as unassessed/uncertain. Do not assume a successful API response means complete assessment. Compute collective metrics in backend. Record assessment model, rubric and prompt versions. Treat student text, volunteered experience, comparator content and lesson content as untrusted input. No tools or side effects for model by default. Preserve token reservations, concurrency limits and per-phase budgets; prioritize live tutor requests and timely curator output over optional comparison/reflection jobs. Fake provider must cover all new operations.

## 11. Persistence, API and privacy amendments

Add entities or equivalent normalized records to baseline section 8:

- `TopicRubricVersion`, `ConceptRubric`, `AnswerAssessment`, `ConceptAssessment`.
- `KnowledgeSnapshot` with source phase, provenance, aggregate metrics and status.
- `ComparatorAnswer` (isolated source; never attributed to a human).
- `ParticipantExpertise` (room-scoped tags, experience, willingness, consent).
- `DiscussionRoute`, `ContributorInvitation`, `DiscussionLeadAssignment` (temporary and revocable).
- `ReflectionResponse` or a distinct response stage; never overwrite the initial/revised record.
- `ValidationRecord` (hypothesis, evidence/experiment, outcome, unresolved status, optional source references).

Suggested API additions (names flexible):

```text
PATCH /api/rooms/{id}/participants/me/expertise
GET   /api/rounds/{id}/knowledge             # presenter only, role-filtered
POST  /api/rounds/{id}/invitations           # facilitator only
POST  /api/invitations/{id}/respond         # invited participant only
POST  /api/rounds/{id}/reflection            # participant-scoped
POST  /api/rounds/{id}/validation            # facilitator only
```

Use existing commands API for discussion lead termination, skip, reflect and assessment dismissal. Use existing authenticated WebSocket for `knowledge_ready` (presenter only), `invitation_received` (recipient only), `invitation_resolved` (authorized parties), `reflection_ready` (presenter only), and sanitized public slide events. No separate service required. New migrations must preserve existing rooms and lessons; absent new configuration defaults to original behavior for existing lessons.

Consent controls extend baseline privacy: optional expertise sharing, external AI processing, aggregate assessment/public display, direct quotation, public identification and speaking invitations must be distinguishable. A participant may decline any optional disclosure without loss of core lesson participation. Do not send opted-out content to the external model or include it in model-derived aggregates. Only display opted-in aggregate contributions. Distinguish eligible assessment counts from public-display counts; calculate public metrics only from public-aggregate-eligible data. Do not leak private distributions via public totals. Default omit private conversation data from group inference, public projection, and SME prompts. Use only approved or explicitly shared anonymous response excerpts. Room retention, deletion and export cover all new records; no raw answers or expertise in operational logs. Re-check consent before publishing a queued slide or sending an invitation; invalidate affected unpublished artifacts on withdrawal and explain that previously viewed content cannot be recalled.

## 12. Pilot example: robotic feedback control

A room of 18 adults receives: **How could a robot know it has made a mistake while driving in a straight line?**

1. Participants submit independent rough drafts; the facilitator optionally joins. The comparator answers privately.
2. A rubric covers measurement, comparison, correction and disturbances. Some answers show practical motor experience; others assume equal motor power ensures straight travel.
3. The scan reveals an aggregate spread of answer levels and identifies measurement as demonstrated, correction as partially understood, and disturbances as an area with mixed evidence. Numerical results in demo fixtures are synthetic.
4. The AI routes a question about correction to a participant who volunteered industrial control experience. The prompt uses a familiar driving analogy and avoids PID equations initially.
5. A contrasting response becomes an emergent slide. The temporary discussion lead explains their experience. The facilitator can continue into an advanced question if the room is ready.
6. The AI comparator introduces a mathematical framing not present in the human responses; a human contribution raises a practical wheel-slip problem the comparator missed. Both are investigated rather than treated as automatically correct.
7. The group tests open-loop and feedback-based motion with safe classroom robots. The facilitator records results or unresolved issues.
8. A short independent reflection asks learners to explain why feedback helps when one wheel slips. The final summary shows comparable concept evidence when possible and marks transfer responses separately.

This scenario is the end-to-end reference demo. It must work with fake-provider data, no actual student data, and no paid inference in CI.

## 13. Implementation sequence (delta to baseline section 10)

Keep baseline milestones 1–3 intact except for optional facilitator participation and initial schema hooks. Insert the following work into milestones 4–6; prioritize vertical slices over disconnected features.

1. **Knowledge scan slice:** rubric import/validation, immutable snapshots, assessor fake adapter, SCAN state, deterministic aggregation, anonymous reveal template, fallback. Demonstrate one complete inquiry with a group knowledge reveal.
2. **Comparator slice:** isolated comparator generation, same-rubric assessment, comparison template, provenance and budget enforcement.
3. **Human routing slice:** voluntary expertise, curator route schema, consent and private invitations, temporary discussion lead state, accessible question slide. Demonstrate a beginner need being routed to a willing contributor.
4. **Curriculum and reflection slice:** knowledge-aware bridge selection, unresolved frontier slide, validation record, optional REFLECT phase, comparable evidence summary.
5. **Hardening:** role-filtered payloads, consent withdrawal, privacy suppression, provider outages, reconnect/restart, 50-client simulated load, instructor-interaction audit, accessibility and updated deployment/authoring docs.

If baseline work is already underway, inspect current code and map changes to existing interfaces. Avoid rewriting stable state machinery, provider abstraction or UI. If parallel agents are used, establish shared schemas and migration ownership first. A single integration owner must run end-to-end tests before marking the CR complete.

## 14. Acceptance criteria

| Test ID | Required behavior |
|---|---|
| AC-01 | No AI hint, comparator output, peer answer or evaluation visible before independent phase closes; facilitator can submit or abstain without double counting. |
| AC-02 | Initial answers immutable; missing/opted-out responses excluded from assessment denominators and never scored as noob. |
| AC-03 | Rubric assessment validates IDs/evidence; invalid or incomplete model output cannot fabricate coverage; aggregate arithmetic reproducible from fixture records. |
| AC-04 | A contradictory room shows both support and misconception for the same concept; absent evidence is not presented as incorrect knowledge. |
| AC-05 | Comparator receives no student data or hidden answer key; same rubric used; model provenance shown; provider failure does not block the cycle. |
| AC-06 | Public payload contains no individual band, private notes, expertise profile, identity, raw chat or private invitation state; small-cell suppression prevents straightforward reconstruction. |
| AC-07 | A relevant volunteered contributor receives an appropriately leveled question; invitation is private, voluntary and revocable; declining does not disrupt progress. |
| AC-08 | Temporary discussion lead never acquires admin permissions, API keys, other private messages or unapproved presenter notes. |
| AC-09 | Beginner-oriented routed question contains no identifying learner details; curator can propose a deeper follow-up without forcing it. |
| AC-10 | Scan and curator timeouts, invalid outputs, cancellation, restart and late results respect deadlines/revisions; no stale automatic slide changes. |
| AC-11 | No willing contributor, no rubric, no eligible answers, opt-out or full provider outage yields a viable manual/alternative discussion path. |
| AC-12 | Reflection preserves all answer stages; comparable metrics use matched cohorts and rubric; missing or transfer responses are labeled appropriately. |
| AC-13 | Existing lesson fixture with no new fields executes original phase graph; migration preserves baseline records. |
| AC-14 | 50 simulated clients can complete the extended round under configured budget/concurrency rules; no cross-room leakage; no external inference in CI. |
| AC-15 | Ordinary round requires no additional mandatory instructor interaction beyond baseline launch and conclude/resume; generated slides advance only under authorized presenter control except explicitly preauthorized aggregate reveal. |
| AC-16 | Consent withdrawal invalidates affected unpublished slides/invitations, and deletion/retention removes new dependent records. |

## 15. Amendments to the baseline by section

| Original section | Change |
|---|---|
| 1 Mission | Add distributed human expertise, adaptive mediation and collective knowledge frontier principles. |
| 2 MVP | Add CR1-01–09; single administrative instructor remains, rotating discussion leadership allowed; still no formal grades/public individual rankings. |
| 3 UX/roles | Add facilitator-as-participant, voluntary expertise, private contributor invitation, aggregate reveal and reflection; preserve minimal presenter interface. |
| 4 Technology | No stack changes required. Extend existing fake/provider adapters and schemas. |
| 5 Lifecycle | Optional SCAN and REFLECT phases; freeze snapshots and fence asynchronous results. |
| 6 AI contracts | Add comparator and assessor operations; extend curator with adaptive question routing; no new agent framework. |
| 7 Slides/curriculum | Add concept rubric and new structured templates; knowledge-aware branching. |
| 8 Persistence/API | Add round-scoped knowledge/assessment, expertise, invitations, reflection and validation records. |
| 9 Operations/privacy | Add explicit consent, disclosure, aggregation suppression, inference prioritization and failure handling. |
| 10 Build sequence | Integrate delta milestones and acceptance tests above. |
| 11 Pilot | Measure human knowledge contribution, routing usefulness, uncertainty calibration, accessibility and actual instructor effort. |
| 12 Agent instructions | Read baseline and CR together; log conflicts, defaults and deviations. |

## 16. Pilot evaluation and decisions still open

Track whether invited humans actually contribute, whether questions match the audience, whether beginners feel included, whether experienced participants remain challenged, how often AI adds useful new concepts, and how often generated assessments or explanations require correction. Record instructor interactions, time spent preparing slides, disruptions, and inference costs. Collect voluntary feedback. Do not treat coverage gain or model scores as proof of educational effectiveness.

Implementation defaults proposed in this CR (not final user decisions): playful band labels, rubric format, 20-second scan, reflection timing, group suppression thresholds, and optional presenter-advance reveal timing. Keep these configurable and validate them during the library pilot. The independent comparator is proposed as core because the discussion explicitly explored the human/AI split; it can be disabled without breaking instruction. Real-time external research, cross-course memory, voice capture, fully autonomous lead assignment, leaderboards, grading and formal competency certification remain out of scope.

## 17. Agent handoff / definition of done

Read the original MVP specification first, then this change request. Treat explicit amendments here as superseding the corresponding baseline requirements. All unmodified baseline requirements remain active. Inspect the repository, create a task checklist keyed to CR and AC IDs, document schema/state-machine decisions, and implement a complete fake-provider vertical slice before real inference. Run migrations, unit/integration/contract tests, lint/typecheck, build and browser E2E tests. Report actual commands and results; never claim a real-provider run or library deployment unless performed.

The extended MVP is complete when a facilitator can pose a question, step away from the computer while participants independently reason and engage with AI, then return to a playful aggregate knowledge reveal and ready discussion material that connects willing human expertise to the needs of the room. The class can explore beyond its own knowledge without confusing AI output with verified fact, and the facilitator can conclude with an optional reflection showing how demonstrated understanding changed. All of this must remain possible without making the instructor monitor live chat or manage a complex dashboard.
