# CR-002 — Pedagogical strategies, heterogeneous AI and reciprocal reasoning

**Project:** Emergent Instruction  
**Status:** Proposed change request  
**Audience:** Coding agents, educators and maintainers  
**Depends on:** `emergent-instruction-mvp.md` and `emergent-instruction-cr-001.md`  
**Priority:** Core MVP amendments plus explicitly deferred experiments  
**License:** Preserve the baseline's proposed MIT license

## 1. Purpose and precedence

Extend the existing AI-augmented Socratic classroom into a cost-conscious, heterogeneous human–AI learning environment. Combine the instructional strategies discussed in relation to Doug Lemov's *Teach Like a Champion 3.0* with randomized assignment of different tutoring models, independent AI comparators, frontier-capability classroom synthesis, and reciprocal human–AI reasoning.

This CR consolidates what was previously discussed as possible CR-002 (pedagogical strategies) and CR-003 (multi-model orchestration and epistemic literacy). There is no separate CR-003 dependency. Read the original MVP, then CR-001, then this document. Explicit amendments here take precedence; everything else remains in force. Do not replace the existing implementation wholesale.

The pilot remains a free adult robotics course at a public library, with heterogeneous experience, voluntary participation, a single administrative facilitator and rotating intellectual leadership. Remain subject-agnostic, self-hostable, browser-based and BYOK. Preserve deterministic orchestration, minimal facilitator interaction, consent, accessible participation, and manual operation during AI outages.

### Central thesis

> Distribute inexpensive intelligence. Preserve diverse reasoning. Concentrate high-capability inference at classroom synthesis points. Return the results to humans for discussion, challenge and validation.

A student might be paired with a modest local 27B model, an inexpensive hosted model, or a more capable model without knowing which one produced a particular response. The student should neither dismiss the AI nor defer to it on the basis of branding. They should help it reason, supply relevant context, challenge questionable claims and make their own judgments.

AI is a collaborator of uneven capabilities, not an oracle. A high-capability synthesis model has a different responsibility, not automatic epistemic authority. The instructor is likewise a lead investigator rather than the person expected to know every answer.

## 2. Product principles

- Preserve independent thinking before exposure to any AI or peer answer; distinguish actual application gating from unverifiable external AI use.
- Maximize meaningful human cognitive participation, not AI message volume or apparent speed of completion.
- Use the least expensive model that meets the instructional quality requirement; reserve stronger models for high-leverage synthesis and evaluation.
- Prefer model diversity where affordable, but do not assume distinct models necessarily provide independent perspectives or that parameter count determines quality.
- Encourage productive skepticism in both directions. Humans can correct AI; AI can challenge humans. Both can be wrong, and agreement is not verification.
- Preserve human intellectual ownership. AI may scaffold, question and explain prerequisites, but should not compose a learner's final answer.
- Conceal model identity during inquiry by default in mixed-model mode, not the fact that AI is being used or which providers may process the data. No covert deception, simulated incompetence or intentional misinformation in ordinary tutoring.
- Preserve authentic human discussion. When people are productively teaching one another, the AI should remain quiet.
- Reward evidence, counterexamples, revisions, useful uncertainty and experimental validation rather than confident prose, speed, verbosity or mere agreement with AI.
- No formal grades, individual public rankings, compulsory public speaking or permanent competence labels.

## 3. Requirements and priorities

`Must` means required for the CR-002 extended MVP, including graceful degradation. A feature may be configurable or disabled and still be required to implement. `Should` means pilot enhancement after the core path works. `Deferred` is not a blocker.

| ID | Requirement | Priority |
|---|---|---|
| CR2-01 | Declarative, allowlisted instructional strategy registry | Must |
| CR2-02 | Adaptive scaffold/extension ladder, protected think time, explicit AI restraint | Must |
| CR2-03 | Human discourse/screens-down mode and Show Call-style emergent slides | Must |
| CR2-04 | Independent retrieval/transfer round and versioned reflection | Must |
| CR2-05 | Instructor-configurable model pool and dedicated synthesis role | Must |
| CR2-06 | Balanced randomized assignments, stable within a round, rotatable across rounds | Must |
| CR2-07 | Model-blind inquiry, optional reveal, private provenance, provider disclosure | Must |
| CR2-08 | Isolated AI-only comparator per participating model | Must when enabled, degradable |
| CR2-09 | Frozen H/A/H+A corpus and common rubric evaluation with evidence | Must |
| CR2-10 | High-capability synthesis creates discussion routes, presenter brief and emergent slides | Must |
| CR2-11 | Reciprocal reasoning and constructive skepticism rubric; optional prompt shortcuts | Must |
| CR2-12 | Claim/evaluation challenge, uncertainty tracking and correction flow | Must |
| CR2-13 | Consent-aware corpus minimization, provider controls, context and budget bounds | Must |
| CR2-14 | Per-model operational metrics and cautious pilot evaluation | Must (operational); Should (learning analytics) |
| CR2-15 | Optional aggregate playful achievements and model reveal comparison | Should |
| CR2-16 | Configurable assignment blocks by voluntary topic familiarity; delayed retention analytics | Should |
| CR2-17 | Deliberately flawed arguments, AI debate council, formal research studies, arbitrary plugins | Deferred |

## 4. Pedagogical strategy registry

The following are original adaptations inspired by the book discussion, not verbatim reproductions of Lemov's training materials, a claim of endorsement, or a complete implementation of his K–12 classroom-management system. For reference, see Doug Lemov, *Teach Like a Champion 3.0: 63 Techniques that Put Students on the Path to College* (Jossey-Bass, 2021). The project should document this intellectual influence without bundling copyrighted book content. Technique titles are provided as reading references, not a dependency on owning the book.

### 4.1 Participation and thinking

Lemov's distinction between Participation Ratio (breadth of involvement) and Think Ratio (depth of cognitive work) provides the guiding framework. Do not combine these into a fake validated score. Use separate, observable proxies: independent submission rate among eligible participants, evidence of reasoning, voluntary dialogue engagement, conceptual application and later unaided retrieval. A quiet participant may be thinking deeply; absence of text is not proof of disengagement.

### 4.2 Strategy catalog

