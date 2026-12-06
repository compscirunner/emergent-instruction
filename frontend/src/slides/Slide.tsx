import type { Excerpt, SlideContent } from "../api/types";

// Slides are rendered from validated structured data only. Text is always rendered
// as React text nodes (escaped); there is no HTML injection path.

function Excerpts({ items }: { items: Excerpt[] }) {
  return (
    <div className={`excerpts n${items.length}`}>
      {items.map((e) => (
        <figure className="excerpt" key={e.label}>
          <blockquote>{e.text}</blockquote>
          <figcaption>
            {e.label}
            {e.revised ? " · revised" : ""}
          </figcaption>
        </figure>
      ))}
    </div>
  );
}

function List({ title, items }: { title: string; items?: string[] }) {
  if (!items?.length) return null;
  return (
    <section className="slide-list">
      <h3>{title}</h3>
      <ul>
        {items.map((x, i) => (
          <li key={i}>{x}</li>
        ))}
      </ul>
    </section>
  );
}

const KIND: Record<SlideContent["type"], string> = {
  anchor: "",
  question: "Question",
  quote: "From the room",
  contrast: "Compare",
  misconception: "A claim to test",
  bridge: "Connecting ideas",
  experiment: "Experiment",
  exploration: "Open exploration",
  summary: "Summary",
  knowledge_reveal: "What the room knows",
  show_call: "Let's look at one together",
};

const STATUS_TEXT: Record<string, string> = {
  demonstrated: "Someone here can explain this",
  partial: "Partly there",
  mixed: "Mixed: let's test it",
  worth_testing: "Worth testing",
  open: "Still open",
};

export function SlideView({ content, size = "full" }: { content: SlideContent; size?: "full" | "thumb" }) {
  const c = content;
  let body: React.ReactNode = null;
  switch (c.type) {
    case "anchor":
      body = c.body ? <p className="slide-body">{c.body}</p> : null;
      break;
    case "question":
      body = <p className="slide-prompt">{c.prompt}</p>;
      break;
    case "quote":
      body = (
        <>
          <Excerpts items={c.excerpts} />
          {c.prompt ? <p className="slide-prompt small">{c.prompt}</p> : null}
        </>
      );
      break;
    case "contrast":
      body = (
        <>
          <Excerpts items={c.excerpts} />
          <p className="slide-prompt small">{c.prompt}</p>
        </>
      );
      break;
    case "misconception":
      body = (
        <>
          <p className="claim">
            <span className="claim-label">Claim:</span> “{c.statement}”
          </p>
          <p className="slide-prompt small">{c.prompt}</p>
        </>
      );
      break;
    case "bridge":
    case "experiment":
      body = <p className="slide-body">{c.body}</p>;
      break;
    case "exploration":
      body = (
        <>
          <p className="slide-prompt">{c.question}</p>
          <div className="slide-lists">
            <List title="What we know" items={c.evidence} />
            <List title="Still uncertain" items={c.uncertainties} />
            <List title="How we could find out" items={c.steps} />
          </div>
        </>
      );
      break;
    case "knowledge_reveal": {
      const max = Math.max(1, ...c.bands.map((b) => b.count));
      body = (
        <>
          {c.bands.length ? (
            <ul className="bands" aria-label="Answers by reasoning shown">
              {c.bands.map((b) => (
                <li key={b.label}>
                  <span className="band-label">{b.label}</span>
                  <span className="band-bar" style={{ width: `${(b.count / max) * 100}%` }} aria-hidden />
                  <span className="band-count">{b.count}</span>
                </li>
              ))}
            </ul>
          ) : null}
          {c.concepts.length ? (
            <ul className="chips">
              {c.concepts.map((k) => (
                <li key={k.label} className={`chip chip-${k.status}`}>
                  <strong>{k.label}</strong> <span>{STATUS_TEXT[k.status]}</span>
                </li>
              ))}
            </ul>
          ) : null}
          {c.coverage ? (
            <p className="coverage">
              {c.coverage.demonstrated} of {c.coverage.total} key ideas already show up in the
              room ({c.total} answers)
            </p>
          ) : null}
          <p className="slide-prompt small">{c.prompt}</p>
        </>
      );
      break;
    }
    case "show_call":
      body = (
        <>
          <Excerpts items={[c.excerpt]} />
          <p className="slide-prompt small">{c.prompt}</p>
          {c.follow_up ? <p className="slide-body small">{c.follow_up}</p> : null}
        </>
      );
      break;
    case "summary":
      body = (
        <ul className="summary">
          {c.points.map((p, i) => (
            <li key={i}>{p}</li>
          ))}
        </ul>
      );
      break;
  }
  return (
    <article className={`slide slide-${c.type} ${size}`} aria-label={`Slide: ${c.title}`}>
      {KIND[c.type] ? <p className="slide-kind">{KIND[c.type]}</p> : null}
      <h2 className="slide-title">{c.title}</h2>
      {body}
      {c.note ? <p className="slide-note">{c.note}</p> : null}
    </article>
  );
}
