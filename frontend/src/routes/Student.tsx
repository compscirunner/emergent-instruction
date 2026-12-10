import { useEffect, useRef, useState } from "react";
import { Navigate, useParams } from "react-router";
import { api, ApiError, newId, type ParticipantAction } from "../api/client";
import type { Disposition, ParticipantRound, ParticipantSnapshot, LearnerMove } from "../api/types";
import { ErrorNote, PhaseBadge, Timer, useDebounced } from "../components/common";
import { SlideView } from "../slides/Slide";
import { loadParticipant } from "../session/storage";
import { useRoom } from "../session/useRoom";

interface Ctx {
  roomId: string;
  token: string;
  round: ParticipantRound;
  refresh: () => Promise<void>;
}

function useAction(ctx: Ctx) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const run = async (action: ParticipantAction, text = "", disposition?: Disposition) => {
    setBusy(true);
    setError(null);
    try {
      await api.act(ctx.roomId, ctx.token, action, ctx.round.id, text, disposition);
      await ctx.refresh();
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, run };
}

/** Autosaves a draft so work survives reconnects and timeouts (saved as a draft, never submitted). */
function useDraft(ctx: Ctx, action: "draft_initial" | "draft_revised", initial: string) {
  const [text, setText] = useState(initial);
  const debounced = useDebounced(text, 1500);
  const saved = useRef(initial);
  const [status, setStatus] = useState<"saved" | "saving" | "idle">("idle");
  useEffect(() => {
    if (debounced === saved.current) return;
    setStatus("saving");
    api
      .act(ctx.roomId, ctx.token, action, ctx.round.id, debounced)
      .then(() => {
        saved.current = debounced;
        setStatus("saved");
      })
      .catch(() => setStatus("idle"));
  }, [debounced, action, ctx.roomId, ctx.token, ctx.round.id]);
  return { text, setText, status };
}

/** CR-004: honest ways to respond. Only a plain answer needs text; none of these is "wrong". */
const DISPOSITION_LABEL: Record<Exclude<Disposition, "pass">, string> = {
  answered: "This is my answer",
  uncertain: "My best guess, but I'm unsure",
  insufficient_information: "I'd need more information",
  question_unclear: "The question is unclear to me",
  premise_challenged: "I'm challenging the question itself",
};

const LOCKED_HEADING: Record<string, string> = {
  answered: "Your answer is locked in",
  uncertain: "Your best guess is locked in",
  insufficient_information: "Noted: you'd need more information",
  question_unclear: "Noted: the question was unclear",
  premise_challenged: "Your challenge to the question is recorded",
  pass: "You passed on this one",
};

function Think({ ctx }: { ctx: Ctx }) {
  const { round } = ctx;
  const initial = round.initial;
  const draft = useDraft(ctx, "draft_initial", initial?.text ?? "");
  const [disposition, setDisposition] = useState<Exclude<Disposition, "pass">>("answered");
  const act = useAction(ctx);
  if (initial && initial.status !== "draft") {
    const d = initial.disposition ?? (initial.status === "submitted" ? "answered" : "pass");
    return (
      <section className="panel">
        <h2>{LOCKED_HEADING[d] ?? "Recorded"}</h2>
        {initial.text ? <p className="answer">{initial.text}</p> : null}
        {initial.exposure === "facilitator_prepared" ? (
          <p className="muted small">
            Marked as a facilitator answer: you'd seen the lesson notes, so it's kept apart from the room's
            first-answer counts.
          </p>
        ) : null}
        <p className="muted">Waiting for the rest of the room. Next you'll get to dig into your reasoning.</p>
      </section>
    );
  }
  const needsText = disposition === "answered";
  return (
    <section className="panel">
      <h2 className="question">{round.question}</h2>
      <p className="hint">
        {round.kind === "retrieval"
          ? "From memory: no notes, no AI. Write what you can; gaps are useful to find."
          : "Answer on your own first. A rough idea is fine; there's no penalty for being wrong."}
      </p>
      <label htmlFor="initial" className="sr-only">
        Your answer
      </label>
      <textarea
        id="initial"
        rows={6}
        value={draft.text}
        maxLength={2000}
        onChange={(e) => draft.setText(e.target.value)}
        placeholder="What do you think, and why?"
      />
      <fieldset className="dispositions">
        <legend className="small">How are you responding?</legend>
        {(Object.keys(DISPOSITION_LABEL) as (keyof typeof DISPOSITION_LABEL)[]).map((d) => (
          <label key={d} className="small">
            <input
              type="radio"
              name="disposition"
              value={d}
              checked={disposition === d}
              onChange={() => setDisposition(d)}
            />{" "}
            {DISPOSITION_LABEL[d]}
          </label>
        ))}
      </fieldset>
      <div className="row">
        <span className="muted small" aria-live="polite">
          {draft.status === "saving" ? "Saving draft…" : draft.status === "saved" ? "Draft saved" : ""}
        </span>
        <span className="spacer" />
        <button disabled={act.busy} onClick={() => void act.run("abstain_initial")}>
          Pass for now
        </button>
        <button
          className="primary"
          disabled={act.busy || (needsText && !draft.text.trim())}
          onClick={() => void act.run("submit_initial", draft.text, disposition)}
        >
          {needsText ? "Submit my answer" : "Submit"}
        </button>
      </div>
      <ErrorNote error={act.error} />
    </section>
  );
}