| Internal ID | Pedagogical inspiration | Application behavior |
|---|---|---|
| `independent_draft` | Everybody Writes, Silent Solo, Wait Time | Conceal peer and AI answers; protect independent writing interval; allow abstention and accessibility extensions. |
| `clarify_assumption` | Questioning / Wait Time | Ask one focused question and allow the participant to think; avoid answering immediately. |
| `minimal_scaffold` | Break It Down | Offer the smallest useful hint or missing prerequisite. |
| `extension_question` | Stretch It | When understanding is demonstrated, offer a boundary case, counterexample or design tradeoff. |
| `public_reasoning` | Show Call | Select an actual, consented contribution for collective analysis; include a useful question rather than declare a winner. |
| `culture_of_error` | Culture of Error | Normalize correction and uncertainty; anonymize useful mistakes; distinguish errors from hypotheses. |
| `human_discourse` | Batch Process, Habits of Discussion | Let participants build on one another's ideas; suspend interruptions and direct private tutoring. |
| `peer_route` | Turn and Talk, Habits of Discussion | Connect learner needs to willing human expertise through CR-001 question routing. |
| `demonstrated_understanding` | Replace Self-Report | Request explanation, prediction or application rather than asking only whether a learner understands. |
| `independent_retrieval` | Retrieval Practice | Revisit an earlier concept without AI or visible reference answers. |
| `revision` | Regular Revision | Preserve answer stages and invite human-authored changes. |
| `exit_reflection` | Exit Ticket | Short independent closing or transfer question, optionally enabled. |
| `collective_reveal` | Joy Factor | Playful aggregate discoveries and uncertainty; no individual public leaderboard. |
| `challenge_ai` | Project-specific extension | Prompt a human to test an AI claim, add missing context or propose evidence. |

Registry implementation: typed strategy definitions with allowed phases, triggers, required inputs, eligible action types, priority and limits. Strategy selection can be deterministic or an advisory structured model output; server enforces eligibility. A curriculum can enable, disable or tune known strategy IDs. Do not execute arbitrary user-supplied code, prompts as application instructions, or untrusted plugins. Avoid a generic agent framework. An optional future plugin interface must undergo a separate security design.

### 4.3 Adaptive scaffolding and direct explanation

Use an explicit ladder (level is per inquiry, not permanent learner label):

0. Wait for the learner's own thinking; no unsolicited hint.
1. Ask a clarifying question or invite reconsideration of an assumption.
2. Provide an accessible analogy or small hint without solving the original problem.
3. Isolate a simpler subproblem or ask for a prediction.
4. Explain a missing prerequisite plainly, then invite application.
5. Provide a short worked example on a related problem, then ask a new question.

Advance toward more assistance when the learner asks, has difficulty making progress, or a prior hint is insufficient; retreat toward independence when useful. Offer advanced extension questions when appropriate. Do not mechanically climb one level per message; do not force prolonged guessing. Direct instruction is legitimate when prerequisite knowledge is missing. Do not give a worked answer to the active assessment prompt or generate the final response. In a safety-relevant physical activity, prioritize clear safety guidance and facilitator intervention over Socratic ambiguity.

The model's inferred readiness is advisory. Never time out someone or exclude them from a discussion based on an inferred ability score. Retain CR-001's accessible timing and right to pass. Do not translate Cold Call or No Opt Out into forced public participation; use voluntary invitations. Require precision for established facts, but preserve ambiguity where evidence is incomplete.

### 4.4 Discussion moves and quiet mode

Allow curator to propose `build_on`, `challenge_assumption`, `request_evidence`, `connect_concepts`, `steelman`, `counterexample`, `explore_uncertainty`, `synthesize`, `propose_experiment` and `invite_expert` as tagged discussion moves. Each includes one short question, optional follow-up and references to relevant evidence. Preserve learner anonymity and CR-001 consent constraints.

During `DISCUSSION` and physical demonstrations, student UI shows a quiet shared prompt or accessible neutral screen; private tutoring, suggestions and message notifications are disabled. No new AI turns are accepted until an authorized inquiry resumes. AI may prepare the next slide from already permitted data without public interruption. Do not claim the AI understands an unrecorded live conversation. Facilitator may manually record a short observation or unresolved question, or run a brief comprehension pulse. No microphone, recording or continuous monitoring required. A human lead need not operate the software.

### 4.5 Retrieval and reflection

Add a `retrieval` round kind using the existing THINK gate, then optional assessment and discussion; no tutor or comparator is required. Teachers can schedule it at the next lesson node or later session using instructor-authored concept IDs. No mandatory cross-session learner account or profile. Room-scoped pseudonymous linkage is sufficient within a room. Any persistent linkage across meetings requires explicit opt-in, retention policy and separate design; aggregate review may work without linking individuals. Distinguish same-question revision, immediate transfer and delayed retrieval. Compare only like-for-like rubrics, question difficulty and cohorts; do not present assisted improvement as retained learning.

## 5. Model pool and routing

### 5.1 Provider abstraction

Extend the existing server-side BYOK adapter, not the client. One configured provider can expose multiple model IDs (e.g., OpenRouter or an OpenAI-compatible local endpoint). Support multiple independently configured provider endpoints and credentials through the same adapter interface where practical. Native APIs can follow. No student account or per-student key. Model pool entries reference server-side credential IDs or environment variables; never serialize secrets into lesson files, room events or exports.

Separate roles:

| Role | Expected workload | Configuration |
|---|---|---|
| Tutor | Many short interactive turns; low latency and cost | Approved mixed model pool, stable assignment |
| Independent comparator | One isolated answer per active pool model per round | Same tutor model configuration, independent prompt |
| Scan assessor | Initial rubric evidence and provisional bands | Separate configurable capable model; may be same as synthesis |
| Classroom evaluator/synthesizer | Few larger calls at pivots | Instructor-designated high-capability/frontier model |
| Optional verifier/researcher | Evidence check or external research if enabled | Separate configuration; no required web tooling |

The term frontier describes the intended capability tier, not a hard-coded brand or an assumption of infallibility. The application must run with one model, local-only models, fake models, or no AI. A one-model configuration is legitimate but has no cross-model diversity; disclose this and do not pretend it is a blind multi-model experiment.

### 5.2 Assignment policy

Freeze eligible consenting roster and pool configuration at round start. Assign eligible participants using server-side balanced random allocation (shuffle roster, distribute against configured weights using a deterministic seeded algorithm, and persist realized assignments). Equal weights default to count difference at most one for pools with sufficient participants and available capacity. Weighted allocation approximates configured proportions; document rounding and capacity constraints. Do not assign beyond model concurrency quotas. Optionally balance by voluntarily reported, topic-specific familiarity in later pilots, never protected attributes or hidden demographic inferences. Do not reserve strongest models for people who appear advanced. Preserve assignments across reconnects and restarts. Rotate across rounds, with an optional avoid-repeat rule; do not promise perfect counterbalancing when small groups or weights make it impossible.

