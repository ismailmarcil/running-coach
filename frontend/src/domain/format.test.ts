// Expected strings come from the validated mockup (docs/mockups/overview.html).

import { describe, expect, it } from "vitest";

import {
  formatAxisValue,
  formatCount,
  formatDate,
  formatDateTime,
  formatDistance,
  formatDuration,
  formatEf,
  formatHeartRate,
  formatList,
  formatMinutes,
  formatNameList,
  formatMonth,
  formatPace,
  formatPaceClock,
  formatPercent,
  formatPortionSize,
  formatShortDate,
  formatSignedPercent,
  formatWeekStart,
} from "@/domain/format";

describe("formatDistance", () => {
  it("shows kilometers with 2 decimals", () => {
    expect(formatDistance(10020.5, "en")).toBe("10.02 km");
    expect(formatDistance(5000, "en")).toBe("5.00 km");
  });

  it("follows the locale's decimal separator", () => {
    // Only the number is checked: French puts a non-breaking space before the unit.
    expect(formatDistance(4999.09, "fr")).toContain("5,00");
  });
});

describe("formatDuration", () => {
  it("shows m:ss under one hour", () => {
    expect(formatDuration(3134, "en")).toBe("52:14");
    expect(formatDuration(65, "en")).toBe("1:05");
  });

  it("shows h:mm:ss from one hour, hours going past 24", () => {
    expect(formatDuration(5492, "en")).toBe("1:31:32");
    expect(formatDuration(103210, "en")).toBe("28:40:10");
  });

  it("rounds to the nearest second", () => {
    expect(formatDuration(1933.26, "en")).toBe("32:13");
  });
});

describe("formatPortionSize", () => {
  it("shows the distance with 1 decimal and the timer time", () => {
    expect(formatPortionSize(8234, 3134, "en")).toBe("8.2 km · 52:14");
    expect(formatPortionSize(8000, 1200, "en")).toBe("8.0 km · 20:00");
  });

  it("shows h:mm:ss from one hour", () => {
    expect(formatPortionSize(12480.4, 4350, "en")).toBe("12.5 km · 1:12:30");
  });
});

describe("formatPace", () => {
  it("shows m:ss per km", () => {
    expect(formatPace(342, "en")).toBe("5:42 /km");
  });

  it("rounds before splitting: never 60 seconds", () => {
    expect(formatPace(359.6, "en")).toBe("6:00 /km");
  });

  it("shows a dash when there is no pace", () => {
    expect(formatPace(null, "en")).toBe("–");
  });
});

describe("formatHeartRate", () => {
  it("shows bpm, or a dash without sensor (never 0)", () => {
    expect(formatHeartRate(152, "en")).toBe("152 bpm");
    expect(formatHeartRate(145.4, "en")).toBe("145 bpm"); // an average: whole bpm
    expect(formatHeartRate(null, "en")).toBe("–");
  });
});

describe("formatDate", () => {
  it("shows weekday, month and day", () => {
    expect(formatDate("2026-10-26T18:59:31", "en")).toBe("Mon, Oct 26");
  });

  it("keeps the calendar date of the run, even late in the evening", () => {
    // Would become Jan 1 if the server's timezone were applied to a late local time.
    expect(formatDate("2025-12-31T23:59:00", "en")).toBe("Wed, Dec 31");
  });
});

describe("formatDateTime", () => {
  // \s: depending on the ICU version, Intl puts a normal or a narrow no-break space before AM/PM.
  it("adds the local wall-clock time after the date", () => {
    expect(formatDateTime("2026-10-26T07:42:10", "en")).toMatch(/^Mon, Oct 26 · 7:42\sAM$/);
  });

  it("keeps the time of the run, late in the evening too", () => {
    expect(formatDateTime("2025-12-31T23:59:00", "en")).toMatch(/^Wed, Dec 31 · 11:59\sPM$/);
  });
});

describe("chart labels", () => {
  it("formats the Monday of a week and a month", () => {
    expect(formatWeekStart("2026-10-26", "en")).toBe("Oct 26");
    expect(formatShortDate("2026-09-07", "en")).toBe("Sep 7");
    expect(formatMonth("2026-08-10", "en")).toBe("Aug");
  });

  it("formats y axis graduations with their unit", () => {
    expect(formatAxisValue(10, "kilometer", "en")).toBe("10 km");
    expect(formatAxisValue(2.5, "kilometer", "en")).toBe("2.5 km");
    expect(formatAxisValue(2, "hour", "en")).toBe("2 hr");
    expect(formatAxisValue(4, null, "en")).toBe("4");
  });
});

describe("formatCount", () => {
  it("formats a count with the locale's digits", () => {
    expect(formatCount(4, "en")).toBe("4");
    expect(formatCount(1200, "en")).toBe("1,200");
  });
});

describe("analysis values", () => {
  it("formats the EF with two decimals", () => {
    expect(formatEf(1.1534, "en")).toBe("1.15");
    expect(formatEf(1.1, "en")).toBe("1.10");
  });

  it("formats a percent with one decimal, keeping the sign", () => {
    expect(formatPercent(3.24, "en")).toBe("3.2%");
    expect(formatPercent(-1.4, "en")).toBe("-1.4%");
    expect(formatPercent(12, "en")).toBe("12.0%");
    expect(formatPercent(null, "en")).toBe("–");
    expect(formatEf(null, "en")).toBe("–");
  });

  it("signs a change, except when it rounds to 0", () => {
    expect(formatSignedPercent(6.34, "en")).toBe("+6.3%");
    expect(formatSignedPercent(-2, "en")).toBe("-2.0%");
    expect(formatSignedPercent(0.04, "en")).toBe("0.0%");
  });

  it("joins texts the locale's way", () => {
    expect(formatList(["too short"], "en")).toBe("too short");
    expect(formatList(["a", "b"], "en")).toBe("a and b");
  });
});

describe("formatNameList", () => {
  it("separates names with commas, without 'and' (design.md §6 and §7)", () => {
    expect(formatNameList(["Easy"], "en")).toBe("Easy");
    expect(formatNameList(["Race pace", "Track"], "en")).toBe("Race pace, Track");
    expect(formatNameList(["Easy", "Long", "Trail"], "en")).toBe("Easy, Long, Trail");
  });
});

describe("formatPaceClock", () => {
  it("a pace without its unit", () => {
    expect(formatPaceClock(434, "en")).toBe("7:14");
    expect(formatPaceClock(390, "en")).toBe("6:30");
  });

  it("rounds to the second, like formatPace", () => {
    expect(formatPaceClock(359.6, "en")).toBe("6:00");
    expect(formatPace(434.2, "en")).toBe(`${formatPaceClock(434.2, "en")} /km`);
  });
});

describe("formatMinutes", () => {
  it("whole minutes, rounded to the nearest", () => {
    expect(formatMinutes(6180, "en")).toBe("103 min");
    expect(formatMinutes(6209, "en")).toBe("103 min"); // 103.48
    expect(formatMinutes(6210, "en")).toBe("104 min"); // 103.5: half up
  });

  it("no time at all: 0 min", () => {
    expect(formatMinutes(0, "en")).toBe("0 min");
  });

  it("separators from the locale", () => {
    expect(formatMinutes(90_000, "en")).toBe("1,500 min");
  });
});
