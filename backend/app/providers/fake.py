"""Deterministic offline provider for tests, demos and keyless development.

It is honest about what it is: simple text heuristics over real student responses,
no model. Output goes through exactly the same validation as a real provider.
"""

from __future__ import annotations

import asyncio
import re

from app.providers.base import (
    AnswerResult,
    AssessInput,
    AssessOutput,
    ConceptResult,
    CuratorInput,
    CuratorOutput,
    CuratorResponse,
    TutorContext,
    TutorOutput,
    Usage,
)

_WORD = re.compile(r"[a-z][a-z'-]{2,}")
STOP = set(
    [
        "the",
        "and",
        "that",
        "this",
        "with",
        "for",
        "are",
        "was",
        "were",
        "have",
        "has",
        "had",
        "but",
        "not",
        "you",
        "your",
        "they",
        "them",
        "their",
        "its",
        "it's",
        "what",
        "when",
        "where",
        "which",
        "would",
        "could",
        "should",
        "will",
        "can",
        "just",
        "like",
        "then",
        "than",
        "there",
        "because",
        "into",
        "from",
        "about",
        "some",
        "more",
        "most",
        "very",
        "also",
        "only",
        "does",
        "did",
        "doing",
        "been",
        "being",
        "how",
        "why",
        "who",
        "our",
        "out",
        "any",
        "all",
        "one",
        "two",
        "get",
        "got",
        "make",
        "makes",
        "made",
        "way",
        "ways",
        "thing",
        "things",
    ]
)
ABSOLUTES = ("always", "never", "guarantee", "guaranteed", "impossible", "every time", "must")
EVIDENCE = ("because", "measure", "evidence", "test", "observe", "data", "if ")


def content_words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in STOP}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


# Deterministic ladder replies (CR-002 §4.3). Generic on purpose: they scaffold a
# robotics-flavoured question without writing the learner's answer.
_LADDER_REPLY = {
    2: "A small hint: think about how you'd steer if you were walking with your eyes "
    "closed. What would you need to know, and how would you find it out?",
    3: "Let's shrink it: predict what happens if one wheel turns just slightly slower than "
    "the other. Which way does the robot drift?",
    4: "Here's a basic idea you may need first: a feedback loop MEASURES what actually "
    "happened, COMPARES it with what you wanted, and ADJUSTS. How could that apply here?",
    5: "A related worked example: a thermostat reads the room temperature, sees it's 2 "
    "degrees below the target, and turns the heat up until the gap closes. What would the "
    "robot's version of 'temperature' be?",
}


