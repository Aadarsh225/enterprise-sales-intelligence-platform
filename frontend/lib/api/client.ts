/**
 * Centralized API client for browser code.
 *
 * Every request goes to the same-origin backend-for-frontend gateway
 * (/api/backend/...), which adds the user's access token server-side.
 * Components never build backend URLs or handle tokens themselves.
 */

const GATEWAY = "/api/backend";

/** Event fired on any 401 so the auth layer can end the session. */
export const UNAUTHORIZED_EVENT = "nexasales:unauthorized";

export type FieldErrors = Record<string, string>;

/** A failed API call with a message that is safe to show to the user. */
export class ApiError extends Error {
  readonly status: number;
  readonly fieldErrors: FieldErrors;

  constructor(status: number, message: string, fieldErrors: FieldErrors = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

/** The backend's success envelope. */
export interface ApiEnvelope<T> {
  success: boolean;
  message: string;
  data: T;
}

interface ValidationIssue {
  loc: (string | number)[];
  msg: string;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isValidationIssue(value: unknown): value is ValidationIssue {
  return isRecord(value) && Array.isArray(value.loc) && typeof value.msg === "string";
}

const DEFAULT_MESSAGES: Record<number, string> = {
  400: "The request could not be processed.",
  401: "Your session has expired. Please sign in again.",
  403: "You do not have permission to perform this action.",
  404: "The requested record was not found.",
  409: "This change conflicts with existing data.",
  422: "Please correct the highlighted fields.",
  500: "An unexpected server error occurred. Please try again.",
  503: "The service is temporarily unavailable. Please try again later.",
};

function defaultMessage(status: number): string {
  return DEFAULT_MESSAGES[status] ?? (status >= 500 ? DEFAULT_MESSAGES[500] : DEFAULT_MESSAGES[400]);
}

/** Pydantic messages such as "Value error, ..." read better without the prefix. */
function cleanValidationMessage(message: string): string {
  return message.replace(/^Value error,\s*/i, "");
}

/** Convert any backend error body into an ApiError. */
export function toApiError(status: number, body: unknown): ApiError {
  if (isRecord(body)) {
    const { detail } = body;

    if (Array.isArray(detail)) {
      const fieldErrors: FieldErrors = {};
      for (const issue of detail.filter(isValidationIssue)) {
        // loc is like ["body", "items", 0, "quantity"]; key it as "items.0.quantity".
        const key = issue.loc.filter((part) => part !== "body").join(".") || "form";
        fieldErrors[key] ??= cleanValidationMessage(issue.msg);
      }
      return new ApiError(status, defaultMessage(status), fieldErrors);
    }

    if (typeof detail === "string" && detail) {
      // 5xx details are generic by design; never surface unexpected internals.
      return new ApiError(status, status >= 500 && status !== 503 ? defaultMessage(status) : detail);
    }

    if (typeof body.message === "string" && body.message) {
      return new ApiError(status, body.message);
    }
  }
  return new ApiError(status, defaultMessage(status));
}

type Method = "GET" | "POST" | "PUT" | "DELETE";

/**
 * Perform a request and return the envelope's `data`.
 * Throws ApiError for every failure, including network errors (status 0).
 */
export async function apiRequest<T>(
  path: string,
  options: { method?: Method; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${GATEWAY}${path}`, {
      method: options.method ?? "GET",
      headers: options.body === undefined ? undefined : { "Content-Type": "application/json" },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      credentials: "same-origin",
      cache: "no-store",
      signal: options.signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, "Unable to reach the server. Check your connection and try again.");
  }

  let body: unknown = null;
  const text = await response.text();
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = null;
    }
  }

  if (!response.ok) {
    if (response.status === 401 && typeof window !== "undefined") {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    throw toApiError(response.status, body);
  }

  if (isRecord(body) && "data" in body) {
    return (body as unknown as ApiEnvelope<T>).data;
  }
  return body as T;
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) => apiRequest<T>(path, { signal }),
  post: <T>(path: string, body: unknown) => apiRequest<T>(path, { method: "POST", body }),
  put: <T>(path: string, body: unknown) => apiRequest<T>(path, { method: "PUT", body }),
  delete: <T>(path: string) => apiRequest<T>(path, { method: "DELETE" }),
};
