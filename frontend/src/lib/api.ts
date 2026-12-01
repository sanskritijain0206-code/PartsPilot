// Small typed client for the PartsPilot API. Adds the sign-in token and turns errors into readable messages.
import type {
  ApiKeyInfo,
  Finding,
  IntegrationStatus,
  Health,
  PublishResult,
  ReviewDetail,
  ReviewSummary,
  SampleProject,
  TokenResponse,
  User,
  Verdict,
} from "./types";

const BASE = "/api/v1";
const TOKEN_KEY = "partspilot.token";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export const tokenStore = {
  get: (): string | null => {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  set: (token: string) => {
    try {
      localStorage.setItem(TOKEN_KEY, token);
    } catch {
      /* storage unavailable: session-only sign-in */
    }
  },
  clear: () => {
    try {
      localStorage.removeItem(TOKEN_KEY);
    } catch {
      /* ignore */
    }
  },
};

let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(handler: (() => void) | null) {
  onUnauthorized = handler;
}

function errorMessage(status: number, body: unknown): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length) {
      // FastAPI validation errors
      return detail
        .map((d: { loc?: (string | number)[]; msg?: string }) => {
          const field = d.loc?.filter((p) => p !== "body").join(".");
          return field ? `${field}: ${d.msg}` : d.msg;
        })
        .join("; ");
    }
  }
  if (status === 0) return "Can't reach the PartsPilot server. Is the backend running?";
  if (status >= 500) return "The server hit an error. Check the backend logs.";
  return `Request failed (${status}).`;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, errorMessage(0, null));
  }

  if (res.status === 204) return undefined as T;
  const isJson = res.headers.get("content-type")?.includes("application/json");
  const data = isJson ? await res.json().catch(() => null) : await res.text();

  if (!res.ok) {
    if (res.status === 401 && token && !path.startsWith("/auth/login")) onUnauthorized?.();
    throw new ApiError(res.status, errorMessage(res.status, data));
  }
  return data as T;
}

export const api = {
  // Auth
  signup: (email: string, password: string, full_name: string) =>
    request<TokenResponse>("POST", "/auth/signup", { email, password, full_name }),
  login: (email: string, password: string) => request<TokenResponse>("POST", "/auth/login", { email, password }),
  logout: () => request<void>("POST", "/auth/logout"),
  me: () => request<User>("GET", "/auth/me"),
  updateMe: (data: { full_name?: string; rubric?: string }) => request<User>("PATCH", "/auth/me", data),
  changePassword: (current_password: string, new_password: string) =>
    request<void>("POST", "/auth/change-password", { current_password, new_password }),

  // Reviews
  listReviews: () => request<ReviewSummary[]>("GET", "/reviews"),
  samples: () => request<SampleProject[]>("GET", "/reviews/samples"),
  createReview: (repo_url: string, commit_sha?: string, rubric?: string) =>
    request<ReviewSummary>("POST", "/reviews", {
      repo_url,
      commit_sha: commit_sha || null,
      rubric: rubric || null,
    }),
  getReview: (id: string) => request<ReviewDetail>("GET", `/reviews/${id}`),
  rerunReview: (id: string) => request<ReviewSummary>("POST", `/reviews/${id}/rerun`),
  deleteReview: (id: string) => request<void>("DELETE", `/reviews/${id}`),
  decide: (id: string, action: "APPROVE" | "REJECT" | "REQUEST_CHANGES", notes?: string, verdict?: Verdict | null) =>
    request<ReviewDetail>("POST", `/reviews/${id}/decision`, { action, notes: notes || null, verdict: verdict || null }),
  publish: (id: string) => request<PublishResult>("POST", `/reviews/${id}/publish`),
  report: (id: string) => request<string>("GET", `/reviews/${id}/report`),

  // Findings
  updateFinding: (id: string, data: Partial<Pick<Finding, "title" | "description" | "severity" | "reviewer_status" | "reviewer_notes">>) =>
    request<Finding>("PATCH", `/findings/${id}`, data),

  // System
  health: () => request<Health>("GET", "/health"),

  // n8n integration
  integrationStatus: () => request<IntegrationStatus>("GET", "/integrations/status"),
  listApiKeys: () => request<ApiKeyInfo[]>("GET", "/integrations/api-keys"),
  createApiKey: (name: string) => request<ApiKeyInfo & { key: string }>("POST", "/integrations/api-keys", { name }),
  deleteApiKey: (id: string) => request<void>("DELETE", `/integrations/api-keys/${id}`),
  testN8n: () => request<{ ok: boolean; message: string }>("POST", "/integrations/n8n/test"),
};
