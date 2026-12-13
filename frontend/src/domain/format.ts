// Display formatting: API values (SI units, ISO dates) -> text shown to the user.
// Pure functions: no React, no fetch, no import from the project. The locale is a parameter.
// Unit symbols (km, /km, bpm) are universal symbols, not translated text.

/** Shown when a value is absent (e.g. no heart-rate sensor): never "0". */
export const MISSING = "–";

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

/**
 * Size of the analysed portion: 8234 m, 3134 s -> "8.2 km · 52:14" (1:12:30 from one hour).
 * One decimal for the distance: a stretch of a run, not a total. Same text on the Progress
 * tooltip and under the laps chart.
 */
export function formatPortionSize(meters: number, seconds: number, locale: string): string {
  const km = new Intl.NumberFormat(locale, {
    style: "unit",
    unit: "kilometer",
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
  return `${km.format(meters / 1000)} · ${formatDuration(seconds, locale)}`;
}

/** 342 s/km -> "5:42 /km"; null (no distance) -> "–". */
export function formatPace(secondsPerKm: number | null, locale: string): string {
  return secondsPerKm === null ? MISSING : `${formatPaceClock(secondsPerKm, locale)} /km`;
}

/**
 * A pace without its unit: 434 s/km -> "7:14". For a pace axis, whose graduations do not
 * repeat "/km", and under the columns of the heart-rate band chart.
 */
export function formatPaceClock(secondsPerKm: number, locale: string): string {
  return clock(secondsPerKm, locale);
}

/**
 * A duration in whole minutes, rounded to the nearest: 6180 s -> "103 min", 0 -> "0 min"
 * (unit from the locale). For amounts of time, not timer times (formatDuration).
 */
export function formatMinutes(seconds: number, locale: string): string {
  return new Intl.NumberFormat(locale, {
    style: "unit",
    unit: "minute",
    unitDisplay: "short",
  }).format(Math.round(seconds / 60));
}

/** 152 -> "152 bpm", 145.4 (an average) -> "145 bpm"; null (no sensor) -> "–". */
export function formatHeartRate(bpm: number | null, locale: string): string {
  if (bpm === null) {
    return MISSING;
  }
  return `${new Intl.NumberFormat(locale, { maximumFractionDigits: 0 }).format(bpm)} bpm`;
}

/** A count (runs...) with the locale's digits: 4 -> "4". */
export function formatCount(count: number, locale: string): string {
  return new Intl.NumberFormat(locale).format(count);
}

/**
 * Efficiency factor, in m per heartbeat: 1.1534 -> "1.15" (the unit is a translated text);
 * null (no 4-week average at that date) -> "–".
 */
export function formatEf(ef: number | null, locale: string): string {
  if (ef === null) {
    return MISSING;
  }
  return new Intl.NumberFormat(locale, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(ef);
}

/**
 * A value already in percent, one decimal: 3.24 -> "3.2%", -1.4 -> "-1.4%" (sign kept);
 * null (decoupling of a single-lap portion) -> "–".
 */
export function formatPercent(percent: number | null, locale: string): string {
  if (percent === null) {
    return MISSING;
  }
  return new Intl.NumberFormat(locale, {
    style: "percent",
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  }).format(percent / 100);
}

/**
 * A change in percent, always signed, one decimal: 6.34 -> "+6.3%", -2 -> "-2.0%".
 * A change that rounds to 0 has no sign: 0.04 -> "0.0%" (not "+0.0%").
 */
export function formatSignedPercent(percent: number, locale: string): string {
  return new Intl.NumberFormat(locale, {
    style: "percent",
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
    signDisplay: "exceptZero",
  }).format(percent / 100);
}

/** Texts joined the locale's way: ["a"] -> "a", ["a", "b"] -> "a and b". */
export function formatList(items: readonly string[], locale: string): string {
  return new Intl.ListFormat(locale, { type: "conjunction" }).format(items);
}

/** Names separated the locale's way, without "and": ["Easy", "Long"] -> "Easy, Long". */
export function formatNameList(items: readonly string[], locale: string): string {
  return new Intl.ListFormat(locale, { type: "unit", style: "short" }).format(items);
}

/** Local date-time "2026-10-26T18:59:31" -> "Mon, Oct 26". */
export function formatDate(isoLocal: string, locale: string): string {
  return formatCalendarDate(isoLocal, locale, { weekday: "short", month: "short", day: "numeric" });
}

/** Local date-time "2026-10-26T07:42:10" -> "Mon, Oct 26 · 7:42 AM" (activity page header). */
export function formatDateTime(isoLocal: string, locale: string): string {
  const [hours, minutes] = isoLocal.slice(11, 16).split(":").map(Number);
  // Same trick as formatCalendarDate: the wall-clock time is built and read in UTC.
  const time = new Intl.DateTimeFormat(locale, {
    hour: "numeric",
    minute: "2-digit",
    timeZone: "UTC",
  }).format(new Date(Date.UTC(1970, 0, 1, hours, minutes)));
  return `${formatDate(isoLocal, locale)} · ${time}`;
}

/** Monday of a week "2026-10-26" -> "Oct 26" (chart tooltip: "Week of Oct 26"). */
export function formatWeekStart(isoDate: string, locale: string): string {
  return formatShortDate(isoDate, locale);
}

/** Any calendar date "2026-09-07" -> "Sep 7" (dates under the EF chart's x axis). */
export function formatShortDate(isoDate: string, locale: string): string {
  return formatCalendarDate(isoDate, locale, { month: "short", day: "numeric" });
}

/** "2026-08-10" -> "Aug" (month names under the chart's x axis). */
export function formatMonth(isoDate: string, locale: string): string {
  return formatCalendarDate(isoDate, locale, { month: "short" });
}

/**
 * Graduation of a chart's y axis: 10 -> "10 km", 2 -> "2 hr", 4 -> "4" (no unit: runs).
 * At most one decimal: steps can be 0.5.
 */
export function formatAxisValue(
  value: number,
  unit: "kilometer" | "hour" | null,
  locale: string,
): string {
  const options: Intl.NumberFormatOptions = { maximumFractionDigits: 1 };
  return new Intl.NumberFormat(
    locale,
    unit === null ? options : { ...options, style: "unit", unit },
  ).format(value);
}

/**
 * Calendar date of an ISO string ("YYYY-MM-DD", followed or not by a time), formatted.
 * API dates are local calendar dates: they are built and read in UTC, so the server's
 * timezone cannot shift them to another day.
 */
function formatCalendarDate(
  iso: string,
  locale: string,
  options: Intl.DateTimeFormatOptions,
): string {
  const [year, month, day] = iso.slice(0, 10).split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  return new Intl.DateTimeFormat(locale, { ...options, timeZone: "UTC" }).format(date);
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
