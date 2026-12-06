import { useParams } from "react-router";
import type { ProjectionSnapshot } from "../api/types";
import { Timer } from "../components/common";
import { SlideView } from "../slides/Slide";
import { useRoom } from "../session/useRoom";

function keyFromHash(): string | null {
  const params = new URLSearchParams(location.hash.slice(1));
  return params.get("key");
}

export function Projection() {
  const { roomId = "" } = useParams();
  const key = keyFromHash();
  const { snapshot: s, receivedAt, error } = useRoom<ProjectionSnapshot>(roomId, key);

  if (!key || error?.status === 401) {
    return (
      <main className="projection center">
        <p>This projection link is not valid. Open it from the presenter view.</p>
      </main>
    );
  }
  if (!s) return <main className="projection center" />;

  const { room, counts } = s;
  const joinUrl = `${location.host}/join`;
  let body: React.ReactNode;

  switch (room.phase) {
    case "LOBBY":
      body = (
        <div className="proj-lobby">
          <h1>{room.title}</h1>
          <p className="proj-join">
            Go to <strong>{joinUrl}</strong> and enter
          </p>
          <p className="proj-code" aria-label={`Room code ${room.code.split("").join(" ")}`}>
            {room.code}
          </p>
          <p className="muted">{counts.joined} joined</p>
        </div>
      );
      break;
    case "THINK":
    case "DIALOGUE":
    case "REVISE":
      body = (
        <div className="proj-phase">
          <p className="proj-prompt">{room.phase_prompt}</p>
          <h1>{room.node.question}</h1>
          <div className="proj-meta">
            <Timer remaining={room.remaining_seconds} receivedAt={receivedAt} paused={room.paused} large />
            <span>
              {room.phase === "REVISE" ? counts.revised : counts.submitted} / {counts.eligible}{" "}
              {room.phase === "REVISE" ? "revised" : "answered"}
            </span>
          </div>
          {room.phase === "THINK" ? (
            <p className="proj-hint">
              {room.node.type === "retrieval"
                ? "From memory: no notes, no AI. Gaps are useful to find."
                : "On your own first: no AI, no neighbours, just your best idea."}
            </p>
          ) : null}
          {room.phase === "DIALOGUE" ? <p className="proj-hint">Explore your reasoning privately on your device.</p> : null}
          {room.paused ? <p className="banner">Paused</p> : null}
        </div>
      );
      break;
    case "SCAN":
    case "CURATE":
      body = (
        <div className="proj-phase">
          <p className="proj-prompt">{room.phase_prompt}</p>
          <h1>{room.node.question}</h1>
          <p className="proj-hint">Discussion starting shortly.</p>
        </div>
      );
      break;
    case "ENDED":
      body = (
        <div className="proj-phase">
          <h1>Thanks for thinking together.</h1>
        </div>
      );
      break;
    default:
      body = s.slide ? <SlideView content={s.slide.content} /> : null;
  }

  return (
    <main className="projection" aria-live="polite">
      {body}
      {room.phase !== "LOBBY" && room.phase !== "ENDED" ? (
        <footer className="proj-foot">
          Join: {joinUrl} · <strong>{room.code}</strong>
        </footer>
      ) : null}
    </main>
  );
}
