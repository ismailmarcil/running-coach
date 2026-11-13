// Floating menu of check rows in columns of groups (design.md §5), opened by a text link.
// Generic: knows nothing about runs or labels; the parent gives the groups (ids and state),
// how to name them (already translated texts), what each click does, and the footer.
// No "use client" here, as SegmentedControl: it takes function props, so only a client
// component can render it, and it runs in the browser as part of that component.

import { useState, type ReactNode } from "react";

import { Card } from "@/components/ui/Card";
import { useClickOutside } from "@/hooks/useClickOutside";

/** Mark of a row: a check, a dash (part of a group checked, headers only) or nothing. */
export type CheckMark = "checked" | "partial" | "unchecked";

/**
 * One column: its rows, and the header's own mark (shown with three-state headers only).
 * A disabled group or row is shown greyed and cannot be clicked (e.g. a choice that does not
 * apply here); disabled rows of a group come with a disabled header.
 */
export type CheckGroup<G extends string> = {
  id: G;
  mark: CheckMark;
  disabled?: boolean;
  items: { id: string; checked: boolean; disabled?: boolean }[];
};

type CheckMenuProps<G extends string> = {
  /** Text of the opening link. */
  trigger: string;
  /**
   * accent: a link ("Edit"); plain: a sober text ("All runs ▾", page header); label: as a
   * card's label (12 px, secondary), for a filter inside a card's title line.
   */
  triggerTone?: "accent" | "plain" | "label";
  /** Accessible name of the panel, read by screen readers. */
  label: string;
  groups: CheckGroup<G>[];
  /** Text of a group header and of a row, from their ids. */
  groupTitle: (id: G) => string;
  itemLabel: (id: string) => string;
  onToggleItem: (id: string) => void;
  /** When given, each group header is clickable and shows its three-state mark. */
  onToggleGroup?: (id: G) => void;
  /** Content of the bottom row; `close` closes the menu (a "Done" link). */
  footer: (close: () => void) => ReactNode;
  /**
   * Side of the panel. It is placed under the nearest `relative` ancestor, chosen by the
   * parent (the whole "Type:" row on the Activity page, the filter on the Overview).
   */
  align?: "left" | "right";
};

const LINK = "text-[13px] text-accent";
const TRIGGER: Record<"accent" | "plain" | "label", string> = {
  accent: LINK,
  plain: "h-[30px] px-1 text-[13px] text-text",
  label: "text-xs text-secondary",
};
const GROUP_TITLE = "mb-1.5 text-[11px] tracking-[.02em] uppercase"; // as in the mockup

export function CheckMenu<G extends string>({
  trigger,
  triggerTone = "accent",
  label,
  groups,
  groupTitle,
  itemLabel,
  onToggleItem,
  onToggleGroup,
  footer,
  align = "left",
}: CheckMenuProps<G>) {
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);
  // The link and the panel are "inside": a click on the link toggles, anywhere else closes.
  const ref = useClickOutside<HTMLDivElement>(open, close);

  return (
    <div ref={ref}>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((current) => !current)}
        className={TRIGGER[triggerTone]}
      >
        {trigger}
      </button>
      {open && (
        // w-[min(540px,calc(100vw-32px))]: about 540 px, never wider than the screen minus
        // its margins. top-full + mt-2: just under the positioned ancestor.
        <Card
          className={`absolute top-full z-20 mt-2 w-[min(540px,calc(100vw-32px))] px-4 py-3.5 ${
            align === "right" ? "right-0" : "left-0"
          }`}
        >
          {/* Columns side by side; stacked under 560 px of screen width (min-[560px]:). */}
          <div role="group" aria-label={label} className="flex flex-col gap-3.5 min-[560px]:flex-row">
            {groups.map((group) => (
              // min-w-0: lets a column shrink below its longest name instead of overflowing
              <div key={group.id} className="min-w-0 flex-1">
                {onToggleGroup === undefined ? (
                  <div className={`${GROUP_TITLE} text-muted`}>{groupTitle(group.id)}</div>
                ) : group.disabled === true ? (
                  // Greyed, not clickable; an empty mark keeps the title aligned with the others.
                  <div className={`${GROUP_TITLE} flex items-center gap-2 text-muted`}>
                    <Mark mark="unchecked" />
                    {groupTitle(group.id)}
                  </div>
                ) : (
                  <button
                    type="button"
                    role="checkbox"
                    aria-checked={ariaChecked(group.mark)}
                    onClick={() => onToggleGroup(group.id)}
                    className={`${GROUP_TITLE} flex items-center gap-2 font-medium text-secondary`}
                  >
                    <Mark mark={group.mark} />
                    {groupTitle(group.id)}
                  </button>
                )}
                {group.items.map((item) => (
                  <CheckRow
                    key={item.id}
                    label={itemLabel(item.id)}
                    checked={item.checked}
                    disabled={item.disabled}
                    onClick={() => onToggleItem(item.id)}
                  />
                ))}
              </div>
            ))}
          </div>
          <div className="mt-2.5 flex items-center justify-between gap-3 border-t-[0.5px] border-line pt-2.5">
            {footer(close)}
          </div>
        </Card>
      )}
    </div>
  );
}

type CheckRowProps = {
  label: string;
  checked: boolean;
  /** Greyed and not clickable. */
  disabled?: boolean;
  onClick: () => void;
};

/** Look of a row: checked, unchecked, or disabled (greyed, no hover background). */
function rowTone(checked: boolean, disabled: boolean): string {
  if (disabled) {
    return "cursor-default text-muted opacity-55";
  }
  return `hover:bg-accent-soft ${checked ? "font-medium text-text" : "text-secondary"}`;
}

/** One row: the mark, then the label. Exported for rows outside the columns ("Unlabelled"). */
export function CheckRow({ label, checked, disabled = false, onClick }: CheckRowProps) {
  return (
    <button
      type="button"
      role="checkbox"
      aria-checked={checked}
      // disabled: the browser ignores clicks and screen readers announce it as unavailable
      disabled={disabled}
      onClick={onClick}
      // -ml-1.5 with px-1.5: the hover background goes past the column, the mark stays aligned
      className={`-ml-1.5 flex w-full items-center gap-2 rounded-md px-1.5 py-1 text-left text-[13px] ${rowTone(
        checked,
        disabled,
      )}`}
    >
      <Mark mark={checked ? "checked" : "unchecked"} />
      {label}
    </button>
  );
}

type MenuLinkProps = {
  label: string;
  onClick: () => void;
};

/** A text link of the footer ("Done", "Clear"), same look as the accent opening link. */
export function MenuLink({ label, onClick }: MenuLinkProps) {
  return (
    <button type="button" onClick={onClick} className={LINK}>
      {label}
    </button>
  );
}

/**
 * The mark, drawn in SVG (no text to translate): a check, a dash, or an empty slot of the
 * same width so that the labels stay aligned. The state is also in aria-checked: never
 * conveyed by the color alone.
 */
function Mark({ mark }: { mark: CheckMark }) {
  return (
    <svg
      viewBox="0 0 12 12"
      aria-hidden="true"
      className="size-3.5 shrink-0 text-accent"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {mark === "checked" && <path d="M2.5 6.5 5 9l4.5-6" />}
      {mark === "partial" && <path d="M3 6h6" />}
    </svg>
  );
}

/** aria-checked of a three-state checkbox: "mixed" for a partly checked group. */
function ariaChecked(mark: CheckMark): boolean | "mixed" {
  return mark === "partial" ? "mixed" : mark === "checked";
}