Stable assignment spans a complete private inquiry including dialogue history. No silent switching per turn in the core design. On persistent outage, either offer continuation without AI or move to an approved fallback with compatible consent and budget. Notify learner of a change in assistant (without revealing identity if configured), record the switch and actual model per turn, and exclude switched pairings from clean model-comparison cohorts. Failover is bounded; never send content to a newly introduced provider without permission.

### 5.3 Blind identity and informed consent

Default in mixed mode: show neutral `Classroom AI` or a room/round pseudonym rather than commercial brand, parameter size, latency tier or prestige badge. Explicitly disclose the possible provider list, local/cloud destinations, processing and applicable retention before participation, and explain that models may vary in capability. Allow a participant to use a permitted subset, local-only route or no AI; flag differences for evaluation without penalizing the participant. If no permitted model is available, proceed manually.

Persist actual provider/model/version when available, request IDs, assignment policy, prompt version, response provenance and failover privately. Do not expose model IDs in ordinary client payloads, errors or event streams. Avoid claiming anonymity is perfect; model behavior or self-identification may reveal clues. A facilitator may opt for an end-of-round anonymous alias-to-model reveal or transparent mode. Provide an individual with information about processing of their own data when requested; reveal restrictions are an educational presentation choice, not a privacy barrier. Keep evaluator blind to commercial model identity where feasible; never falsify provenance.

### 5.4 Illustrative configuration

```yaml
ai:
  model_pool:
    assignment: balanced_random
    assignment_scope: inquiry_round
    rotate_between_rounds: true
    identity_visibility: blind_until_optional_reveal
    models:
      - id: economy_a
        provider_ref: hosted_gateway
        model: instructor_selected_model_a
        weight: 1
        max_concurrency: 4
      - id: economy_b
        provider_ref: hosted_gateway
        model: instructor_selected_model_b
        weight: 1
        max_concurrency: 4
      - id: local_27b
        provider_ref: local_inference
        model: instructor_selected_local_model
        weight: 1
        max_concurrency: 1
  scan_assessor: synthesis_model
  classroom_synthesis: synthesis_model
  comparator:
    enabled: true
    scope: one_per_assigned_model
  fallback: manual_or_approved_pool
  reveal: optional_presenter_advance
  budget:
    max_tutor_turns: 5
    max_synthesis_calls_per_round: 1
    max_scan_calls_per_round: 1
    max_total_concurrency: 8
    # administrator also sets room token/cost ceilings and provider limits
```

Numbers above are proposed pilot defaults, not current API limits or measured performance. Model/provider references resolve only in protected server config. Validate duplicate IDs, unknown providers, weights, bounds and endpoint allowlists before launching. A model pool is not a mechanism for students to call arbitrary external endpoints.

## 6. Independent and collaborative reasoning corpus

### 6.1 Three primary artifacts

Supersede CR-001 section 5.1's single comparator with one comparator per distinct assigned model configuration, where enabled. A model configuration includes provider/model and generation settings; do not count aliases of the same configuration as distinct models. If no model is assigned, no comparator is required. Keep all three artifact families separate:

| Symbol | Artifact | Collection and isolation |
|---|---|---|
| H | Independent-phase human submission | Freeze at THINK closure; original immutable; no in-app AI or peer output before closure. |
| A | Independent AI-only comparator | One answer per assigned model; same original question and publicly available context; no H submissions, dialogues, private notes or hidden answer key. |
| H+A | Human-authored revised submission following an AI-enabled inquiry | Freeze at REVISE closure; link to H and permitted dialogue evidence; allow unchanged, incomplete or missing revisions. |

An AI-eligible participant may have received zero successful tutor turns. Label their revision as unassisted/unknown exposure as appropriate rather than H+A. Record exposure, opt-out, timeout and fallback status separately. A final answer following human discussion or experiment is another stage, not part of H+A. Do not overwrite any answer. Do not treat a missing submission as evidence of ignorance. Independently generated comparator answers should not be injected into private tutor context; they are baselines, not suggested solutions.

Comparators may execute during THINK on isolated public context. No output is visible before THINK locks. Reuse a single comparator artifact per model configuration per round (not per participant) to reduce cost and preserve comparability. If generation fails, mark missing; do not substitute fabricated answers. The independent AI response is one sample of that model's behavior, not its maximum capability or reliable expected score.

### 6.2 Dialogue provenance and consent

Preserve CR-001's default exclusion of private raw conversations from group inference. This CR adds an explicit optional consent scope allowing de-identified dialogue content to be used by the classroom evaluator for reasoning attribution and discussion selection, separate from tutor processing, aggregation, projection, direct quotation and public identity. Inform learners which configured providers can receive these excerpts. Without this additional scope, use only separately permitted submitted H and revised H+A artifacts and optional learner-shared excerpts. Do not infer a transcript history or attribute ideas to an individual when evidence is unavailable. An instructor should not need to inspect private chats.

When consent and context budgets permit, the synthesis model receives raw relevant turns rather than exclusively cheap-model summaries. This prevents a summarizer from discarding unexpected insights. Store dialogue locally within existing retention limits; send minimized de-identified content and opaque evidence IDs. A cheap model may suggest candidate excerpts, but must retain exact source references and cannot invent dialogue. Under budget pressure use deterministic excerpt selection or bounded, source-linked batches, and report omitted coverage. Redact or exclude obvious personal details; no guarantee of perfect de-identification. Provide controls to withhold a turn or withdraw consent, and revalidate eligibility before publication or a new inference request. Explain limits of recalling data already transmitted or shown.

### 6.3 Corpus snapshot contract

Every synthesis uses an immutable, versioned snapshot after REVISE closes. Freeze eligible artifact IDs, consent version, rubric version, curriculum node, deadline, permitted expertise tags and transcript/excerpt references. Late or modified eligibility must invalidate or fence results as required by the existing consent and revision machinery. If withdrawal conflicts with an immutable snapshot, preserve logical audit metadata only as allowed by the retention/deletion policy; delete the underlying private content and invalidate derived artifacts. Immutability is not an exception to deletion.

