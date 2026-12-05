import { useEffect, useState } from "react";
import type { Phase } from "../api/types";

export function formatSeconds(total: number): string {
  const s = Math.max(0, Math.ceil(total));
  const m = Math.floor(s / 60);
  return `${m}:${String(s % 60).padStart(2, "0")}`;
}

/** Counts down locally from the server's remaining_seconds; never trusts the client clock. */
export function Timer({
  remaining,
  receivedAt,
  paused,
  large = false,
}: {
  remaining: number | null;
  receivedAt: number;
  paused: boolean;
  large?: boolean;
}) {
  const [, setTick] = useState(0);
  useEffect(() => {
    if (remaining === null || paused) return;
    const id = window.setInterval(() => setTick((t) => t + 1), 250);
    return () => window.clearInterval(id);
  }, [remaining, paused]);
  if (remaining === null) return null;
  const left = paused ? remaining : remaining - (performance.now() - receivedAt) / 1000;
  const low = !paused && left <= 15;
  return (
    <span
      className={`timer${large ? " large" : ""}${low ? " low" : ""}${paused ? " paused" : ""}`}
      role="timer"
      aria-label={paused ? "Timer paused" : "Time remaining"}
    >
      {paused ? "⏸ " : ""}
      {formatSeconds(left)}
    </span>
  );
}

export const PHASE_LABEL: Record<Phase, string> = {
  LOBBY: "Lobby",
  PRESENTING: "Presenting",
  THINK: "Think alone",
  SCAN: "Mapping the room",
  DIALOGUE: "Dialogue",
  REVISE: "Revise",
  CURATE: "Preparing discussion",
  DISCUSSION_READY: "Discussion ready",
  DISCUSSION: "Discussion",
  ENDED: "Ended",
};

export function PhaseBadge({ phase }: { phase: Phase }) {
  return <span className={`phase phase-${phase.toLowerCase()}`}>{PHASE_LABEL[phase]}</span>;
}

export function Meter({ label, value, total }: { label: string; value: number; total: number }) {
  const pct = total ? Math.round((value / total) * 100) : 0;
  return (
    <div className="meter">
      <div className="meter-head">
        <span>{label}</span>
        <span>
          {value}/{total}
        </span>
      </div>
      <div
        className="meter-bar"
        role="progressbar"
        aria-label={label}
        aria-valuenow={value}
        aria-valuemin={0}
        aria-valuemax={total}
      >
        <div style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function ErrorNote({ error }: { error: { message: string } | null }) {
  if (!error) return null;
  return (
    <p className="error" role="alert">
      {error.message}
    </p>
  );
}

export function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const id = window.setTimeout(() => setV(value), ms);
    return () => window.clearTimeout(id);
  }, [value, ms]);
  return v;
}
