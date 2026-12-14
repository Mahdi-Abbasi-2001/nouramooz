const BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export const OFFLINE = "offline";

export function getToken(): string {
  return typeof window === "undefined" ? "" : localStorage.getItem("token") || "";
}
export function setToken(t: string) { localStorage.setItem("token", t); }
export function logout(expired = false) {
  localStorage.removeItem("token");
  // material saved for offline study belongs to the account that saved it
  if (!expired) Object.keys(localStorage).filter(k => k.startsWith("offline:")).forEach(k => localStorage.removeItem(k));
  location.href = expired ? "/login?expired=1" : "/"; }

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; form?: FormData } = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = { Authorization: `Bearer ${token}` };
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.body); }
  let res: Response;
  try {
    res = await fetch(BASE + path, { method: opts.method || (body ? "POST" : "GET"), headers, body });
  } catch {
    throw new Error(OFFLINE);
  }
  if (res.status === 401 && path !== "/auth/verify") logout(!!token);
  if (!res.ok) {
    let msg = res.statusText;
    try { const j = await res.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch {}
    throw new Error(msg);
  }
  return res.json();
}
export const API_BASE = BASE;
