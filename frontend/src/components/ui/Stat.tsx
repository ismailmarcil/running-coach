// A value with its label above (design.md §3 and §5): activity cards, later the period totals.
// Generic: receives text that is already translated and formatted.

type StatProps = {
  label: string;
  value: string;
};

export function Stat({ label, value }: StatProps) {
  return (
    <div>
      <div className="text-xs text-secondary">{label}</div>
      <div className="text-[15px] font-medium">{value}</div>
    </div>
  );
}
