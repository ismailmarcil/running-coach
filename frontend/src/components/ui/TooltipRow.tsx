// One "label … value" line of a chart tooltip (EF chart, heart-rate band chart): the label in
// the secondary colour, the value right-aligned in 500. Generic: receives translated texts.
// Goes inside a two-column grid (<dl className="grid grid-cols-[1fr_auto] ...">), which lines
// up the values of all the rows.

type TooltipRowProps = {
  label: string;
  value: string;
  /** A thin line above, to set the row apart. */
  separated?: boolean;
};

export function TooltipRow({ label, value, separated = false }: TooltipRowProps) {
  const apart = separated ? "mt-1 border-t-[0.5px] border-line pt-1" : "";
  return (
    <>
      <dt className={apart}>{label}</dt>
      <dd className={`text-right font-medium text-text tabular-nums ${apart}`}>{value}</dd>
    </>
  );
}
