// App-wide settings, defined in one place. Other values (default period) are added with
// the first code that needs them.

/** Language of the interface: picks the messages file and the Intl formats. English only in V1. */
export const DEFAULT_LOCALE = "en";

/**
 * Base URL of the FastAPI backend, used by the Next server only (lib/api/client.ts).
 * No NEXT_PUBLIC_ prefix: the value is read on the server at run time and never sent to
 * the browser. Docker sets it to the API container (http://api:8000).
 */
export const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";
