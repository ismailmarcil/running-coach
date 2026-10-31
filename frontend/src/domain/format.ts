// Display formatting: API values (SI units, ISO dates) -> text shown to the user.
// Pure functions: no React, no fetch, no import from the project. The locale is a parameter.
// Unit symbols (km, /km, bpm) are universal symbols, not translated text.

/** Shown when a value is absent (e.g. no heart-rate sensor): never "0". */
const MISSING = "–";

/** 10020.5 m -> "10.02 km" (unit and separators from the locale). */
export function formatDistance(meters: number, locale: string): string {
  const km = new Intl.NumberFormat(locale, {
    style: "unit",
    unit: "kilometer",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return km.format(meters / 1000);
}

/** Timer time: 3134 s -> "52:14", 5492 s -> "1:31:32", 103210 s -> "28:40:10". */
export function formatDuration(seconds: number, locale: string): string {
  return clock(seconds, locale);
}

/** 342 s/km -> "5:42 /km"; null (no distance) -> "–". */
export function formatPace(secondsPerKm: number | null, locale: string): string {
  return secondsPerKm === null ? MISSING : `${clock(secondsPerKm, locale)} /km`;
}

/** 152 -> "152 bpm"; null (no sensor) -> "–". */
export function formatHeartRate(bpm: number | null, locale: string): string {
  return bpm === null ? MISSING : `${new Intl.NumberFormat(locale).format(bpm)} bpm`;
}

/** Local date-time "2026-10-26T18:59:31" -> "Mon, Oct 26". */
export function formatDate(isoLocal: string, locale: string): string {
  // The API time is the wall-clock time where the run took place: keep its calendar date
  // as is, read in UTC so the server's timezone cannot shift it to another day.
  const [year, month, day] = isoLocal.slice(0, 10).split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  const format = new Intl.DateTimeFormat(locale, {
    weekday: "short",
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
  return format.format(date);
}

/** Seconds -> "m:ss", or "h:mm:ss" from one hour (hours keep counting past 24). */
function clock(totalSeconds: number, locale: string): string {
  const rounded = Math.round(totalSeconds); // round first: 359.6 s gives "6:00", not "5:60"
  const hours = Math.floor(rounded / 3600);
  const minutes = Math.floor((rounded % 3600) / 60);
  const seconds = rounded % 60;
  const plain = new Intl.NumberFormat(locale, { useGrouping: false });
  const twoDigits = new Intl.NumberFormat(locale, { minimumIntegerDigits: 2, useGrouping: false });
  if (hours === 0) {
    return `${plain.format(minutes)}:${twoDigits.format(seconds)}`;
  }
  return `${plain.format(hours)}:${twoDigits.format(minutes)}:${twoDigits.format(seconds)}`;
}
