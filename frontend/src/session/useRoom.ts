import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api/client";
import type { Snapshot } from "../api/types";

export interface RoomState<T extends Snapshot> {
  snapshot: T | null;
  /** performance.now() when the snapshot arrived; used for local countdowns. */
  receivedAt: number;
  error: ApiError | null;
  connected: boolean;
  refresh: () => Promise<void>;
}

/**
 * Keeps a role-filtered snapshot fresh. The WebSocket only carries notifications;
 * every notification (and every reconnect) re-fetches the authoritative snapshot.
 */
export function useRoom<T extends Snapshot>(roomId: string, token: string | null): RoomState<T> {
  const [snapshot, setSnapshot] = useState<T | null>(null);
  const [receivedAt, setReceivedAt] = useState(0);
  const [error, setError] = useState<ApiError | null>(null);
  const [connected, setConnected] = useState(false);
  const inflight = useRef<Promise<void> | null>(null);
  const again = useRef(false);

  const refresh = useCallback(async () => {
    if (!token) return;
    if (inflight.current) {
      again.current = true; // coalesce bursts of events into one extra fetch
      return inflight.current;
    }
    const run = async () => {
      do {
        again.current = false;
        try {
          const s = await api.snapshot<T>(roomId, token);
          setSnapshot(s);
          setReceivedAt(performance.now());
          setError(null);
        } catch (e) {
          setError(e instanceof ApiError ? e : new ApiError(0, "error", String(e)));
        }
      } while (again.current);
    };
    inflight.current = run().finally(() => {
      inflight.current = null;
    });
    return inflight.current;
  }, [roomId, token]);

  useEffect(() => {
    if (!token) return;
    let ws: WebSocket | null = null;
    let closed = false;
    let retry = 0;
    let timer: number | undefined;
    let ping: number | undefined;

    const connect = () => {
      const proto = location.protocol === "https:" ? "wss" : "ws";
      ws = new WebSocket(`${proto}://${location.host}/ws/rooms/${roomId}`);
      ws.onopen = () => ws?.send(JSON.stringify({ token }));
      ws.onmessage = (ev) => {
        if (ev.data === "pong") return;
        const msg = JSON.parse(ev.data);
        if (msg.type === "hello") {
          retry = 0;
          setConnected(true);
        }
        void refresh();
      };
      ws.onclose = (ev) => {
        setConnected(false);
        if (closed || ev.code === 4401 || ev.code === 4000) return;
        retry = Math.min(retry + 1, 6);
        timer = window.setTimeout(connect, 500 * 2 ** retry * (0.5 + Math.random()));
      };
    };

    void refresh();
    connect();
    ping = window.setInterval(() => ws?.readyState === WebSocket.OPEN && ws.send("ping"), 25000);
    // Safety net in case a notification is lost.
    const poll = window.setInterval(() => void refresh(), 15000);
    return () => {
      closed = true;
      window.clearTimeout(timer);
      window.clearInterval(ping);
      window.clearInterval(poll);
      ws?.close();
    };
  }, [roomId, token, refresh]);

  return { snapshot, receivedAt, error, connected, refresh };
}
