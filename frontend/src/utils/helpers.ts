export function maskText(text: string): string {
  return text
    .split("")
    .map((ch) => {
      if (/[A-Z]/.test(ch)) return "X";
      if (/[a-z]/.test(ch)) return "x";
      if (/[0-9]/.test(ch)) return "0";
      return ch;
    })
    .join("");
}

export function getUserToken(): string {
  const key = "retroboard_user_token";
  let token = localStorage.getItem(key);
  if (!token) {
    token = crypto.randomUUID?.() ??
      Array.from(crypto.getRandomValues(new Uint8Array(16)))
        .map((b, i) => ([4, 6, 8, 10].includes(i) ? "-" : "") + b.toString(16).padStart(2, "0"))
        .join("");
    localStorage.setItem(key, token);
  }
  return token;
}

export function getMasterToken(slug: string): string | null {
  return localStorage.getItem(`retroboard_master_${slug}`);
}

export function setMasterToken(slug: string, token: string): void {
  localStorage.setItem(`retroboard_master_${slug}`, token);
}

export function getDisplayName(): string | null {
  return localStorage.getItem("retroboard_display_name");
}

export function setDisplayName(name: string): void {
  localStorage.setItem("retroboard_display_name", name);
}

export interface SessionRecord {
  slug: string;
  name: string;
  joinedAt: string;
  isMaster: boolean;
}

const SESSIONS_KEY = "retroboard_sessions";
const MAX_SESSIONS = 20;

export function getSessions(): SessionRecord[] {
  try {
    return JSON.parse(localStorage.getItem(SESSIONS_KEY) || "[]");
  } catch {
    return [];
  }
}

export function saveSession(slug: string, name: string): void {
  const sessions = getSessions().filter((s) => s.slug !== slug);
  sessions.unshift({
    slug,
    name,
    joinedAt: new Date().toISOString(),
    isMaster: !!getMasterToken(slug),
  });
  localStorage.setItem(SESSIONS_KEY, JSON.stringify(sessions.slice(0, MAX_SESSIONS)));
}