Illustrative **evaluator-facing** payload (not persisted secrets or provider metadata):

```json
{
  "snapshot_id": "snap-42",
  "question_id": "sensor-redundancy",
  "rubric_version": 2,
  "artifacts": [
    {"id": "h1", "stage": "independent", "pair_alias": "pair-1", "text": "More sensors may interfere."},
    {"id": "a1", "stage": "comparator", "text": "Redundant sensors can improve reliability."},
    {"id": "r1", "stage": "revised", "pair_alias": "pair-1", "baseline_id": "h1", "text": "Redundancy is useful only when failure modes are sufficiently independent."}
  ],
  "dialogue_evidence": [
    {"id": "t1", "pair_alias": "pair-1", "speaker": "ai", "text": "Would a second sensor always improve reliability?"},
    {"id": "t2", "pair_alias": "pair-1", "speaker": "human", "text": "Not if both sensors fail for the same reason."}
  ],
  "coverage": {"eligible_pairs": 18, "submitted_pairs": 16, "dialogue_pairs_shared": 9, "comparator_answers": 3},
  "permitted_next_nodes": ["sensor-fusion", "measurement-experiment"]
}
```

Remove student names, provider/model IDs, cost, parameter count, assignment weights and prestige indicators. Opaque pair aliases permit comparison of original and revised submissions. If comparator-to-tutor linkage is needed for provenance, use opaque config aliases rather than actual model IDs. Blind first-pass per-answer assessment to source class where practical (server maps IDs afterward); synthesis must know the stage to distinguish H/A/H+A. Do not claim source or identity blinding is perfect. Keep actual model metadata in server-side records and join only after evaluation. No model is to be asked to judge its own identified answer; if the same underlying model is used for evaluation and comparator due to configuration, record this limitation and mark comparisons as non-independent.

## 7. Frontier-capability evaluation and synthesis

### 7.1 Roles and timing

The strongest configured model has the high-leverage job of evaluating the classroom's evidence, not generating every tutoring message. Preserve CR-001's SCAN for initial knowledge assessment; use the configured scan assessor (possibly the synthesis model) before DIALOGUE. SCAN is bounded and may operate on a partial snapshot; tutor should start with own answer and rubric if scan fails. CURATE performs the primary final synthesis over frozen H, A, H+A, allowed dialogue evidence, CR-001 collective knowledge state, volunteered expertise, objectives and remaining time.

Aim for one bounded synthesis call per ordinary round, plus the earlier scan call if enabled; use a small additional verifier call or chunked evaluation only within configured budget and latency limits. Do not promise that one request can always process a large room or that the frontier model can independently verify facts. If input cannot fit, first preserve submitted H/H+A and comparator answers, then include permitted high-value dialogue evidence; otherwise use bounded batches with source references and marked missingness. A fallback may reuse scan results and prepare a neutral contrast slide from actual consented responses. Never fabricate a completed evaluation.

### 7.2 Evaluation dimensions

Apply CR-001's instructor-approved rubric and concept evidence statuses consistently across source types. Evaluate factual correctness separately from coverage. A concept mentioned incorrectly is not supported knowledge. Where no approved rubric exists, provide qualitative, provisional discussion themes only; do not invent percentages. Distinguish factual claims, personal practical experience, hypotheses, preferences and unanswered questions. Recognize open engineering tradeoffs rather than forcing one answer.

Evaluate collaboration using observable evidence, not personality inference:

| Dimension | Evidence to look for |
|---|---|
| Independent reasoning | Original explanation, hypothesis, causal connection, or justified uncertainty |
| Constructive skepticism | Specific questioned premise, counterexample or request for evidence; disagreement alone is not a merit |
| Contextual grounding | Relevant practical constraint, observation or prior knowledge |
| Error detection and repair | Identifies an actual flaw and improves a claim, or records uncertainty when unresolved |
| Intellectual flexibility | Revises a conclusion for a stated reason, including when the AI is wrong |
| Collaborative emergence | A supported idea appears through interaction and was not present in the compared independent artifacts |
| Epistemic restraint | Acknowledges evidence limits rather than inventing confidence |
| Validation | Offers a feasible test, evidence criterion or experiment; actual verification requires an observation/source |

Use simple ordinal indicators (`not_observed`, `emerging`, `demonstrated`, `uncertain`, `not_assessable`) plus evidence IDs and short reasons; not a grade or a psychometric instrument. Missing transcripts mean dialogue-related dimensions are not assessable, not zero. Separate assessment of an answer from assessment of a collaboration. Do not reward blindly agreeing with a correction, merely pressing a challenge button, or confidently contradicting correct AI. Do not claim a learner internalized a concept from a revised answer alone.

### 7.3 Attribution

For each important insight, identify first observed appearance among the provided records and preserve source IDs. Categories: `human_baseline`, `ai_comparator`, `human_dialogue`, `ai_dialogue`, `collaborative_development`, `revised_only`, `unknown`. Multiple categories may apply across pairs; retain competing evidence. The independent AI comparator is not the actual tutor's hidden initial thought. Its omission of a concept does not establish the tutor lacked it. An insight appearing only in a revision is not proof of genuine collaboration; if dialogue is missing, label it revised-only/unknown. Distinguish first appearance in observed text from original authorship or causal responsibility.

### 7.4 Structured output

Extend existing curator result rather than introduce an uncontrolled second presentation system. Use a strict versioned schema. Example (illustrative, not a claim about actual model performance):

```json
{
  "snapshot_id": "snap-42",
  "rubric_version": 2,
  "assessment_status": "partial",
  "assessments": [
    {"answer_id": "h1", "concept_id": "interference", "status": "supported", "evidence_ids": ["h1"]}
  ],
  "collaboration_observations": [
    {"pair_alias": "pair-1", "dimension": "constructive_skepticism", "status": "demonstrated", "evidence_ids": ["t1", "t2"], "reason": "Challenges universal benefit of redundancy with a common-mode failure."}
  ],
  "insights": [
    {"id": "insight-1", "concept_id": "common_mode_failure", "claim": "Redundancy can fail when sensors share a failure mode.", "origin": "human_dialogue", "evidence_ids": ["t2", "r1"], "status": "supported_by_rubric"}
  ],
  "disagreements": [
    {"claim": "Additional sensors always increase reliability", "evidence_ids": ["a1", "r1"], "status": "requires_clarification", "question": "What assumptions about failure modes would make redundancy helpful?"}
  ],
  "discussion_moves": [
    {"type": "counterexample", "public_question": "When might two sensors make the same mistake?", "evidence_ids": ["t2", "r1"], "presenter_notes": "Use an everyday analogy before discussing correlated failures."}
  ],
  "expert_routes": [],
  "slides": [
    {"type": "claim_challenge", "title": "Can redundancy make a system worse?", "evidence_ids": ["r1"], "prompt": "What would we measure to decide?"}
  ],
  "next_node_id": "sensor-fusion",
  "open_questions": ["How do correlated errors affect sensor fusion?"],
  "limitations": ["Some dialogue evidence withheld; attribution is incomplete."]
}
```

