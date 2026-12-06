import { useState } from "react";
import { Link, useParams } from "react-router";
import { api, ApiError } from "../api/client";
import type { CommandType, InstructorSnapshot, Progress } from "../api/types";
import { ErrorNote, Meter, PhaseBadge, Timer } from "../components/common";
import { SlideView } from "../slides/Slide";
import { loadInstructor, projectionUrl, saveParticipant } from "../session/storage";
import { KnowledgeCard } from "./KnowledgeCard";
import { useRoom } from "../session/useRoom";

function provenanceLabel(p: string): string {
  if (p === "prepared") return "Prepared";
  if (p === "fallback") return "Simple (no AI)";
  if (p.startsWith("curator:")) return "Generated from responses";
  if (p === "knowledge_scan") return "Knowledge scan (provisional)";
  return p;
}

export function Presenter() {
  const { roomId = "" } = useParams();
  const session = loadInstructor(roomId);
  const { snapshot: s, receivedAt, error, connected, refresh } = useRoom<InstructorSnapshot>(
    roomId,
    session?.token ?? null,
  );
  const [busy, setBusy] = useState(false);
  const [cmdError, setCmdError] = useState<ApiError | null>(null);
  const [confirmEnd, setConfirmEnd] = useState(false);
  const [copied, setCopied] = useState(false);
  const [note, setNote] = useState("");

  if (!session) {
    return (
      <main className="narrow">
        <h1>Not your room</h1>
        <p>
          This browser doesn't hold the facilitator key for this room. <Link to="/">Create a room</Link>
        </p>
      </main>
    );
  }
  if (!s) {
    return (
      <main className="narrow">
        <p className="muted">{error ? error.message : "Connecting…"}</p>
      </main>
    );
  }

  const run = async (type: CommandType, args: Record<string, unknown> = {}): Promise<boolean> => {
    setBusy(true);
    setCmdError(null);
    try {
      await api.command(roomId, session.token, type, args, s.room.revision);
      await refresh();
      return true;
    } catch (e) {
      const err = e as ApiError;
      if (err.code === "stale_revision") await refresh(); // someone/something moved first
      setCmdError(err);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const phase = s.room.phase;
  const p = s.progress;
  const timed = ["THINK", "SCAN", "DIALOGUE", "REVISE", "CURATE"].includes(phase);
  const slidePhase = ["PRESENTING", "DISCUSSION_READY", "DISCUSSION"].includes(phase);
  const projUrl = projectionUrl(roomId, session.projectionKey);
  const uncovered = s.objectives.filter((o) => o.required && !o.covered);

  return (
    <main className="presenter">
      <header className="bar">
        <span className="brand">{s.room.title}</span>
        <PhaseBadge phase={phase} />
        <span className="code-chip" title="Join code">
          Code <strong>{s.room.code}</strong>
        </span>
        <span className="spacer" />
        {timed ? <Timer remaining={s.room.remaining_seconds} receivedAt={receivedAt} paused={s.room.paused} /> : null}
        <span className={`dot ${connected ? "on" : "off"}`} title={connected ? "Live" : "Reconnecting"} />
      </header>

      <div className="presenter-grid">
        <section className="stage" aria-label="Current slide">
          <div className="stage-head">
            <span className="muted small">
              {slidePhase && s.slide
                ? `On screen · ${provenanceLabel(s.slide.provenance)}${
                    s.slide.index !== null ? ` · ${s.slide.index + 1}/${s.slide.total}` : ""
                  }`
                : "On screen"}
            </span>
          </div>
          {slidePhase && s.slide ? (
            <SlideView content={s.slide.content} />
          ) : (
            <div className="slide phase-card">
              <p className="slide-kind">{s.room.phase_prompt}</p>
              <h2 className="slide-title">{phase === "LOBBY" ? `Join with code ${s.room.code}` : s.room.node.question}</h2>
            </div>
          )}

          <div className="controls" role="toolbar" aria-label="Session controls">
            {phase === "LOBBY" ? (
              <button className="primary big" disabled={busy} onClick={() => void run("start")}>
                Start lesson
              </button>
            ) : null}
            {slidePhase ? (
              <>
                <button disabled={busy || !s.slide || s.slide.index === 0} onClick={() => void run("prev_slide")}>
                  ◀ Back
                </button>
                <button
                  disabled={busy || !s.slide || s.slide.index === null || s.slide.index + 1 >= (s.slide.total ?? 0)}
                  onClick={() => void run("next_slide")}
                >
                  Next ▶
                </button>
              </>
            ) : null}
            {phase === "PRESENTING" && ["inquiry", "retrieval"].includes(s.room.node.type) ? (
              <button className="primary big" disabled={busy} onClick={() => void run("launch")}>
                {s.room.node.type === "retrieval" ? "Launch retrieval (no AI)" : "Launch inquiry"}
              </button>
            ) : null}
            {phase === "DISCUSSION_READY" ? (
              <button className="primary big ready" disabled={busy} onClick={() => void run("advance")}>
                Start discussion ({s.candidates.length} slide{s.candidates.length === 1 ? "" : "s"})
              </button>
            ) : null}
            {timed ? (
              <>
                {s.room.paused ? (
                  <button className="primary" disabled={busy} onClick={() => void run("resume")}>
                    Resume
                  </button>
                ) : phase !== "CURATE" && phase !== "SCAN" ? (
                  <button disabled={busy} onClick={() => void run("pause")}>
                    Pause
                  </button>
                ) : null}
                {phase !== "CURATE" && phase !== "SCAN" ? (
                  <button disabled={busy} onClick={() => void run("extend", { seconds: 60 })}>
                    +1 min
                  </button>
                ) : null}
                <button disabled={busy} onClick={() => void run("advance")}>
                  {phase === "CURATE"
                    ? "Use simple slides now"
                    : phase === "SCAN"
                      ? "Skip the scan ▶"
                      : "Next phase ▶"}
                </button>
                {phase === "THINK" || phase === "DIALOGUE" ? (
                  <button disabled={busy} onClick={() => void run("skip_ai")} title="Go straight to revision">
                    Skip AI dialogue
                  </button>
                ) : null}
              </>
            ) : null}
            {phase === "DISCUSSION_READY" && s.candidates[0]?.provenance !== "fallback" ? (
              <button disabled={busy} onClick={() => void run("skip_ai")}>
                Use simple slides instead
              </button>
            ) : null}
            <span className="spacer" />
            {phase !== "ENDED" ? (
              confirmEnd ? (
                <>
                  <button className="danger" onClick={() => void run("end").then(() => setConfirmEnd(false))}>
                    Confirm end
                  </button>
                  <button onClick={() => setConfirmEnd(false)}>Cancel</button>
                </>
              ) : (
                <button className="ghost" onClick={() => setConfirmEnd(true)}>
                  End session
                </button>
              )
            ) : null}
          </div>
          <ErrorNote error={cmdError} />

          {(phase === "PRESENTING" || phase === "DISCUSSION") && s.next_nodes.length ? (
            <div className="next-nodes">
              <h3>Where next?</h3>
              <div className="row wrap">
                {s.next_nodes.map((n) => (
                  <button
                    key={n.id}
                    className={n.recommended ? "primary" : ""}
                    disabled={busy}
                    onClick={() => void run("goto_node", { node_id: n.id })}
                  >
                    {n.title}
                    {n.recommended ? " (suggested)" : ""}
                    <span className="node-type">{n.type}</span>
                  </button>
                ))}
              </div>
            </div>
          ) : null}
          {(phase === "PRESENTING" || phase === "DISCUSSION") && !s.next_nodes.length ? (
            <p className="muted">
              End of this path.{" "}
              {uncovered.length
                ? `Not yet covered: ${uncovered.map((o) => o.description).join("; ")}`
                : "All required objectives have been presented."}
            </p>
          ) : null}
        </section>

        <aside className="side">
          {s.degraded ? (
            <p className="banner warn" role="status">
              {s.degraded}
            </p>
          ) : null}

          {s.knowledge ? (
            <KnowledgeCard
              k={s.knowledge}
              busy={busy}
              onDismiss={
                ["complete", "partial"].includes(s.knowledge.status)
                  ? () => void run("dismiss_knowledge")
                  : undefined
              }
            />
          ) : null}

          {s.cue ? (
            <section className="side-card cue">
              <h3>Cue</h3>
              <p>{s.cue}</p>
            </section>
          ) : null}

          <section className="side-card">
            <h3>{phase === "DISCUSSION_READY" ? "Ready to show" : "Up next (only you see this)"}</h3>
            {s.next_slide ? (
              <>
                <SlideView content={s.next_slide.content} size="thumb" />
                {s.next_slide.presenter_notes ? <p className="notes">{s.next_slide.presenter_notes}</p> : null}
                <p className="muted small">
                  {provenanceLabel(s.next_slide.provenance)}
                  {s.next_slide.move ? ` · move: ${s.next_slide.move.replace(/_/g, " ")}` : ""}
                </p>
              </>
            ) : phase === "CURATE" ? (
              <p className="muted">Preparing slides from the room's answers…</p>
            ) : timed ? (
              <p className="muted">Discussion slides will be built from the room's answers.</p>
            ) : (
              <p className="muted">Nothing queued.</p>
            )}
          </section>

          {s.room.round_id && !["PRESENTING", "LOBBY"].includes(phase) ? (
            <section className="side-card">
              <h3>Room</h3>
              <Meter label="Answered" value={p.submitted + p.abstained} total={p.eligible} />
              {s.ai.enabled ? <Meter label="Done exploring" value={p.dialogue_done} total={p.eligible} /> : null}
              <Meter label="Revised" value={p.revised} total={p.eligible} />
              <DispositionLine p={p} />
              <p className="muted small">
                {p.joined} joined · {p.connected} connected
                {p.ai_opt_out ? ` · ${p.ai_opt_out} without AI` : ""}
              </p>
            </section>
          ) : (
            <section className="side-card">
              <h3>Room</h3>
              <p>
                <strong>{p.joined}</strong> joined · {p.connected} connected
              </p>
            </section>
          )}

          {s.help.length ? (
            <section className="side-card help-queue">
              <h3>Help requests</h3>
              <ul>
                {s.help.map((h) => (
                  <li key={h.participant_id}>
                    {h.alias}
                    <button className="ghost small" onClick={() => void run("dismiss_help", { participant_id: h.participant_id })}>
                      Done
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          <section className="side-card">
            <h3>Objectives</h3>
            <ul className="objectives">
              {s.objectives.map((o) => (
                <li key={o.id} className={o.covered ? "covered" : ""}>
                  <span aria-hidden>{o.covered ? "✓" : "○"}</span> {o.description}
                  {o.required ? <span className="req">required</span> : null}
                  <span className="sr-only">{o.covered ? "presented" : "not yet presented"}</span>
                </li>
              ))}
            </ul>
          </section>

          {s.open_questions.length ? (
            <section className="side-card">
              <h3>Open questions</h3>
              <ul>
                {s.open_questions.map((q, i) => (
                  <li key={i}>{q}</li>
                ))}
              </ul>
            </section>
          ) : null}

          {!["LOBBY", "ENDED"].includes(phase) ? (
            <section className="side-card">
              <h3>Room talk</h3>
              <button
                className={s.room.quiet ? "primary" : ""}
                disabled={busy}
                aria-pressed={s.room.quiet}
                onClick={() => void run(s.room.quiet ? "quiet_off" : "quiet_on")}
              >
                {s.room.quiet ? "Screens up" : "Screens down"}
              </button>
              <p className="muted small">
                {s.room.quiet
                  ? phase === "DISCUSSION"
                    ? "Discussion is screens-down: private tutoring is paused."
                    : "Screens down: private tutoring is paused."
                  : "Pause private tutoring for a demo or a whole-room talk."}
              </p>
              <form
                className="row"
                onSubmit={(e) => {
                  e.preventDefault();
                  const text = note.trim();
                  if (text) void run("note", { text }).then((ok) => ok && setNote(""));
                }}
              >
                <label htmlFor="note" className="sr-only">
                  Record an observation or open question
                </label>
                <input
                  id="note"
                  value={note}
                  maxLength={300}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="Note an observation or open question"
                />
                <button disabled={busy || !note.trim()}>Add</button>
              </form>
            </section>
          ) : null}

          {phase !== "ENDED" ? (
            <section className="side-card">
              <h3>Answer too</h3>
              <p className="muted small">
                Optional. Answer the question yourself, privately, on a second tab. The room never
                waits for you.
              </p>
              <button
                disabled={busy}
                onClick={() =>
                  void (async () => {
                    const tab = window.open("about:blank", "_blank");
                    try {
                      const r = await api.facilitatorParticipant(roomId, session.token);
                      saveParticipant(roomId, r.token);
                      if (tab) tab.location.href = `/s/${roomId}`;
                    } catch (e) {
                      tab?.close();
                      setCmdError(e instanceof ApiError ? e : new ApiError(0, "network", String(e)));
                    }
                  })()
                }
              >
                Answer as participant
              </button>
            </section>
          ) : null}

          <section className="side-card">
            <h3>Projector</h3>
            <div className="row wrap">
              <a className="button" href={projUrl} target="_blank" rel="noopener">
                Open projection
              </a>
              <button
                onClick={() =>
                  void navigator.clipboard?.writeText(projUrl).then(() => {
                    setCopied(true);
                    window.setTimeout(() => setCopied(false), 1500);
                  })
                }
              >
                {copied ? "Copied" : "Copy link"}
              </button>
            </div>
            <p className="muted small">
              AI: {s.ai.provider} · tokens {s.usage.tokens_used.toLocaleString()} / {s.usage.budget.toLocaleString()}
            </p>
          </section>
        </aside>
      </div>
    </main>
  );
}

const DISPOSITION_SHORT: Record<string, string> = {
  answered: "answered",
  uncertain: "unsure",
  insufficient_information: "need info",
  question_unclear: "unclear question",
  premise_challenged: "challenged the premise",
  pass: "passed",
  not_submitted: "didn't submit",
  undecided: "still undecided",
};

/** CR-004: how people chose to respond. Counts only; a pass or "unsure" is not wrong. */
function DispositionLine({ p }: { p: Progress }) {
  const parts = Object.entries(p.dispositions ?? {})
    .filter(([d, n]) => d !== "answered" && n)
    .map(([d, n]) => `${n} ${DISPOSITION_SHORT[d] ?? d}`);
  const undecided = p.revised_dispositions?.undecided;
  if (undecided) parts.push(`${undecided} ${DISPOSITION_SHORT.undecided}`);
  return parts.length ? <p className="muted small">{parts.join(" · ")}</p> : null;
}
