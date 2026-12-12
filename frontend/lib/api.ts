"use client";

import useSWR, { mutate as globalMutate, type SWRConfiguration } from "swr";

const TOKEN_KEY = "dropai-token";

/** Empty locally (Next proxies /api); on GitHub Pages the browser talks to the backend on this PC directly. */
export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

export function getToken(): string {
  if (typeof window === "undefined") return "";
  return window.localStorage.getItem(TOKEN_KEY) ?? "";
}

export function setToken(token: string) {
  if (token) window.localStorage.setItem(TOKEN_KEY, token);
  else window.localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  reasons: string[];
  constructor(status: number, message: string, reasons: string[] = []) {
    super(message);
    this.status = status;
    this.reasons = reasons;
  }
}

function errorMessage(detail: unknown, status: number): [string, string[]] {
  if (typeof detail === "string") return [detail, []];
  if (detail && typeof detail === "object" && "message" in detail) {
    const d = detail as { message: string; reasons?: string[] };
    return [d.message, d.reasons ?? []];
  }
  if (Array.isArray(detail)) return [detail.map((d) => d.msg ?? String(d)).join("; "), []];
  if (status === 401) return ["API-Token fehlt oder ist falsch (Einstellungen → Zugang).", []];
  return [`Anfrage fehlgeschlagen (HTTP ${status})`, []];
}

export async function api<T = unknown>(path: string, method = "GET", body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError(0, "Backend nicht erreichbar. Läuft der Server auf Port 8000?");
  }
  if (!res.ok) {
    let detail: unknown = null;
    try {
      detail = (await res.json()).detail;
    } catch {
      /* not json */
    }
    const [msg, reasons] = errorMessage(detail, res.status);
    throw new ApiError(res.status, msg, reasons);
  }
  const ct = res.headers.get("content-type") ?? "";
  return (ct.includes("json") ? res.json() : res.text()) as Promise<T>;
}

export function useApi<T>(path: string | null, config?: SWRConfiguration) {
  return useSWR<T>(path, (p: string) => api<T>(p), { refreshInterval: 0, revalidateOnFocus: true, ...config });
}

/** Re-fetch every cached GET whose key starts with one of the prefixes (or everything). */
export function refresh(...prefixes: string[]) {
  return globalMutate((key) => typeof key === "string" && (!prefixes.length || prefixes.some((p) => key.startsWith(p))));
}

// ------------------------------------------------------------------ formatting
const eurFmt = new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR" });
export const eur = (v: number | null | undefined) => (v == null ? "–" : eurFmt.format(v));
export const num = (v: number | null | undefined, digits = 0) =>
  v == null ? "–" : v.toLocaleString("de-DE", { maximumFractionDigits: digits, minimumFractionDigits: digits });
export const pct = (v: number | null | undefined, digits = 1) => (v == null ? "–" : `${num(v, digits)} %`);

export function toDate(iso: string | null | undefined): Date | null {
  if (!iso) return null;
  // Backend sends UTC; older rows may lack the zone suffix.
  const hasZone = /Z$|[+-]\d\d:\d\d$/.test(iso);
  return new Date(hasZone ? iso : `${iso}Z`);
}

export function when(iso: string | null | undefined): string {
  const d = toDate(iso);
  if (!d) return "–";
  const diff = (Date.now() - d.getTime()) / 1000;
  if (diff >= 0 && diff < 60) return "gerade eben";
  if (diff >= 0 && diff < 3600) return `vor ${Math.round(diff / 60)} Min.`;
  if (diff >= 0 && diff < 86400) return `vor ${Math.round(diff / 3600)} Std.`;
  return d.toLocaleString("de-DE", { day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit" });
}

export const day = (iso: string | null | undefined) =>
  toDate(iso)?.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" }) ?? "–";

export function errorText(e: unknown): string {
  if (e instanceof ApiError) return e.reasons.length ? `${e.message}: ${e.reasons.join(" ")}` : e.message;
  return e instanceof Error ? e.message : String(e);
}