The example's disagreement is framed for clarification rather than attributing an absolute claim to an answer that only states a possibility. The application must verify such source references; no invented or distorted student/AI quotations. Implement exact excerpts with offsets where possible, labeled paraphrases otherwise. Validate all IDs against the frozen consent-filtered corpus, enum values, distinctness, lengths, rubric version, routes and curriculum edges. Reject unrecognized fields that would trigger side effects. Recompute counts, distributions and differences from validated records, never accept model-generated totals blindly. Distinguish `supported_by_rubric`, `hypothesis`, `contested`, `source_verified`, `experimentally_observed`, and `unresolved`; the last two verified categories require explicit evidence records, not a model's assertion.

### 7.5 Presenter handoff

Curator prepares at most 1–3 queued slides and one concise private discussion brief. Prioritize (1) a productive disagreement or strong human insight, (2) a suitably framed question for willing expertise using CR-001, (3) a practical validation question, (4) an optional bridge to the next objective. Do not introduce an additional teacher dashboard or mandatory evaluation approval step. Teacher previews, advances, skips or uses prepared slides. A frontier model is a discussion architect, not the person conducting the discussion. Human discourse begins and ends under the existing presenter commands.

## 8. Reciprocal Socratic interaction and productive AI friction

Tutor system behavior amendment: the AI may state a tentative interpretation or propose a hypothesis, invite the human to examine it, accept a well-supported correction, and explicitly revise its stance or record uncertainty. It must not automatically agree with the learner merely to be agreeable. It should not pretend to have learned permanently from a conversation. The default remains good-faith teaching: no intentionally false explanations, concealed adversarial persona, fake citations or manufactured weaknesses. Genuine model limitations provide enough opportunities for skeptical reasoning. A model that repeatedly gives inaccurate or unsuitable scaffolding can be disabled by the facilitator; do not preserve harmful friction in the name of pedagogy.

Suggested optional student controls (ordinary free-text remains available): `challenge_assumption`, `request_evidence`, `offer_counterexample`, `propose_experiment`, `supply_context`. These insert an editable prompt starter or submit a learner-chosen discussion move; they do not automatically challenge or score the student. Examples: “What assumptions does this depend on?”, “What evidence would settle this?”, “What if both sensors failed for the same reason?” Give beginners familiar examples and a simple means to request direct prerequisite explanation or human help.

An illustrative desired dialogue: learner proposes higher proportional gain; AI offers a tentative claim about reduced error; learner asks whether overshoot could cause oscillation; AI acknowledges that higher gain is not unconditionally better and invites a safe test. The important outcome is a reasoned correction, not the AI yielding to the human. This is an example of naturally occurring fallibility, not a requirement to script an incorrect claim in every dialogue.

### 8.1 Challenging the evaluator

Allow participant or facilitator to flag a specific AI claim or synthesis finding with a short explanation, source reference, counterexample or question. Reuse help/question queues; private by default, with explicit sharing permission. A participant may flag AI output without exposing their private dialogue to the group. A flag is not a vote proving incorrectness. Presenter can ignore, defer, add to discussion, mark resolved with evidence or request a bounded re-evaluation. A second model is optional; physical observation or credible references are stronger than additional model agreement. Do not automatically overwrite scores or alter live projection. Append correction/version and explain why the claim changed, preserving provenance within retention policy. No instructor action required to dismiss routine flags; urgent safety/help requests retain their separate path.

### 8.2 Optional playful collective recognition

Should: anonymous collective achievements such as `Hallucination Hunter` (documented unsupported or erroneous claim identified), `Trust but Verify` (feasible validation proposed), `Human Ingenuity` (useful human insight absent from observed comparator answers), `Better Together` (complementary ideas combined), `Known Unknowns` (justified uncertainty) and `Mind Changer` (reasoned revision). These are educational acknowledgments, not formal badges for merely disagreeing, public individual scores or model popularity contests. A model reveal may highlight anonymized examples of effective collaboration, subject to small-cell privacy; suppress pairing-level comparisons when identities could be inferred.

Deliberate fallacy-detection rounds or adversarial AI councils are deferred. If implemented later, use an explicitly disclosed challenge mode, clearly bounded claims, safe subjects, evidence-based debrief and unresolved labels. Never quietly mix intentional misinformation into ordinary novice tutoring or safety-critical instructions. Model diversity and cost optimization are the primary feature; deliberate unreliability is not a requirement.

## 9. Knowledge-aware slides and comparison semantics

Add templates to CR-001's structured React renderer: `multi_model_reveal`, `collaboration_map`, `claim_challenge`, `reasoning_journey`, `shared_blind_spot`, `validation_prompt`, `retrieval_prompt`. Reuse contrast, Show Call-style response, bridge and concept map templates as appropriate. No arbitrary generated HTML. All slides use explicit data-source references and privacy-filtered public payloads. Presenter notes may contain only permitted information.

Compute H/A/H+A concept coverage as distinct rubric concepts with at least one supported response in the relevant eligible corpus divided by total configured concepts. Also display the union and unresolved concepts. Report answer counts and rubric denominator; report group sizes, unassessed artifacts and partial evaluation where applicable. Never conflate coverage with correctness, intelligence or individual competence. H is a room's collection of answers, A is a pool of sampled answers, H+A a collection of revised answers: sizes are asymmetric and comparisons are descriptive. Display matched-submission comparisons separately for before/after assessment; a changed denominator is not a learning gain. For example, H 4/8, A 4/8 and H+A 7/8 are possible fictional coverage results, not empirical performance. Show where concepts are mentioned but unsupported or contested. A concept absent from every answer is an open evidence gap, not proof nobody knows it.