class FakeProvider:
    name = "fake"

    def __init__(self, latency: float = 0.0, label: str | None = None) -> None:
        self.latency = latency
        # A pool of fakes stands in for distinct models in tests; usage names the entry.
        self.label = label

    def _model(self, role: str) -> str:
        return f"fake-{self.label}" if self.label else f"fake-{role}"

    async def aclose(self) -> None:
        return None

    # ---------------- tutor ----------------
    async def tutor(self, ctx: TutorContext, timeout: float) -> tuple[TutorOutput, Usage]:
        if self.latency:
            await asyncio.sleep(min(self.latency, timeout))
        turn = ctx.tutor_turns_used
        last_student = next(
            (t.text for t in reversed(ctx.dialogue) if t.role == "student"), ctx.original_answer
        )
        text = last_student.lower()
        last_turn = turn + 1 >= ctx.max_turns

        if turn == 0 and ctx.disposition == "premise_challenged":
            out = TutorOutput(
                message="You questioned the question itself. What would have to be true for it "
                "to make sense, and how could we check whether that holds?",
                mode="challenge",
                readiness="developing",
            )
        elif turn == 0 and ctx.answer_status != "submitted":
            out = TutorOutput(
                message="No need to be right yet. What's one rough guess, and what would you "
                "watch for to check it?",
                mode="scaffold",
                readiness="unknown",
            )
        elif ctx.strategy == "extension_question" and (ctx.learner_move or turn > 0):
            out = TutorOutput(
                message="Here's a stretch: where would your idea stop working? Think of a "
                "boundary case, and what you'd trade off to handle it.",
                mode="extend",
                readiness="ready",
            )
        elif ctx.scaffold_level >= 2:
            out = TutorOutput(
                message=_LADDER_REPLY[min(ctx.scaffold_level, 5)],
                mode="scaffold",
                readiness="developing",
            )
        elif any(a in text for a in ABSOLUTES):
            word = next(a for a in ABSOLUTES if a in text)
            out = TutorOutput(
                message=f'You said "{word}". Can you imagine a situation where that would not '
                "hold? What would be different about it?",
                mode="challenge",
                readiness="developing",
            )
        elif turn == 0 and ctx.focus and ctx.focus.to_explore:
            idea = ctx.focus.to_explore[0].rstrip(".").lower()
            lead = (
                f"You've got a handle on {ctx.focus.demonstrated[0].rstrip('.').lower()}. "
                if ctx.focus.demonstrated
                else ""
            )
            out = TutorOutput(
                message=f"{lead}How might {idea} fit into your idea? What would you look for?",
                mode="extend" if ctx.focus.demonstrated else "scaffold",
                readiness="developing",
            )
        elif turn == 0:
            out = TutorOutput(
                message="Walk me through your reasoning: what is the key assumption your answer "
                "depends on?",
                mode="clarify",
                readiness="developing",
            )
        elif not any(e in text for e in EVIDENCE):
            out = TutorOutput(
                message="What evidence would convince you that you're right, or show you were "
                "wrong? What would you observe?",
                mode="challenge",
                readiness="developing",
            )
        elif turn >= 3:
            out = TutorOutput(
                message="Good line of thought. What's a boundary case or tradeoff where your "
                "approach would struggle?",
                mode="extend",
                readiness="ready",
                suggested_done=True,
            )
        else:
            out = TutorOutput(
                message="Suppose you ran that test and the result surprised you. What would "
                "you change first, and why?",
                mode="extend",
                readiness="developing",
            )
        if last_turn:
            out.suggested_done = True
        tokens = len(ctx.original_answer.split()) + sum(len(t.text.split()) for t in ctx.dialogue)
        return out, Usage(
            provider="fake",
            model=self._model("tutor"),
            prompt_tokens=tokens,
            completion_tokens=len(out.message.split()),
        )

    # ---------------- assessor ----------------
    async def assess(self, inp: AssessInput, timeout: float) -> tuple[AssessOutput, Usage]:
        if self.latency:
            await asyncio.sleep(min(self.latency, timeout))
        out = fake_assess(inp)
        tokens = sum(len(a.text.split()) for a in inp.answers) + 50 * len(inp.concepts)
        return out, Usage(
            provider="fake",
            model=self._model("assessor"),
            prompt_tokens=tokens,
            completion_tokens=30 * len(inp.answers),
        )

    # ---------------- curator ----------------
    async def curate(self, inp: CuratorInput, timeout: float) -> tuple[CuratorOutput, Usage]:
        if self.latency:
            await asyncio.sleep(min(self.latency * 2, timeout))
        rs = [r for r in inp.responses if r.final.strip()]
        words = {r.id: content_words(r.final) for r in rs}
        slides: list[dict] = []
        cue = ""

        # 1. Most contrasting pair of responses (lowest word overlap).
        if len(rs) >= 2:
            best: tuple[float, str, str] | None = None
            for i, a in enumerate(rs):
                for b in rs[i + 1 :]:
                    sim = _jaccard(words[a.id], words[b.id])
                    if best is None or sim < best[0]:
                        best = (sim, a.id, b.id)
            assert best is not None
            slides.append(
                {
                    "type": "contrast",
                    "title": "Two different lines of reasoning",
                    "response_ids": [best[1], best[2]],
                    "prompt": "What does each approach assume? Where would each one break down?",
                    "presenter_notes": "Ask the room to argue for the approach they did NOT "
                    "write. Look for the hidden assumption.",
                    "move": "challenge_assumption",
                }
            )
            cue = "Start with the contrast: ask what each answer assumes."
            # 1b. Show Call: the answer with the most explicit reasoning, outside the pair.
            if "show_call" in inp.allowed_slide_types and len(rs) >= 4:
                used = {best[1], best[2]}

                def reasoning(r: CuratorResponse) -> tuple[int, int, int]:
                    t = r.final.lower()
                    return (sum(e in t for e in EVIDENCE), int(r.revised), len(words[r.id]))

                pick = max((r for r in rs if r.id not in used), key=reasoning)
                slides.append(
                    {
                        "type": "show_call",
                        "title": "Let's build on this one",
                        "response_id": pick.id,
                        "prompt": "What is this answer doing well? What would you add or test?",
                        "follow_up": "Which part would you check first, and how?",
                        "presenter_notes": "Chosen for visible reasoning, not as the right "
                        "answer. Ask for additions before critiques.",
                        "move": "build_on",
                    }
                )
        elif len(rs) == 1:
            slides.append(
                {
                    "type": "quote",
                    "title": "One answer to examine",
                    "response_ids": [rs[0].id],
                    "prompt": "What would we need to observe to test this?",
                    "presenter_notes": "Only one shared response; invite others to extend it.",
                }
            )

        # 1c. CR-004: a substantive premise challenge is examined, never marked wrong.
        challenge = next(
            (r for r in rs if r.disposition == "premise_challenged" and len(words[r.id]) >= 4),
            None,
        )
        if challenge is not None:
            # Ranks right after the contrast: it may reshape the question itself.
            slides.insert(
                min(1, len(slides)),
                {
                    "type": "quote",
                    "title": "Someone questioned the question",
                    "response_ids": [challenge.id],
                    "prompt": "What would have to be true for the original question to make "
                    "sense? Does it?",
                    "presenter_notes": "A premise challenge, not an error. Examine it before "
                    "carrying on; it may reshape the question.",
                    "move": "challenge_assumption",
                },
            )

        # 2. Expected misconception that real responses appear to share. Only answers can
        # hold one: uncertainty or a premise challenge is never counted as a misconception.
        scored = [r for r in rs if r.disposition in ("answered", "uncertain")]
        for m in inp.expected_misconceptions if "misconception" in inp.allowed_slide_types else []:
            mw = content_words(m)
            hits = [r.id for r in scored if len(mw & words[r.id]) >= 2]
            if hits:
                slides.append(
                    {
                        "type": "misconception",
                        "title": "A claim worth testing",
                        "statement": m,
                        "prompt": "Is this always true? What experiment would tell us?",
                        "response_ids": hits[:20],
                        "presenter_notes": f"About {len(hits)} response(s) lean on this idea "
                        "(approximate keyword match). Do not single anyone out.",
                        "move": "propose_experiment",
                    }
                )
                break

        # 3. Bridge to the next node, preferring concept nodes.
        target = next((n for n in inp.allowed_next if n.type == "concept"), None) or (
            inp.allowed_next[0] if inp.allowed_next else None
        )
        if target and len(slides) < 3:
            slides.append(
                {
                    "type": "bridge",
                    "title": target.title,
                    "concept_id": target.id,
                    "body": target.anchor or "",
                    "presenter_notes": "Connect the room's hypotheses to this idea.",
                    "move": "connect_concepts",
                }
            )
        if not slides:
            slides.append(
                {
                    "type": "question",
                    "title": "Let's think together",
                    "prompt": inp.question,
                    "presenter_notes": "No shareable responses; discuss in pairs first.",
                }
            )

        questions = [
            s.strip()[:300]
            for r in rs
            for s in re.findall(r"[^.!?]*\?", r.final)
            if len(s.strip()) > 12
        ][:3]
        out = CuratorOutput.model_validate(
            {
                "snapshot_id": inp.snapshot_id,
                "themes": [],
                "slides": slides[:3],
                "next_node_id": target.id if target else None,
                "open_questions": questions,
                "presenter_cue": cue,
            }
        )
        tokens = sum(len(r.final.split()) + len(r.initial.split()) for r in inp.responses)
        return out, Usage(
            provider="fake",
            model=self._model("curator"),
            prompt_tokens=tokens,
            completion_tokens=200,
        )


