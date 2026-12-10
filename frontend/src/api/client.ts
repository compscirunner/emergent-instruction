import type {
  AiScope,
  CommandType,
  Disposition,
  LearnerMove,
  ServerInfo,
  Snapshot,
} from "./types";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(
  method: string,
  path: string,
  opts: { token?: string; body?: unknown } = {},
): Promise<T> {
  const headers: Record<string, string> = {};
  if (opts.token) headers.Authorization = `Bearer ${opts.token}`;
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      headers,
      body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
    });
  } catch {
    throw new ApiError(0, "network", "Can't reach the classroom server. Retrying…");
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = data?.error;
    const msg =
      err?.message ??
      (Array.isArray(data?.detail) ? data.detail[0]?.msg : undefined) ??
      `Request failed (${res.status})`;
    throw new ApiError(res.status, err?.code ?? "error", msg);
  }
  return data as T;
}

// crypto.randomUUID exists only in secure contexts (HTTPS or localhost); a classroom
// server is usually plain http://<laptop-ip>, where it is undefined. getRandomValues
// works everywhere: 16 random bytes as 32 hex characters, the same shape as before.
export function newId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

export interface CreatedRoom {
  room_id: string;
  code: string;
  instructor_token: string;
  projection_key: string;
}

export interface Joined {
  room_id: string;
  participant_id: string;
  token: string;
}

export type ParticipantAction =
  | "draft_initial"
  | "submit_initial"
  | "abstain_initial"
  | "done"
  | "draft_revised"
  | "submit_revised"
  | "unchanged_revised"
  | "undecided_revised"
  | "abstain_revised";

export const api = {
  info: () => request<ServerInfo>("GET", "/api/info"),
  lessons: () => request<{ key: string; id: string; title: string }[]>("GET", "/api/lessons"),
  importLesson: (yaml: string, instructorKey?: string) =>
    request<{ key: string; title: string }>("POST", "/api/lessons/import", {
      body: { yaml, instructor_key: instructorKey || null },
    }),
  createRoom: (lessonKey: string, instructorKey?: string) =>
    request<CreatedRoom>("POST", "/api/rooms", {
      body: { lesson_key: lessonKey, instructor_key: instructorKey || null },
    }),
  join: (
    code: string,
    alias: string,
    aiConsent: boolean,
    shareConsent: boolean,
    aggregateConsent = true,
    aiScope: AiScope = "any",
  ) =>
    request<Joined>("POST", "/api/join", {
      body: {
        code,
        alias,
        ai_consent: aiConsent,
        share_consent: shareConsent,
        aggregate_consent: aggregateConsent,
        ai_scope: aiScope,
      },
    }),
  facilitatorParticipant: (roomId: string, token: string) =>
    request<{ participant_id: string; token: string }>(
      "POST",
      `/api/rooms/${roomId}/facilitator/participant`,
      { token },
    ),
  snapshot: <T extends Snapshot>(roomId: string, token: string) =>
    request<T>("GET", `/api/rooms/${roomId}/snapshot`, { token }),
  command: (
    roomId: string,
    token: string,
    type: CommandType,
    args: Record<string, unknown> = {},
    expectedRevision?: number,
  ) =>
    request<{ revision: number }>("POST", `/api/rooms/${roomId}/commands`, {
      token,
      body: { type, args, idempotency_key: newId(), expected_revision: expectedRevision ?? null },
    }),
  act: (
    roomId: string,
    token: string,
    action: ParticipantAction,
    roundId: string,
    text = "",
    disposition?: Disposition,
  ) =>
    request<void>("POST", `/api/rooms/${roomId}/me/act/${action}`, {
      token,
      body: { round_id: roundId, text, ...(disposition ? { disposition } : {}) },
    }),
  dialogue: (
    roomId: string,
    token: string,
    roundId: string,
    requestId: string,
    message: string,
    move?: LearnerMove,
  ) =>
    request<{ role: string; text: string; mode: string | null }>(
      "POST",
      `/api/rooms/${roomId}/me/dialogue`,
      { token, body: { round_id: roundId, request_id: requestId, message, move: move ?? null } },
    ),
  help: (roomId: string, token: string, on: boolean) =>
    request<void>("POST", `/api/rooms/${roomId}/me/help`, { token, body: { on } }),
  consent: (roomId: string, token: string, ai: boolean, share: boolean, aggregate = true) =>
    request<void>("POST", `/api/rooms/${roomId}/me/consent`, {
      token,
      body: { ai_consent: ai, share_consent: share, aggregate_consent: aggregate },
    }),
  exportRoom: (roomId: string, token: string) =>
    request<unknown>("GET", `/api/rooms/${roomId}/export`, { token }),
};
