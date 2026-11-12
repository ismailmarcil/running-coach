// The only place that calls fetch. Generic: knows the API base URL, not its routes
// (the routes are in services/).

import "server-only"; // build error if a client component imports this file

import { API_URL } from "@/config";

/** Any failure to get data from the API. `status` is null when the API cannot be reached. */
export class ApiError extends Error {
  readonly status: number | null;

  constructor(message: string, status: number | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/**
 * Query parameters; undefined values are left out of the URL. An array is a repeated
 * parameter (?labels=easy&labels=long); an empty array adds nothing.
 */
export type Query = Record<string, string | readonly string[] | undefined>;

/** GET `path` on the API and return its JSON body, typed as T by the caller. */
export async function apiGet<T>(path: string, query: Query = {}): Promise<T> {
  const url = new URL(path, API_URL);
  for (const [name, value] of Object.entries(query)) {
    if (typeof value === "string") {
      url.searchParams.set(name, value);
    } else if (value !== undefined) {
      for (const item of value) {
        url.searchParams.append(name, item); // append, not set: one entry per value
      }
    }
  }
  return request<T>(url, { method: "GET" });
}

/** PUT `body` (sent as JSON) on `path` and return the JSON response, typed as T by the caller. */
export async function apiPut<T>(path: string, body: unknown): Promise<T> {
  return request<T>(new URL(path, API_URL), {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

/** Shared by every method: send, turn any failure into an ApiError, read the JSON body. */
async function request<T>(url: URL, init: RequestInit): Promise<T> {
  let response: Response;
  try {
    // no-store: always fresh data (it changes after each `coach process` or label change)
    response = await fetch(url, { ...init, cache: "no-store" });
  } catch {
    // fetch only throws when there is no answer at all: API stopped, wrong URL...
    throw new ApiError(`API unreachable at ${API_URL}`, null);
  }
  if (!response.ok) {
    throw new ApiError(
      `${init.method} ${url.pathname} failed with status ${response.status}`,
      response.status,
    );
  }
  return (await response.json()) as T;
}
