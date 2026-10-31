// Short, discreet message in place of missing content (design.md §6, "États"):
// no run in the period now, later loading and API errors.

type StateMessageProps = {
  /** Already translated text. */
  message: string;
};

export function StateMessage({ message }: StateMessageProps) {
  return <p className="py-6 text-center text-[13px] text-secondary">{message}</p>;
}
