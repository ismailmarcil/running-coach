// Row of joined buttons, one of them active (design.md §5). Generic: knows nothing about
// periods or metrics; the parent gives the options, their labels and what to do on a click.
// No "use client" here: it takes a function prop (onChange), so only a client component can
// render it, and it runs in the browser as part of that component.

/** One button: the value given back on click, and its (already translated) label. */
export type SegmentOption<T extends string> = {
  value: T;
  label: string;
};

type SegmentedControlProps<T extends string> = {
  options: readonly SegmentOption<T>[];
  /** Value of the active button. */
  value: T;
  onChange: (value: T) => void;
  /** Accessible name of the group, read by screen readers. */
  label: string;
};

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  label,
}: SegmentedControlProps<T>) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-lg border-[0.5px] border-line">
      {options.map((option) => {
        const active = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(option.value)}
            className={`h-[30px] rounded-lg px-2.5 text-[13px] ${
              active ? "bg-accent-soft font-medium text-text" : "text-secondary"
            }`}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