# ---------------- assessor ----------------

_SENT = re.compile(r"[^.!?;\n]+[.!?;]?")


_SUFFIXES = (
    "ations",
    "ation",
    "ions",
    "ion",
    "ings",
    "ing",
    "ers",
    "er",
    "ed",
    "es",
    "al",
    "s",
    "e",
)


def _stem(w: str) -> str:
    for suf in _SUFFIXES:
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def _stem_match(a: str, b: str) -> bool:
    """Crude morphology: 'measure'~'measuring', 'compare'~'comparison'.

    Not 'identical'~'identify'.
    """
    sa, sb = _stem(a), _stem(b)
    if sa == sb:
        return True
    short, long_ = sorted((sa, sb), key=len)
    return len(short) >= 5 and long_.startswith(short)


def _hits(keywords: set[str], words: set[str]) -> set[str]:
    return {k for k in keywords if any(_stem_match(k, w) for w in words)}


def fake_assess(inp: AssessInput) -> AssessOutput:
    """Keyword overlap against each concept's description + evidence criterion.

    Words shared by most concepts (e.g. the subject itself) are ignored. Evidence excerpts
    are always verbatim sentences from the answer, so they pass server verification.
    """
    concept_words = {c.id: content_words(f"{c.description} {c.evidence}") for c in inp.concepts}
    freq: dict[str, int] = {}
    for ws in concept_words.values():
        for w in ws:
            freq[w] = freq.get(w, 0) + 1
    common = {w for w, n in freq.items() if len(inp.concepts) > 1 and n > len(inp.concepts) / 2}
    keywords = {cid: ws - common for cid, ws in concept_words.items()}

    results = []
    for a in inp.answers:
        sentences = [x.strip() for x in _SENT.findall(a.text) if x.strip()]
        concepts = []
        score = 0
        for c in inp.concepts:
            status = "not_demonstrated"
            excerpt = None
            for m in c.misconception_examples:
                mw = content_words(m)
                for sent in sentences:
                    if len(_hits(mw, content_words(sent))) >= 2:
                        status, excerpt = "misconception", sent
                        break
                if excerpt:
                    break
            if status == "not_demonstrated":
                best: tuple[int, str] | None = None
                for sent in sentences:
                    n = len(_hits(keywords[c.id], content_words(sent)))
                    if n and (best is None or n > best[0]):
                        best = (n, sent)
                if best:
                    status = "supported" if best[0] >= 2 else "partial"
                    excerpt = best[1]
            score += {"supported": 2, "partial": 1}.get(status, 0)
            concepts.append(
                ConceptResult(concept_id=c.id, status=status, evidence_excerpt=excerpt)  # type: ignore[arg-type]
            )
        ratio = score / (2 * len(inp.concepts))
        band = (
            "exploring"
            if ratio == 0
            else "foundational"
            if ratio < 0.3
            else "applied"
            if ratio < 0.55
            else "advanced"
            if ratio < 0.8
            else "expert_like"
        )
        results.append(
            AnswerResult(
                answer_id=a.id,
                band=band,  # type: ignore[arg-type]
                concepts=concepts,
                uncertainty="Offline keyword heuristic, not a model judgement",
            )
        )
    return AssessOutput(
        snapshot_id=inp.snapshot_id, rubric_version=inp.rubric_version, assessments=results
    )
