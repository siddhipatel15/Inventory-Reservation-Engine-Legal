import i18n from "../i18n";
import type { ApiErrorBody, ApiResponse, TokenPayload } from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api/v1";

// Access token kept strictly in memory (never localStorage) to reduce XSS exposure.
let inMemoryToken: string | null = null;
let refreshPromise: Promise<string | null> | null = null;

export function setAccessToken(token: string | null): void {
  inMemoryToken = token;
}

export function getAccessToken(): string | null {
  return inMemoryToken;
}

export function newIdempotencyKey(prefix = "web"): string {
  return `${prefix}-${crypto.randomUUID()}`;
}

function getCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
  return match ? decodeURIComponent(match[2]) : null;
}

export class ApiClientError extends Error {
  status: number;
  code: string;
  details: Record<string, unknown>;
  requestId?: string | null;

  constructor(status: number, body: ApiErrorBody) {
    super(body.message || body.code);
    this.status = status;
    this.code = body.code;
    this.details = body.details || {};
    this.requestId = body.request_id;
  }
}

async function tryRefreshAccessToken(): Promise<string | null> {
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    try {
      const csrf = getCookie("ire_csrf_token");
      const headers: Record<string, string> = {
        "Accept-Language": i18n.language || "en",
      };
      if (csrf) headers["X-CSRF-Token"] = csrf;
      const res = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers,
      });
      if (!res.ok) {
        setAccessToken(null);
        return null;
      }
      const json = (await res.json()) as ApiResponse<TokenPayload>;
      setAccessToken(json.data.access_token);
      return json.data.access_token;
    } catch {
      return null;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  idempotencyKey?: string;
  signal?: AbortSignal;
  timeoutMs?: number;
  retryOn401?: boolean;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<ApiResponse<T>> {
  const {
    method = "GET",
    body,
    idempotencyKey,
    signal,
    timeoutMs = 15000,
    retryOn401 = true,
  } = options;

  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  if (signal) {
    signal.addEventListener("abort", () => controller.abort(), { once: true });
  }

  const headers: Record<string, string> = {
    "Accept-Language": i18n.language || "en",
  };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (inMemoryToken) {
    headers.Authorization = `Bearer ${inMemoryToken}`;
  }
  if (idempotencyKey) {
    headers["Idempotency-Key"] = idempotencyKey;
  }

  try {
    const res = await fetch(`${API_BASE}${path}`, {
      method,
      credentials: "include",
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });

    if (res.status === 401 && retryOn401 && !path.startsWith("/auth/")) {
      const nextToken = await tryRefreshAccessToken();
      if (nextToken) {
        return apiRequest<T>(path, { ...options, retryOn401: false });
      }
    }

    const contentType = res.headers.get("content-type") || "";
    const parsed = contentType.includes("application/json") ? await res.json() : null;

    if (!res.ok) {
      throw new ApiClientError(
        res.status,
        parsed || {
          success: false,
          code: `HTTP_${res.status}`,
          message: `Request failed with status ${res.status}`,
          details: {},
        },
      );
    }

    return parsed as ApiResponse<T>;
  } finally {
    window.clearTimeout(timer);
  }
}

export async function downloadCsv(path: string, filename: string): Promise<void> {
  const headers: Record<string, string> = {
    "Accept-Language": i18n.language || "en",
  };
  if (inMemoryToken) headers.Authorization = `Bearer ${inMemoryToken}`;
  const res = await fetch(`${API_BASE}${path}`, { credentials: "include", headers });
  if (!res.ok) throw new Error(`Export failed (${res.status})`);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
