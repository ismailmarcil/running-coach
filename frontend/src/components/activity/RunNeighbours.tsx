import Link from "next/link";

import { activityHref } from "@/domain/query-string";
import { getT } from "@/i18n/server";

type RunNeighboursProps = {
  /** Id of the previous (older) run, or null for the first run. */
  previousId: number | null;
  /** Id of the next (newer) run, or null for the last run. */
  nextId: number | null;
  /** Query of the page, as it is: the neighbour's "←" returns to the same page. */
  query: string;
};

/**
 * "‹ Previous run" on the left, "Next run ›" on the right, above the run card (design.md §7).
 * A server component: plain links, no JavaScript. At either end the link is replaced by the
 * same text, invisible, so that the other one keeps its side.
 */
export function RunNeighbours({ previousId, nextId, query }: RunNeighboursProps) {
  const t = getT();
  return (
    <div className="flex justify-between text-[13px]">
      <NeighbourLink id={previousId} query={query} text={t("activity.previousRun")} />
      <NeighbourLink id={nextId} query={query} text={t("activity.nextRun")} />
    </div>
  );
}

/** One side: a link to the neighbour, or its text hidden (visibility: hidden keeps its place). */
function NeighbourLink({ id, query, text }: { id: number | null; query: string; text: string }) {
  if (id === null) {
    // invisible: not shown, not focusable, not read by screen readers, but still takes its room
    return <span className="invisible">{text}</span>;
  }
  return (
    <Link href={activityHref(id, query)} className="text-secondary hover:text-accent">
      {text}
    </Link>
  );
}