Use neutral aliases for model answers until optional reveal. Do not publicly identify individual assignments, raw transcripts, private flags or contributor candidates. Apply CR-001 aggregate eligibility and small-cell suppression to models, answer bands, improvements and collaboration categories; avoid complementary-count leaks across slides or reveals. Suppress individual-level model comparison in small groups. A student may privately inspect their own reasoning stages. A public reveal should celebrate the room's progress rather than stigmatize a noob or reward a prestige model.

## 10. Phase integration and orchestration

Keep the CR-001 state machine; no new mandatory instructor handoffs:

```text
PRESENTING -> THINK -> SCAN -> DIALOGUE -> REVISE -> CURATE
           -> DISCUSSION_READY -> DISCUSSION -> REFLECT -> PRESENTING
```

- Launch: freeze eligible roster, rubric and model assignments; start isolated comparators if enabled, within budget.
- THINK: preserve independent response gate, no model result leaks, even if comparator finishes early.
- SCAN: freeze H; assess H and available A independently, prepare aggregate reveal. Do not wait beyond deadline for missing A. No required instructor action.
- DIALOGUE: private assigned model, one pending turn per learner, explicit scaffold/extension/reciprocal moves. No exposure to other learners' private content. Early finishers can extend or mark done.
- REVISE: human-authored response, never model-written; allow unchanged/abstention; freeze valid revisions and consent-aware dialogue evidence.
- CURATE: assemble snapshot, run bounded synthesis, validate output, deterministically calculate aggregates, prepare deck and brief; partial or fallback on timeout.
- DISCUSSION_READY: quiet handoff; teacher advances to projected reveal or chosen slide; model identity may be revealed only by configured consent-aware option.
- DISCUSSION: human discourse/screens-down, rotating willing SME leads, claim challenges queued; no automatic slide replacement. Presenter may record experiment or source results.
- REFLECT: optional independent response, no private tutor. Optional later retrieval round reuses the same gate; do not confuse immediate reflection with delayed retention.

Allow a retrieval round to bypass DIALOGUE and REVISE through documented deterministic transitions to CURATE/DISCUSSION_READY or PRESENTING. Keep pause, extension, revision fencing, cancellation, reconnect and restart behavior. Protect the minimum thinking time unless facilitator deliberately overrides. All model readiness judgments are advisory. Existing two-required-orchestration-interaction target remains; model reveal, flag review and invitations are optional, not mandatory. Routine phase transition logic is not delegated to an LLM.

## 11. Cost, latency, quality and security

### 11.1 Budget controls

Extend baseline per-room token/cost reservations with per-provider/model quotas, per-role token limits, independent comparator cap, and reserved synthesis capacity. Default prioritization: interactive tutoring during DIALOGUE, scan/curator within their own deadline, optional comparisons/reveal analytics last; prevent optional comparator jobs from exhausting the budget needed for a later synthesis. Separate concurrency and rate limits for local models (e.g., single inference worker) and cloud endpoints. Queue fairly per participant, enforce turn cap and avoid indefinite waits. Allow cancellation and bounded deadline-aware retry. Use conservative output reservation, reconcile actual usage on completion and record uncertain usage on timeout. Unknown pricing => token-based enforcement and cost unavailable/partial, never report zero cloud spend. Local inference is not free; optional local energy/hosting cost may be configured separately. Do not hard-code live provider prices or exact limits.

Illustrative cost formula per class, where N = participants, R = rounds, T = average tutor turns, M = distinct assigned models:

```text
Tutor calls ≈ N × R × T
Comparator calls ≤ R × M
Scan calls ≈ R (if enabled, more if batched)
Synthesis calls ≈ R (if enabled, more if batched/verified)
Estimated API cost = Σ (input_tokens × model_input_rate +
                        output_tokens × model_output_rate) / 1,000,000
```

Example: N=24, R=5, T=5, M=4 gives 600 tutoring calls, at most 20 comparators and approximately five scan plus five synthesis calls before retries/batching. Use actual per-model tokens and configured rates; include reasoning/cached-token pricing where provider reports it, otherwise label estimate limitations. The goal is fewer costly frontier calls, not guaranteed savings with every workload. A single large synthesis can cost materially more than a small tutor call. Keep track of latency percentiles and partial results; a slow local 27B model may be unsuitable for a live group despite low marginal API cost.

### 11.2 Quality floor and fallback

Each candidate model should pass a small fixture-based tutoring check before being enabled in the pilot: respects independent answer gate, asks one clear question, scaffolds without answer-writing, accepts justified corrections, labels uncertainty, obeys length/structured response constraints, and responds within a practical time budget. Admin config may remove failing models; application validation and safe fallback remain essential. No model size or commercial reputation substitutes for these checks. Provide manual classroom operation when all models are unavailable. Fake adapters must support deterministic varied behaviors (including a corrected error) without external inference; these are test fixtures and not production deceptive prompts.

### 11.3 Trust boundaries

Treat student text, model replies, lesson content and evidence excerpts as untrusted data. No model receives credentials or authorizes commands. No student-selected endpoint. Provider configuration admin-only, allowlisted destinations, protected transport for remote inference, SSRF safeguards, no secrets or raw prompts in ordinary logs. Bound request sizes, sanitize slide content and verify source references. Preserve per-room and per-participant authorization; no other participant dialogue in the tutoring context. Do not allow a model to reveal a name, provider key, private answer or scoring rationale by following injected instructions. Re-check consent and public projection filters after synthesis and before display. Apply retention, deletion, export and backup policies to all new entities; provider-side retention remains separately disclosed.

## 12. Persistence, interfaces and migration

Extend existing entities or equivalent normalized records, avoid duplicating baseline/CR-001 tables:

- `ModelConfiguration` / `ModelPoolVersion`: protected configuration reference, role, weights, limits; no plaintext API keys.
- `ModelAssignment`: round, participant, opaque alias, config version, consent scope, seed/policy, assignment/failover history.
- `ComparatorAnswer`: unique round+configuration, isolated prompt context/version, answer, status and provenance (amend CR-001 cardinality).
- `ReasoningArtifact` or existing Response variants: stage, exposure status, baseline/revision IDs, dialogue evidence links and visibility/consent.
- `SynthesisSnapshot`: eligible artifact IDs and context budget, rubric/policy version, omissions, statuses and revision fences.
- `CollaborationObservation` / `InsightProvenance`: evidence IDs, classification, reason, uncertainty and assessment version.
- `ClaimChallenge`: target artifact/claim, optional evidence, visibility, status; linked `ValidationRecord`/correction history.
- `UsageRecord`: actual provider/config per call, logical role, tokens, estimated price basis, latency, status, retry count; private operational metadata only.
- `StrategyDecision`: optional bounded event metadata (strategy ID, phase, reason, outcome) without raw private text.

