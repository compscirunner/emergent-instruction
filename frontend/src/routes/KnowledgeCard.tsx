import type { KnowledgeState } from "../api/types";

const STATUS_LABEL: Record<KnowledgeState["status"], string> = {
  pending: "Scanning answers…",
  complete: "Scan complete",
  partial: "Partial scan",
  unavailable: "Scan unavailable",
  timeout: "Scan ran out of time",
  skipped: "Scan skipped",
  dismissed: "Dismissed (kept off the projector)",
};

const PUBLIC_LABEL: Record<string, string> = {
  demonstrated: "demonstrated",
  partial: "partial",
  mixed: "mixed",
  worth_testing: "worth testing",
  open: "open",
};

/** Presenter-only aggregate view of the knowledge scan. Never names or individual answers. */
export function KnowledgeCard({
  k,
  busy,
  onDismiss,
}: {
  k: KnowledgeState;
  busy: boolean;
  onDismiss?: () => void;
}) {
  const c = k.counts;
  const num = (key: string) => (typeof c[key] === "number" ? (c[key] as number) : 0);
  const ready = ["complete", "partial", "dismissed"].includes(k.status);
  return (
    <section className="side-card knowledge" aria-label="Knowledge scan">
      <h3>Knowledge scan</h3>
      <p className="muted small">{STATUS_LABEL[k.status]}</p>
      <p className="small">
        {k.assessed ?? 0} assessed of {num("submitted")} answers · {num("abstained")} passed or unsure ·{" "}
        {num("missing")} no answer
        {num("not_scored") ? ` · ${num("not_scored")} questioned the question (not scored)` : ""}
        {num("facilitator_excluded") ? " · facilitator's answer kept apart" : ""}
        {num("ai_opt_out") ? ` · ${num("ai_opt_out")} opted out of AI` : ""}
        {num("failed") ? ` · ${num("failed")} not assessed` : ""}
      </p>
      {ready ? (
        <>
          {k.coverage ? (
            <p>
              <strong>
                {k.coverage.demonstrated}/{k.coverage.total}
              </strong>{" "}
              key ideas demonstrated somewhere in the room
            </p>
          ) : null}
          {k.typical_band ? (
            <p className="small">
              Typical answer: <strong>{k.typical_band}</strong>
            </p>
          ) : null}
          <ul className="k-bands">
            {k.bands.map((b) => (
              <li key={b.band}>
                {b.label}: {b.count}
              </li>
            ))}
          </ul>
          <table className="k-concepts">
            <thead>
              <tr>
                <th scope="col">Idea</th>
                <th scope="col" title="supported">✓</th>
                <th scope="col" title="partial">~</th>
                <th scope="col" title="misconception">!</th>
                <th scope="col">Shown as</th>
              </tr>
            </thead>
            <tbody>
              {k.concepts.map((x) => (
                <tr key={x.id}>
                  <th scope="row">{x.description}</th>
                  <td>{x.counts.supported}</td>
                  <td>{x.counts.partial}</td>
                  <td>{x.counts.misconception}</td>
                  <td>{PUBLIC_LABEL[x.public_status]}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted small">
            {k.public_count} answer{k.public_count === 1 ? "" : "s"} eligible for the public
            reveal.
          </p>
        </>
      ) : null}
      <p className="muted small">{k.caveat}</p>
      {onDismiss ? (
        <button className="ghost small" disabled={busy} onClick={onDismiss}>
          Dismiss scan
        </button>
      ) : null}
    </section>
  );
}
