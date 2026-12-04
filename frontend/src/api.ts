import { useCallback, useEffect, useState } from "react";

export class ApiError extends Error {
  constructor(public status: number, public body: any) {
    super(errText(body));
  }
}

export function errText(b: any): string {
  if (!b) return "Something went wrong";
  if (typeof b === "string") return b;
  if (Array.isArray(b)) return b.map(errText).join("; ");
  if (b.detail && !b.blockers) return String(b.detail);
  if (b.blockers) return `${b.detail ?? "Blocked"}: ${b.blockers.map((x: any) => x.message ?? x).join("; ")}`;
  const first = Object.entries(b)[0];
  return first ? `${first[0]}: ${errText(first[1])}` : "Something went wrong";
}

const csrf = () => document.cookie.match(/csrftoken=([^;]+)/)?.[1] ?? "";
export const participantToken = {
  get: () => sessionStorage.getItem("ptoken") ?? "",
  set: (t: string) => sessionStorage.setItem("ptoken", t),
};

type Opts = { method?: string; body?: unknown; form?: FormData; participant?: boolean; headers?: Record<string, string> };

export async function api<T = any>(path: string, o: Opts = {}): Promise<T> {
  const headers: Record<string, string> = { "X-CSRFToken": csrf(), ...(o.headers ?? {}) };
  if (o.participant) headers["X-Participant-Token"] = participantToken.get();
  let body: BodyInit | undefined;
  if (o.form) body = o.form;
  else if (o.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(o.body);
  }
  const r = await fetch(`/api/${path}`, { method: o.method ?? (body ? "POST" : "GET"), credentials: "same-origin", headers, body });
  if (r.status === 204) return undefined as T;
  const data = await r.json().catch(() => null);
  const signedOut = r.status === 401 || (r.status === 403 && String(data?.detail ?? "").toLowerCase().includes("credentials"));
  if (signedOut && !o.participant && !path.startsWith("auth/")) window.dispatchEvent(new Event("session-expired"));
  if (!r.ok) throw new ApiError(r.status, data);
  return data as T;
}

export async function download(path: string, filename: string) {
  const r = await fetch(`/api/${path}`, { credentials: "same-origin" });
  if (!r.ok) throw new ApiError(r.status, await r.json().catch(() => null));
  const url = URL.createObjectURL(await r.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  a.click();
  URL.revokeObjectURL(url);
}

/** Dropdown data (evidence types, materials, languages, sectors, segments, KPIs) comes from Settings, never from code. */
let lookupCache: Promise<any> | null = null;
export const invalidateLookups = () => { lookupCache = null; };
export function useLookups() {
  const [data, setData] = useState<any>(null);
  useEffect(() => {
    lookupCache = lookupCache ?? api("lookups/");
    lookupCache.then(setData).catch(() => { lookupCache = null; });
  }, []);
  return {
    data,
    list: (key: string): { code: string; label: string }[] => data?.lists?.[key] ?? [],
    sectors: (data?.sectors ?? []) as string[],
    segments: (data?.segments ?? []) as { code: string; name: string }[],
    kpis: (data?.kpis ?? {}) as Record<string, { name: string; unit: string; direction: string }>,
  };
}

/** Half-up rounding of a decimal string to one place, so figures match the reports exactly. */
export function round1(v: string | number | null | undefined): string {
  if (v === null || v === undefined || v === "") return "—";
  const m = String(v).match(/^(-?)(\d+)(?:\.(\d+))?$/);
  if (!m) return String(v);
  const [, sign, int, frac = ""] = m;
  const f = (frac + "00").slice(0, 2);
  let n = BigInt(int + f[0]);
  if (Number(f[1]) >= 5) n += 1n;
  const s = n.toString().padStart(2, "0");
  return `${sign}${s.slice(0, -1)}.${s.slice(-1)}`;
}

export function useLoad<T = any>(path: string | null, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) return;
    let live = true;
    setLoading(true);
    api<T>(path)
      .then((d) => live && (setData(d), setError("")))
      .catch((e) => live && setError(errText(e.body ?? e.message)))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, tick, ...deps]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, error, loading, reload, setData };
}
