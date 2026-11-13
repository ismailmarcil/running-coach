// A page section opened by a question (Progress page: "Is my aerobic endurance improving?"),
// then the cards that answer it. Generic: receives an already translated title and any
// content. The cards carry the name of their data, never the question.

import type { ReactNode } from "react";

type QuestionSectionProps = {
  /** Already translated question. */
  title: string;
  children: ReactNode;
};

export function QuestionSection({ title, children }: QuestionSectionProps) {
  return (
    <section className="flex flex-col gap-2.5">
      <h2 className="text-[15px] font-medium">{title}</h2>
      {children}
    </section>
  );
}
