// Tokens live in localStorage so a refresh or reconnect keeps the same identity.
// They are room-scoped capabilities; the server stores only hashes.

export interface InstructorSession {
  roomId: string;
  code: string;
  token: string;
  projectionKey: string;
  title: string;
  createdAt: number;
}

const INSTRUCTOR = "ei:instructor:";
const PARTICIPANT = "ei:participant:";

export function saveInstructor(s: InstructorSession): void {
  localStorage.setItem(INSTRUCTOR + s.roomId, JSON.stringify(s));
}

export function loadInstructor(roomId: string): InstructorSession | null {
  const raw = localStorage.getItem(INSTRUCTOR + roomId);
  return raw ? (JSON.parse(raw) as InstructorSession) : null;
}

export function listInstructorRooms(): InstructorSession[] {
  const out: InstructorSession[] = [];
  for (let i = 0; i < localStorage.length; i++) {
    const k = localStorage.key(i);
    if (k?.startsWith(INSTRUCTOR)) {
      const s = loadInstructor(k.slice(INSTRUCTOR.length));
      if (s) out.push(s);
    }
  }
  return out.sort((a, b) => b.createdAt - a.createdAt);
}

export function forgetInstructor(roomId: string): void {
  localStorage.removeItem(INSTRUCTOR + roomId);
}

export function saveParticipant(roomId: string, token: string): void {
  localStorage.setItem(PARTICIPANT + roomId, token);
}

export function loadParticipant(roomId: string): string | null {
  return localStorage.getItem(PARTICIPANT + roomId);
}

export function forgetParticipant(roomId: string): void {
  localStorage.removeItem(PARTICIPANT + roomId);
}

export function projectionUrl(roomId: string, key: string): string {
  // The capability lives in the fragment: never sent to the server, never in access logs.
  return `${location.origin}/p/${roomId}#key=${encodeURIComponent(key)}`;
}
