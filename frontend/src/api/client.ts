/** Thin fetch wrapper for the backend. Base path is "/api" (nginx in production, Vite proxy in dev). */

export const API_BASE = '/api';
export const TENANT_SLUG = 'acme-manufacturing';

export interface Problem {
  type?: string;
  title: string;
  status: number;
  detail?: string;
  correlation_id?: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly problem: Problem;

  constructor(problem: Problem) {
    super(problem.detail ? `${problem.title}: ${problem.detail}` : problem.title);
    this.name = 'ApiError';
    this.status = problem.status;
    this.problem = problem;
  }
}

export interface ApiResponse<T> {
  status: number;
  body: T;
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE';
  body?: unknown;
  token?: string | null;
  headers?: Record<string, string>;
  /** Statuses that should resolve instead of throwing (for example 202 or 409 on submit). */
  acceptStatuses?: number[];
}

function toProblem(status: number, raw: unknown, fallbackTitle: string): Problem {
  if (raw && typeof raw === 'object') {
    const r = raw as Record<string, unknown>;
    return {
      type: typeof r.type === 'string' ? r.type : undefined,
      title: typeof r.title === 'string' ? r.title : fallbackTitle,
      status,
      detail: typeof r.detail === 'string' ? r.detail : undefined,
      correlation_id: typeof r.correlation_id === 'string' ? r.correlation_id : undefined,
    };
  }
  return { title: fallbackTitle, status };
}

export async function apiRequest<T = unknown>(path: string, options: RequestOptions = {}): Promise<ApiResponse<T>> {
  const headers: Record<string, string> = { Accept: 'application/json', ...options.headers };
  if (options.token) headers.Authorization = `Bearer ${options.token}`;
  let body: string | undefined;
  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(options.body);
  }
  const response = await fetch(`${API_BASE}${path}`, {
    method: options.method ?? 'GET',
    headers,
    body,
    credentials: 'omit',
  });
  const text = await response.text();
  let parsed: unknown = undefined;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = { detail: text.slice(0, 300) };
    }
  }
  const accepted = response.ok || (options.acceptStatuses?.includes(response.status) ?? false);
  if (!accepted) {
    throw new ApiError(toProblem(response.status, parsed, response.statusText || 'Request failed'));
  }
  return { status: response.status, body: parsed as T };
}

export async function apiGet<T>(path: string, token: string | null): Promise<T> {
  return (await apiRequest<T>(path, { token })).body;
}

export async function apiPost<T>(path: string, token: string | null, body?: unknown): Promise<T> {
  return (await apiRequest<T>(path, { method: 'POST', token, body })).body;
}

/** Requests a demo token from the dev issuer. The backend refuses this when APP_ENV=production. */
export async function requestDevToken(role: 'viewer' | 'analyst' | 'procurement_manager'): Promise<string> {
  const { body } = await apiRequest<{ access_token: string }>('/v1/auth/dev-token', {
    method: 'POST',
    body: { subject: `${role}@acme.example`, tenant: TENANT_SLUG, role },
  });
  return body.access_token;
}
