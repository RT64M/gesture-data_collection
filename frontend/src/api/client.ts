export class ApiError extends Error {
  status: number;
  payload: unknown;

  constructor(message: string, status: number, payload: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.payload = payload;
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (!headers.has("Content-Type") && !(init?.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  for (const [key, value] of Object.entries(collectTokenHeader())) {
    if (!headers.has(key)) {
      headers.set(key, value);
    }
  }
  const response = await fetch(path, {
    ...init,
    headers,
    credentials: init?.credentials ?? "same-origin",
  });
  if (!response.ok) {
    const payload = await readResponsePayload(response);
    const message = responseErrorMessage(payload) || `${response.status} ${response.statusText}`;
    redirectAdminUnauthorized(path, response.status);
    throw new ApiError(message, response.status, payload);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await readResponsePayload(response)) as T;
}

const COLLECT_TOKEN_KEY_PREFIX = "gesture_atlas.collect_token.";
const memoryCollectTokens = new Map<string, string>();

export function saveCollectToken(sessionId: string, token: string) {
  if (!sessionId || !token) return;
  memoryCollectTokens.set(sessionId, token);
  safeLocalStorage()?.setItem(COLLECT_TOKEN_KEY_PREFIX + sessionId, token);
}

export function collectTokenFor(sessionId: string | string[] | undefined): string {
  const value = Array.isArray(sessionId) ? sessionId[0] : sessionId;
  if (!value) return "";
  return safeLocalStorage()?.getItem(COLLECT_TOKEN_KEY_PREFIX + value) || memoryCollectTokens.get(value) || "";
}

export function collectTokenHeader(sessionId?: string | string[] | undefined): Record<string, string> {
  const token = sessionId === undefined ? tokenFromCurrentCollectRoute() : collectTokenFor(sessionId);
  return token ? { "X-Collect-Token": token } : {};
}

function tokenFromCurrentCollectRoute(): string {
  const match = window.location.pathname.match(/^\/collect\/(?:session|review|retake|cross-evaluation)\/([^/]+)/);
  if (match) return collectTokenFor(match[1]);
  return "";
}

function safeLocalStorage(): Storage | undefined {
  try {
    if (typeof localStorage === "undefined" || typeof localStorage.getItem !== "function" || typeof localStorage.setItem !== "function") {
      return undefined;
    }
    return localStorage;
  } catch {
    return undefined;
  }
}

async function readResponsePayload(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) return undefined;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return text;
  }
}

function responseErrorMessage(payload: unknown): string {
  if (typeof payload === "string") return payload;
  if (!payload || typeof payload !== "object") return "";
  const detail = (payload as { detail?: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object" && "msg" in item) return String((item as { msg: unknown }).msg);
        return "";
      })
      .filter(Boolean)
      .join("; ");
  }
  const message = (payload as { message?: unknown }).message;
  return typeof message === "string" ? message : "";
}

function redirectAdminUnauthorized(path: string, status: number) {
  if (status !== 401 || typeof window === "undefined") return;
  if (!path.startsWith("/api/admin") && !path.startsWith("/api/evaluate")) return;
  if (!window.location.pathname.startsWith("/admin") || window.location.pathname === "/admin/login") return;
  window.location.assign("/admin/login");
}