API sketch (names flexible; preserve actual OpenAPI contracts and auth):

```text
GET   /api/admin/model-pools                 # admin only; redacted config
PUT   /api/admin/model-pools/{id}            # admin only, if UI config supported
GET   /api/rounds/{id}/my-reasoning           # participant's own records
POST  /api/rounds/{id}/challenges             # authenticated participant, scoped target
POST  /api/challenges/{id}/resolve            # authorized facilitator
GET   /api/rounds/{id}/synthesis              # presenter only, consent-filtered
```

Existing dialogue endpoint accepts optional discussion-move ID. Existing instructor commands support optional reveal, retrieval launch and claim-review actions. Existing projection endpoint delivers only sanitized slide data. Add role-filtered `synthesis_ready`, `challenge_queued`, `challenge_resolved` and `assistant_changed` events as needed; no raw private transcript broadcast. Use existing idempotency keys, expected revisions and authenticated reconnect snapshot. Store assignment before issuing calls; prevent duplicate comparators/synthesis for the same snapshot and operation key. Migration treats existing single-model configuration as a one-entry pool; existing comparator remains linked to its historical model or unknown provenance. Missing new config preserves baseline/CR-001 behavior; no fabricated historical assignments, dialogue labels or evaluations.

## 13. Reference pilot scenario

Question: **Why could a robot with more sensors navigate less reliably?**

1. Adults including the facilitator optionally submit independent reasoning. No AI answers visible. Three affordable tutor configurations are allocated across consenting participants; a local 27B model is one possible configuration, not a requirement.
2. Each assigned configuration produces a single isolated comparator answer. SCAN records concept evidence, coverage and missingness. The reveal is queued rather than interrupting independent work.
3. During private inquiry a learner asks their assigned model about redundancy. The model makes a tentative assumption. The learner supplies a counterexample involving common-mode failure, and the model responds with a refined question. Another learner asks for a basic analogy; a third explores advanced synchronization constraints. All are engaged at different levels.
4. Participants write revisions. The stronger synthesis model receives the frozen H/A/H+A corpus and explicitly consented dialogue excerpts. It finds practical human insights, AI-introduced concepts and a jointly developed hypothesis, and records uncertain attribution where transcripts are unavailable.
5. Presenter receives a contrast slide and a concise accessible question for a willing industrial automation practitioner, plus a proposed safe experiment using sensors. The class talks to one another; devices are quiet. A participant challenges one model-derived claim; it becomes a testable question rather than an automatic score penalty.
6. The class tests simultaneous versus sequential sensing with the equipment available, with facilitator-approved safe procedures. Observed results are recorded as validation evidence. No invented measurement is shown.
7. An optional aggregate model reveal celebrates a useful human correction and combined insight. No individual rankings or inferred identity leaks. An independent reflection and later retrieval check examine what humans can explain without AI.

Demo fixtures must include a deliberate *fixture* error repaired by a human, an AI correction supported by evidence, a productive human insight absent in A, a claim not resolved by either source, a refused sharing permission, and a model outage. Fixture content is clearly synthetic, never passed off as a real model benchmark or live classroom result.

## 14. Pilot evaluation and research caution

Operational metrics: configured vs realized assignments, successful tutor calls, queue/response latency, budget consumption per role/model, fallback frequency, synthesis completion, instructor interruptions, required interactions and manual overrides. Track actual cost only where measured/configured; compare against a clearly labeled hypothetical all-frontier counterfactual rather than claiming experimentally verified savings.

Optional educational metrics: independent submission and reasoning evidence, matched H-to-H+A change, post-discussion and delayed unaided reasoning, new misconceptions, justified AI challenges, successful repairs, meaningful human contributions, accessible question routing, learner-reported trust/comfort. Distinguish useful skepticism from reflexive distrust. Model effectiveness can depend on familiarity, prompt, topic, latency and assignment/failover. The pilot is a small voluntary community class, not a powered controlled trial. Avoid causal statements about model superiority. Compare actual exposures, report missingness and sample size, and account for asymmetric corpus sizes. Randomize and rotate using recorded policy, common task/rubric and comparable prompt. Do not use these observations for grades or consequential decisions. Formal research, publishing participant-level data and persistent longitudinal profiles require separate consent, governance and research design.

## 15. Implementation sequence

Integrate into existing baseline/CR-001 milestones; do not delay a working pilot for every optional research feature.

1. **Strategy vertical slice:** typed registry, scaffold ladder, Show Call/contrast, quiet discussion and independent retrieval. Prove ordinary workflow remains usable with fake provider.
2. **Pool vertical slice:** config validation, assignments, neutral client UI, provider-aware consent, persistence, one-model compatibility, fallback and budgets. Use at least three synthetic model configurations in tests.
3. **Corpus/comparator slice:** per-model isolated comparators, immutable H/A/H+A snapshots, exposure labels, opt-in dialogue evidence and deterministic aggregate arithmetic.
4. **Synthesis slice:** blinded assessments, structured insight attribution and collaboration evidence, CR-001 routes, slide generation, partial fallback and presenter handoff.
5. **Reciprocal reasoning slice:** tutor behavior, optional prompt starters, challenge queue, correction history and safe validation prompt. Model reveal may start with aggregate anonymous aliases only.
6. **Hardening:** accessibility, deletion/withdrawal, migrations, failure/restart, context pressure, 50-client load, budget enforcement and documentation. Optional achievements, block randomization and retention analytics afterward.

Use fake-provider vertical tests before real inference. Agents may parallelize configuration/routing, synthesis schemas, frontend templates and evaluation fixtures after contract agreement. One integration owner handles state-machine changes, migrations and end-to-end validation.

## 16. Acceptance criteria

