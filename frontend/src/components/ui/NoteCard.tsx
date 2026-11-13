// A short note in a card, marked by an accent line on its left: who speaks, then the text
// (Progress page: Garmin Coach, for now a placeholder sentence, later Mistral's text).
// Generic: receives already translated texts.

import { Card } from "@/components/ui/Card";

type NoteCardProps = {
  /** Who speaks ("Garmin Coach"), in the accent color. */
  title: string;
  text: string;
};

export function NoteCard({ title, text }: NoteCardProps) {
  return (
    // self-start: in a grid row, the note keeps its own height instead of the chart's.
    // border-l-2 border-l-accent: the left side only, over the card's 0.5 px border.
    <Card className="self-start border-l-2 border-l-accent p-3.5">
      <div className="mb-1.5 text-xs font-medium text-accent">{title}</div>
      <p className="text-[13px] leading-normal text-text">{text}</p>
    </Card>
  );
}
