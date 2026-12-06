import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { api, ApiError } from "../api/client";
import type { ServerInfo } from "../api/types";
import { ErrorNote } from "../components/common";
import { saveParticipant } from "../session/storage";

export function Join() {
  const [params] = useSearchParams();
  const nav = useNavigate();
  const [info, setInfo] = useState<ServerInfo | null>(null);
  const [code, setCode] = useState(params.get("code") ?? "");
  const [alias, setAlias] = useState("");
  const [ai, setAi] = useState(true);
  const [share, setShare] = useState(true);
  const [aggregate, setAggregate] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    api.info().then(setInfo).catch(setError);
  }, []);

  async function join(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api.join(code.trim().toUpperCase(), alias.trim(), ai, share, aggregate);
      saveParticipant(r.room_id, r.token);
      nav(`/s/${r.room_id}`);
    } catch (err) {
      setError(err as ApiError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="narrow">
      <h1>Join the session</h1>
      <form onSubmit={join} className="card">
        <label htmlFor="code">Room code</label>
        <input
          id="code"
          className="code-input"
          value={code}
          onChange={(e) => setCode(e.target.value.toUpperCase())}
          maxLength={8}
          autoComplete="off"
          required
        />
        <label htmlFor="alias">Display name</label>
        <input
          id="alias"
          value={alias}
          onChange={(e) => setAlias(e.target.value)}
          maxLength={40}
          placeholder="A nickname is fine"
          required
        />
        <p className="hint">
          Your name is only visible to the facilitator. Nothing on the shared screen identifies you.
        </p>

        <fieldset className="consent">
          <legend>How your answers are used</legend>
          {info?.ai_enabled ? (
            <>
              <p className="notice">{info.ai_data_notice}</p>
              <label className="check">
                <input type="checkbox" checked={ai} onChange={(e) => setAi(e.target.checked)} />
                <span>
                  <strong>Use the AI tutor.</strong> After you answer on your own, an AI asks you
                  questions to sharpen your thinking. Untick to work with reflection prompts
                  instead.
                </span>
              </label>
            </>
          ) : (
            <p className="notice">AI features are off for this class.</p>
          )}
          <label className="check">
            <input
              type="checkbox"
              checked={share}
              onChange={(e) => setShare(e.target.checked)}
            />
            <span>
              <strong>Share anonymously.</strong> Short excerpts of my answers may appear on the
              shared screen without my name.
            </span>
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={aggregate}
              onChange={(e) => setAggregate(e.target.checked)}
            />
            <span>
              <strong>Count me in room summaries.</strong> My answer may be included in anonymous
              counts on the shared screen (never shown for small groups, never graded).
            </span>
          </label>
          <p className="hint">
            No account or email needed. Room data is deleted after{" "}
            {info?.retention_days ?? 7} days.
          </p>
        </fieldset>
        <button className="primary" type="submit" disabled={busy}>
          Join
        </button>
        <ErrorNote error={error} />
      </form>
    </main>
  );
}