| ID | Required behavior |
|---|---|
| AC2-01 | Existing baseline and CR-001 fixtures still work when new features disabled; no historical provenance fabricated during migration. |
| AC2-02 | Strategy registry accepts known allowed moves only; learner cannot trigger unauthorized phase changes or arbitrary code. |
| AC2-03 | No AI or peer output visible during THINK; scaffolding levels allow direct prerequisite support, extension and learner-authored revisions. |
| AC2-04 | DISCUSSION quiet mode rejects private tutoring requests and notifications; authorized resume restores inquiry; no auto interruption of live projection. |
| AC2-05 | Retrieval round is unassisted and recorded separately from immediate revisions; no extra required instructor action at its automatic closure. |
| AC2-06 | Balanced equal-weight assignment across eligible consenting participants differs by at most one when unconstrained; deterministic assignment survives reconnect/restart. |
| AC2-07 | Assignment stable within inquiry, rotates across rounds when feasible; a fallback records actual model and signals assistant change. |
| AC2-08 | Provider disclosure and permitted-subset/local-only/no-AI options honored; no request sent to unapproved destination. |
| AC2-09 | Ordinary student/public payloads contain no actual model IDs, secrets or other participants' private data; optional reveal respects privacy and access requests. |
| AC2-10 | One isolated comparator per assigned configuration per round; no student data/hidden rubric answer key sent; failure is missing, not invented. |
| AC2-11 | H/A/H+A remain separate and immutable until retention/deletion; zero-successful-turn or opt-out revisions not misrepresented as assisted. |
| AC2-12 | Corpus excludes private raw dialogue without explicit permission; with permission, evidence IDs trace to included excerpts; context omissions reported. |
| AC2-13 | Evaluator receives neutral IDs without commercial model metadata; same rubric used; self-evaluation limitations disclosed if model overlap configured. |
| AC2-14 | Invalid/duplicate evidence references, unapproved routes, distorted quotes and malformed outputs cannot produce unsupported displayed metrics or arbitrary slides. |
| AC2-15 | Group coverage and before/after metrics computed deterministically; denominator, missingness and asymmetric sample sizes visible; public suppression prevents straightforward re-identification. |
| AC2-16 | Human correction fixture, AI correction fixture and uncertain-origin fixture produce evidence-linked observations; missing dialogue => not assessable, not zero. |
| AC2-17 | Frontier synthesis yields concise questions, SME routing and bounded slide queue from frozen snapshot; stale results do not change projection. |
| AC2-18 | Student flags a synthesis claim; flag private by default, facilitator can defer or resolve with evidence, corrections append a version rather than silently rewrite. |
| AC2-19 | Per-role and per-model quotas and synthesis reservation prevent optional calls exhausting room budget; retry/timeout accounting does not claim unknown cost is zero. |
| AC2-20 | Model outage, missing comparator, no rubric, no eligible corpus and complete provider failure all yield viable manual/partial discussion. |
| AC2-21 | Consent withdrawal fences affected snapshots/queued artifacts, blocks future transmission and removes eligible dependent records under deletion policy. |
| AC2-22 | Fifty simulated clients across multiple model quotas complete bounded rounds without cross-room leakage, duplicate operations or unlimited retries; no paid inference in CI. |
| AC2-23 | Ordinary round meets existing two-required-orchestration-interaction target (excluding ordinary slide navigation); no live chat review needed. |
| AC2-24 | Accessibility, role authorization, prompt injection and sanitized slide tests cover new interfaces; no deliberate falsehood behavior in production tutor configuration. |

## 17. Explicit amendments and open defaults

| Earlier requirement | CR-002 amendment |
|---|---|
| MVP §6 tutor | Add scaffold ladder, reciprocal reasoning, optional challenge moves and human-discourse restrictions. |
| MVP §6 curator | Extend to stronger dedicated synthesis, H/A/H+A and evidence-linked collaboration analysis. |
| MVP §§4, 8–9 provider and operations | Pool/version/assignment abstraction, provider-specific consent and quotas, actual provenance, reserved synthesis budgets. |
| MVP §7 slides and CR-001 §9 | Add structured Show Call, collaboration comparison, challenge and retrieval templates; preserve projection boundaries. |
| CR-001 §5.1 single comparator | One independent answer per distinct assigned configuration; single-model mode remains supported. |
| CR-001 §§8, 10 orchestration | Preserve SCAN/CURATE/REFLECT graph; optional retrieval shortcut and quiet human discourse; bounded extra jobs, no extra required handoff. |
| CR-001 §11 private transcript exclusion | Default unchanged; explicitly opt-in, minimized source-linked dialogue evidence may be processed by the permitted evaluator. |
| CR-001 §§4–5 evaluation | Common rubric, answer vs collaboration distinctions, blinded evaluation where practical, evidence-bound attribution and challengeable findings. |
| CR-001 §§13–17 delivery | Add CR2 requirements, tests and cautious operational/pedagogical evaluation. |

Proposed decisions, not yet user-approved final settings: equal-weight balanced allocation by default; stable per-round assignment rather than per-turn switching; optional reveal rather than mandatory reveal; one primary synthesis call plus optional initial scan; 5-turn tutoring cap; local/cloud subset choice; ordinal observation categories; quiet mode and retrieval as core; playful achievements as optional; no intentional misinformation in normal tutoring. Exact models, API prices, context ceilings, latency budgets, participant consent wording, disclosure and retention settings are to be selected before pilot deployment. No new mandatory vendor or model is specified. Current code state is unknown to this document; implementing agents must inspect it before estimating or modifying.

## 18. Agent handoff and definition of done

Read `emergent-instruction-mvp.md`, `emergent-instruction-cr-001.md`, then this CR in full. Map each requirement and AC2 test to the existing architecture. Document actual decisions and conflicts, use TDD, update schemas, migrations, docs, test fixtures and example robotics lesson. Preserve fake provider, ordinary single-model operation and manual no-AI fallback. Run unit, integration, contract, migration, browser E2E, lint/typecheck, build and bounded load tests. Report actual commands/results, known limits, and any deferred work. Do not claim real-provider testing, actual cost savings or learning gains unless measured.

The extended MVP is complete when an instructor can pose a question, participants independently reason, consenting participants are assigned approved models without prestige cues, and a stronger configured evaluator turns the frozen evidence into a credible, concise human-led discussion. Learners can correct their AI partners, challenge the synthesis, explore with one another, and verify uncertain claims. The teacher remains focused on the subject rather than managing a model pool or watching chat. The system is robust even if a model is slow, wrong, missing or unavailable.

**The goal is not to give every human the smartest possible AI. It is to develop humans who can reason effectively alongside AI of varying capabilities without surrendering their judgment.**
