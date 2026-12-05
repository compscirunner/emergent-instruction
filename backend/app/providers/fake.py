"""Deterministic offline provider for tests, demos and keyless development.

It is honest about what it is: simple text heuristics over real student responses,
no model. Output goes through exactly the same validation as a real provider.
"""

from __future__ import annotations

import asyncio
import re

from app.providers.base import (
    CuratorInput,
    CuratorOutput,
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


class FakeProvider:
    name = "fake"

    def __init__(self, latency: float = 0.0) -> None:
        self.latency = latency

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

        if turn == 0 and ctx.answer_status != "submitted":
            out = TutorOutput(
                message="No need to be right yet. What's one rough guess, and what would you "
                "watch for to check it?",
                mode="scaffold",
                readiness="unknown",
            )
        elif any(a in text for a in ABSOLUTES):
            word = next(a for a in ABSOLUTES if a in text)
            out = TutorOutput(
                message=f'You said "{word}". Can you imagine a situation where that would not '
                "hold? What would be different about it?",
                mode="challenge",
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
            model="fake-tutor",
            prompt_tokens=tokens,
            completion_tokens=len(out.message.split()),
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
                }
            )
            cue = "Start with the contrast: ask what each answer assumes."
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

        # 2. Expected misconception that real responses appear to share.
        for m in inp.expected_misconceptions:
            mw = content_words(m)
            hits = [r.id for r in rs if len(mw & words[r.id]) >= 2]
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
            provider="fake", model="fake-curator", prompt_tokens=tokens, completion_tokens=200
        )
