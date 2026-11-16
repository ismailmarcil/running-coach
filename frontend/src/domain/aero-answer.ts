// Aero's answer, from text to segments (spec: front of Aero, "run links"). The model writes
// "[run:ID]" right after the date of a run it mentions ("the long run of Oct 14 [run:19]"):
// that date becomes a link to the run, and the marker is never shown.
// Pure: no React, no DOM. The panel turns the segments into text and links.

/** A piece of the answer: plain text, or a date that links to a run. */
export type AnswerSegment =
  | { kind: "text"; text: string }
  | { kind: "run"; text: string; runId: number };

/** A date as Aero writes it ("Oct 14": English months, V1), a space, then its marker. */
const DATED_RUN = /((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{1,2}) \[run:(\d+)\]/g;

/** A marker left alone (no date right before it), with the spaces in front of it. */
const LONE_MARKER = /\s*\[run:\d+\]/g;

/**
 * "... Oct 14 [run:19] ..." -> text, link "Oct 14" to run 19, text.
 * A marker without a date right before it is removed from the text: never shown raw.
 */
export function parseAnswer(answer: string): AnswerSegment[] {
  const segments: AnswerSegment[] = [];
  const addText = (raw: string) => {
    const text = raw.replace(LONE_MARKER, "");
    if (text !== "") {
      segments.push({ kind: "text", text });
    }
  };

  let end = 0; // where the previous dated run ended
  // matchAll: every match of the pattern, with its position (index) and its groups.
  for (const match of answer.matchAll(DATED_RUN)) {
    addText(answer.slice(end, match.index));
    segments.push({ kind: "run", text: match[1], runId: Number(match[2]) });
    end = match.index + match[0].length;
  }
  addText(answer.slice(end));
  return segments;
}
