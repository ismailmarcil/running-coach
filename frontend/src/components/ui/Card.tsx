// Surface of every card (design.md §5): tinted background, 0.5 px border, 12 px corners, shadow.
// Generic: no padding and no meaning of its own; the parent gives the content and the spacing.

import type { ComponentProps } from "react";

/**
 * The props of a plain <div>: `children`, `className` (extra classes from the parent:
 * padding, hover effect...) and any other attribute, passed on to the card's element
 * (a data-* attribute to find the card in the page, for example).
 */
type CardProps = ComponentProps<"div">;

export function Card({ children, className = "", ...rest }: CardProps) {
  return (
    <div {...rest} className={`rounded-xl border-[0.5px] border-line bg-card shadow-card ${className}`}>
      {children}
    </div>
  );
}
