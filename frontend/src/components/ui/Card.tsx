// Surface of every card (design.md §5): tinted background, 0.5 px border, 12 px corners, shadow.
// Generic: no padding and no meaning of its own; the parent gives the content and the spacing.

import type { ReactNode } from "react";

type CardProps = {
  children: ReactNode;
  /** Extra classes from the parent: padding, hover effect... */
  className?: string;
};

export function Card({ children, className = "" }: CardProps) {
  return (
    <div className={`rounded-xl border-[0.5px] border-line bg-card shadow-card ${className}`}>
      {children}
    </div>
  );
}