const MOVE_LABEL: Record<LearnerMove, string> = {
  hint: "Give me a hint",
  explain_basics: "Explain the basics",
  harder: "Make it harder",
};

function Dialogue({ ctx, paused }: { ctx: Ctx; paused: boolean }) {
  const { round } = ctx;
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const act = useAction(ctx);
  const opened = useRef(false);
  const end = useRef<HTMLDivElement>(null);

  const send = async (text: string, requestId = newId(), move?: LearnerMove) => {
    setPending(text || (move ? MOVE_LABEL[move] : ""));
    setError(null);
    try {
      await api.dialogue(ctx.roomId, ctx.token, round.id, requestId, text, move);
      setMessage("");
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setPending(null);
      await ctx.refresh();
    }
  };

  useEffect(() => {
    // Opening question; the request id is deterministic so reconnects never duplicate it.
    if (opened.current || !round.tutor_available || round.dialogue.length || round.dialogue_done) return;
    opened.current = true;
    void send("", `open-${round.id}`);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [round.id]);

  useEffect(() => {
    // Block body on purpose: newer browsers return a Promise from scrollIntoView, and an
    // effect must return nothing or a cleanup function.
    end.current?.scrollIntoView({ block: "end" });
  }, [round.dialogue.length, pending]);

  const mine = round.initial;
  return (
    <section className="panel dialogue">
      <details className="your-answer" open={round.dialogue.length < 2}>
        <summary>Your original answer</summary>
        <p className="answer">
          {mine?.status === "submitted" ? mine.text : <em>No answer submitted</em>}
        </p>
      </details>

      {round.tutor_available ? (
        <>
          {round.assistant_name ? (
            <p className="assistant-name">Talking with {round.assistant_name}</p>
          ) : null}
          <div className="chat" aria-live="polite">
            {round.dialogue.map((t, i) => (
              <div key={i} className={`bubble from-${t.role}`}>
                {t.text}
              </div>
            ))}
            {pending !== null ? (
              <>
                {pending ? <div className="bubble from-student">{pending}</div> : null}
                <div className="bubble from-tutor thinking">Thinking…</div>
              </>
            ) : null}
            <div ref={end} />
          </div>
          {!round.dialogue_done && round.tutor_turns_left > 0 ? (
            <form
              className="row"
              onSubmit={(e) => {
                e.preventDefault();
                if (message.trim()) void send(message.trim());
              }}
            >
              <label htmlFor="msg" className="sr-only">
                Reply to the tutor
              </label>
              <input
                id="msg"
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                maxLength={800}
                placeholder={paused ? "Paused by the facilitator" : "Your reply…"}
                disabled={pending !== null || paused}
                autoComplete="off"
              />
              <button className="primary" disabled={pending !== null || paused || !message.trim()}>
                Send
              </button>
            </form>
          ) : null}
          {!round.dialogue_done && round.tutor_turns_left > 0 ? (
            <div className="row wrap moves" role="group" aria-label="Ask the tutor for">
              {(Object.keys(MOVE_LABEL) as LearnerMove[]).map((m) => (
                <button
                  key={m}
                  type="button"
                  className="ghost small"
                  disabled={pending !== null || paused}
                  onClick={() => void send(message.trim(), newId(), m)}
                >
                  {MOVE_LABEL[m]}
                </button>
              ))}
            </div>
          ) : null}
          <p className="muted small">
            {round.tutor_turns_left} tutor question{round.tutor_turns_left === 1 ? "" : "s"} left.
            The tutor asks questions; your answer stays yours.
          </p>
        </>
      ) : (
        <div className="reflect">
          <h2>Reflect on your own</h2>
          {round.ai_note ? <p className="hint">{round.ai_note}</p> : null}
          <ul>
            {(round.reflection_prompts.length
              ? round.reflection_prompts
              : ["What is the key assumption behind your answer?"]
            ).map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
          <p className="muted small">You can jot notes on paper; you'll revise your answer next.</p>
        </div>
      )}
      <ErrorNote error={error ?? act.error} />
      <div className="row">
        <span className="spacer" />
        {round.dialogue_done ? (
          <span className="muted">Marked done. You'll revise your answer next.</span>
        ) : (
          <button className="primary" disabled={act.busy} onClick={() => void act.run("done")}>
            I'm done exploring
          </button>
        )}
      </div>
    </section>
  );
}

function Revise({ ctx }: { ctx: Ctx }) {
  const { round } = ctx;
  const revised = round.revised;
  const draft = useDraft(ctx, "draft_revised", revised?.text ?? "");
  const act = useAction(ctx);
  const hasInitial = round.initial?.status === "submitted";
  if (revised && revised.status !== "draft") {
    return (
      <section className="panel">
        <h2>Thanks, that's recorded</h2>
        {revised.disposition === "undecided" ? (
          <p className="muted">You're still undecided. That's a fine place to be.</p>
        ) : null}
        {revised.status === "submitted" ? (
          <p className="answer">{revised.unchanged ? "You kept your original answer." : revised.text}</p>
        ) : revised.disposition !== "undecided" ? (
          <p className="muted">You skipped the revision.</p>
        ) : null}
        <p className="muted">Look up: the discussion starts soon.</p>
      </section>
    );
  }
  return (
    <section className="panel">
      <h2 className="question">{round.question}</h2>
      {hasInitial ? (
        <div className="original">
          <span className="label">Your original answer (kept as-is)</span>
          <p className="answer">{round.initial?.text}</p>
        </div>
      ) : null}
      <label htmlFor="revised">Your revised answer</label>
      <textarea
        id="revised"
        rows={6}
        value={draft.text}
        maxLength={2000}
        onChange={(e) => draft.setText(e.target.value)}
        placeholder="Has your thinking changed? Write your answer as it stands now."
      />
      <div className="row wrap">
        {hasInitial && !draft.text ? (
          <button onClick={() => draft.setText(round.initial?.text ?? "")}>Start from my original</button>
        ) : null}
        <span className="spacer" />
        <button disabled={act.busy} onClick={() => void act.run("abstain_revised")}>
          Skip
        </button>
        <button disabled={act.busy} onClick={() => void act.run("undecided_revised", draft.text)}>
          Still undecided
        </button>
        {hasInitial ? (
          <button disabled={act.busy} onClick={() => void act.run("unchanged_revised")}>
            Keep my original
          </button>
        ) : null}
        <button
          className="primary"
          disabled={act.busy || !draft.text.trim()}
          onClick={() => void act.run("submit_revised", draft.text)}
        >
          Submit revision
        </button>
      </div>
      <ErrorNote error={act.error} />
    </section>
  );
}

function HelpButton({ s, token, refresh }: { s: ParticipantSnapshot; token: string; refresh: () => Promise<void> }) {
  const on = s.me.help_requested;
  return (
    <button
      className={on ? "help on" : "help"}
      aria-pressed={on}
      onClick={() => void api.help(s.room.id, token, !on).then(refresh)}
    >
      {on ? "Help requested ✓" : "Ask the facilitator"}
    </button>
  );
}

export function Student() {
  const { roomId = "" } = useParams();
  const token = loadParticipant(roomId);
  const { snapshot: s, receivedAt, error, connected, refresh } = useRoom<ParticipantSnapshot>(roomId, token);
  if (!token) return <Navigate to="/join" replace />;
  if (error?.status === 401) {
    return (
      <main className="narrow">
        <h1>Session not found</h1>
        <p>This room may have ended. <a href="/join">Join again</a></p>
      </main>
    );
  }
  if (!s) return <main className="narrow"><p className="muted">Connecting…</p></main>;

  const phase = s.room.phase;
  const round = s.round;
  const ctx = round ? { roomId, token, round, refresh } : null;
  const inRound = ["THINK", "DIALOGUE", "REVISE"].includes(phase);

  let body: React.ReactNode;
  if (phase === "LOBBY") {
    body = (
      <section className="panel center">
        <h2>You're in, {s.me.alias}.</h2>
        <p className="muted">Waiting for the facilitator to begin.</p>
      </section>
    );
  } else if (phase === "ENDED") {
    body = (
      <section className="panel center">
        <h2>Session ended</h2>
        <p className="muted">Thanks for thinking out loud with us.</p>
      </section>
    );
  } else if (inRound && ctx && !round?.eligible) {
    body = (
      <section className="panel center">
        <h2>This round is already underway</h2>
        <p className="muted">You joined after it started. Watch the discussion; you'll be in the next round.</p>
      </section>
    );
  } else if (s.room.quiet && phase !== "THINK") {
    body = (
      <section className="panel center quiet" aria-live="polite">
        <h2>Screens down</h2>
        <p className="look-up">Look up and talk it through together.</p>
        <p className="muted">Your device will be useful again in a moment. Help is still here if you need it.</p>
      </section>
    );
  } else if (phase === "THINK" && ctx) {
    body = <Think key={ctx.round.id} ctx={ctx} />;
  } else if (phase === "SCAN") {
    body = (
      <section className="panel center">
        <h2>Mapping what the room knows…</h2>
        <p className="muted">Your answer is in. Next you'll explore your reasoning.</p>
      </section>
    );
  } else if (phase === "DIALOGUE" && ctx) {
    body = <Dialogue key={ctx.round.id} ctx={ctx} paused={s.room.paused} />;
  } else if (phase === "REVISE" && ctx) {
    body = <Revise key={ctx.round.id} ctx={ctx} />;
  } else if (phase === "CURATE") {
    body = (
      <section className="panel center">
        <h2>Gathering the room's thinking…</h2>
        <p className="muted">The discussion starts in a moment.</p>
      </section>
    );
  } else {
    body = (
      <section className="panel">
        <p className="look-up">Look up: we're discussing together.</p>
        {s.slide ? <SlideView content={s.slide.content} size="thumb" /> : null}
      </section>
    );
  }

  return (
    <main className="student">
      <header className="bar">
        <span className="brand">{s.room.title}</span>
        <PhaseBadge phase={phase} />
        <span className="spacer" />
        {inRound ? <Timer remaining={s.room.remaining_seconds} receivedAt={receivedAt} paused={s.room.paused} /> : null}
        <span className={`dot ${connected ? "on" : "off"}`} title={connected ? "Connected" : "Reconnecting"} />
      </header>
      {s.room.paused ? <p className="banner">Paused by the facilitator</p> : null}
      {body}
      <footer className="student-foot">
        <HelpButton s={s} token={token} refresh={refresh} />
        <span className="muted small">
          {s.me.alias} · AI tutor {s.me.ai_consent ? "on" : "off"} · sharing {s.me.share_consent ? "on" : "off"}
        </span>
      </footer>
    </main>
  );
}
