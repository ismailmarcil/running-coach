"use server"; // every export is a Server Action: called from the browser, run on the Next server

// Label changes made on the Activity page (F10). A thin entry point to the service: the
// browser never talks to the API, it calls this function, and Next runs it on its server.
// A Server Action is public (any client can call it with any arguments): nothing is checked
// here, the API validates the id and the codes, and its HTTP status comes back as is.

import { setActivityLabels, type SaveLabelsResult } from "@/services/labels.service";

/** Replace every label of run `id`; the caller then refreshes the page (router.refresh()). */
export async function saveActivityLabels(id: string, labels: string[]): Promise<SaveLabelsResult> {
  return setActivityLabels(id, labels);
}
