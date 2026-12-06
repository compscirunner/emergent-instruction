import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { api, ApiError } from "../api/client";
import type { ServerInfo } from "../api/types";
import { ErrorNote } from "../components/common";
import { listInstructorRooms, saveInstructor } from "../session/storage";

export function Home() {
  const nav = useNavigate();
  const [info, setInfo] = useState<ServerInfo | null>(null);
  const [lessons, setLessons] = useState<{ key: string; title: string }[]>([]);
  const [lessonKey, setLessonKey] = useState("");
  const [key, setKey] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const rooms = listInstructorRooms().slice(0, 5);

  useEffect(() => {
    api.info().then(setInfo).catch(setError);
    api
      .lessons()
      .then((ls) => {
        setLessons(ls);
        if (ls[0]) setLessonKey(ls[0].key);
      })
      .catch(setError);
  }, []);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api.createRoom(lessonKey, key);
      saveInstructor({
        roomId: r.room_id,
        code: r.code,
        token: r.instructor_token,
        projectionKey: r.projection_key,
        title: lessons.find((l) => l.key === lessonKey)?.title ?? "",
        createdAt: Date.now(),
      });
      nav(`/teach/${r.room_id}`);
    } catch (err) {
      setError(err as ApiError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="home">
      <header className="home-head">
        <h1>Emergent Instruction</h1>
        <p className="lede">Think first. Question deeply. Discuss together.</p>
      </header>
      <div className="home-cards">
        <section className="card">
          <h2>Join a session</h2>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              nav(`/join?code=${encodeURIComponent(code.trim().toUpperCase())}`);
            }}
          >
            <label htmlFor="code">Room code</label>
            <input
              id="code"
              className="code-input"
              value={code}
              onChange={(e) => setCode(e.target.value.toUpperCase())}
              autoComplete="off"
              autoCapitalize="characters"
              maxLength={8}
              placeholder="ABC234"
              required
            />
            <button className="primary" type="submit" disabled={code.trim().length < 4}>
              Continue
            </button>
          </form>
        </section>

        <section className="card">
          <h2>Facilitate</h2>
          <form onSubmit={create}>
            <label htmlFor="lesson">Lesson</label>
            <select id="lesson" value={lessonKey} onChange={(e) => setLessonKey(e.target.value)}>
              {lessons.map((l) => (
                <option key={l.key} value={l.key}>
                  {l.title}
                </option>
              ))}
            </select>
            {info?.instructor_key_required ? (
              <>
                <label htmlFor="ikey">Facilitator key</label>
                <input
                  id="ikey"
                  type="password"
                  value={key}
                  onChange={(e) => setKey(e.target.value)}
                  required
                />
              </>
            ) : null}
            <button className="primary" type="submit" disabled={busy || !lessonKey}>
              Create room
            </button>
          </form>
          {info ? (
            <p className="muted small">
              AI: {info.provider === "fake" ? "offline demo helper" : info.provider}
            </p>
          ) : null}
          {rooms.length ? (
            <div className="recent">
              <h3>Your recent rooms</h3>
              <ul>
                {rooms.map((r) => (
                  <li key={r.roomId}>
                    <Link to={`/teach/${r.roomId}`}>
                      {r.title || "Room"} · {r.code}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </section>
      </div>
      <ErrorNote error={error} />
    </main>
  );
}
