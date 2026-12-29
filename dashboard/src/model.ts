export interface Repo {
  id: string;
  full_name: string;
  fixture: string;
  default_branch: string;
  suggestion: string;
  role: string;
}
export interface Run {
  id: string;
  serial_no: number;
  task_id: string;
  repository_id: string;
  issue: string;
  fixture: string;
  full_name: string;
  status: string;
  attempt: number;
  actions: string[];
  base_ref: string;
  base_sha: string;
  created_at: string;
  updated_at: string;
  verified_at: string | null;
  finished_at: string | null;
  stop_code?: string;
  version: number;
  revision?: { number: number };
  usage?: { checks: number; latency_ms: number; model_calls: number };
  publication?: { branch: string; commit_sha: string; state: string };
}
export interface Check {
  check: string;
  outcome: string;
  count?: number;
  file?: string;
  line?: number;
}
export interface Revision {
  revision: number;
  base_sha: string;
  patch_digest: string;
  evidence_digest: string;
  diff: string;
  baseline: Check[];
  attempts: {
    number: number;
    failure?: string;
    source: string;
    checks: Check[];
    review?: { findings: { code: string; path: string; line: number }[] };
  }[];
  review: { passed?: boolean };
}
export interface Progress {
  seq: number;
  kind: string;
  emitted_at: string;
  payload: {
    check?: string;
    outcome?: string;
    status: string;
    reason?: string;
    latency_ms?: number;
  };
}
export const active = ["QUEUED", "VERIFYING", "APPROVED", "PUBLISHING"];
export const labels: Record<string, string> = {
  WAITING_APPROVAL: "In review",
  SIMULATED: "Simulated",
  REJECTED: "Rejected",
  CANCELLED: "Cancelled",
  APPROVED: "Approved",
  BLOCKED: "Blocked",
  VERIFYING: "Verifying",
  PUBLISHING: "Publishing",
  QUEUED: "Queued",
  FAILED: "Failed",
};
export const nameOf = (run: Run | Repo) => run.full_name.split("/").pop();
export const seconds = (r: Run) =>
  Math.max(
    0,
    (Date.parse(r.verified_at || r.finished_at || r.updated_at) -
      Date.parse(r.created_at)) /
      1000,
  );
export function duration(s: number) {
  return s < 60
    ? Math.round(s) + "s"
    : Math.floor(s / 60) + "m " + Math.round(s % 60) + "s";
}
export function age(date: string, now: number) {
  const minutes = Math.floor((now - Date.parse(date)) / 60000);
  return minutes < 1
    ? "Just now"
    : minutes < 60
      ? minutes + "m ago"
      : minutes < 1440
        ? Math.floor(minutes / 60) + "h ago"
        : Math.floor(minutes / 1440) + "d ago";
}
export async function api<T>(
  path: string,
  body?: unknown,
  key?: string,
): Promise<T> {
  const request = () => fetch("/api/v1/" + path, {
    method: body ? "POST" : "GET",
    headers: {
      "X-Patchwork": "dashboard",
      "Content-Type": "application/json",
      ...(key ? { "Idempotency-Key": key } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  // A connection reset during navigation can lose an in-flight read. Never
  // replay a write or retry a server response (including access denials).
  const response = await request().catch(async (error: unknown) => {
    if (body !== undefined || !(error instanceof TypeError)) throw error;
    await new Promise((resolve) => window.setTimeout(resolve, 350));
    return request();
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(payload.message || "Workspace unavailable");
  }
  return await response.json();
}
export function changes(diff: string) {
  const lines = diff.split("\n");
  return [
    lines.filter((l) => l.startsWith("+") && !l.startsWith("+++")).length,
    lines.filter((l) => l.startsWith("-") && !l.startsWith("---")).length,
  ];
}
