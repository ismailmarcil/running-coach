// Readable names for the API types generated in schema.ts, so that no other file writes
// components["schemas"][...]. Aliases only: the shapes always come from the backend.

import type { components } from "./schema";

type Schemas = components["schemas"];

/** One run as listed (backend: ActivityCard). Named Activity to leave ActivityCard to the component. */
export type Activity = Schemas["ActivityCard"];

/** One run with all its laps: { card: Activity, laps: [...] } (GET /api/activities/{id}). */
export type ActivityDetail = Schemas["ActivityDetail"];

/** The run just before or after another one, by start time: { id } (GET /api/activities/{id}/neighbour). */
export type ActivityNeighbour = Schemas["ActivityNeighbour"];

/** Which neighbour of a run: "previous" (older) or "next" (newer). */
export type NeighbourDirection = Schemas["NeighbourDirection"];

/** One lap of a run, with its running totals (backend: LapSummary). */
export type Lap = Schemas["LapSummary"];

/** One ISO week: totals and its runs (backend: WeekSummary). */
export type Week = Schemas["WeekSummary"];

/** Response of /api/weeks: { weeks: Week[] }, the envelope where period totals will be added. */
export type WeekList = Schemas["WeekList"];

/** EF and decoupling of one run, analysable or not (GET /api/activities/{id}/analysis). */
export type ActivityAnalysis = Schemas["ActivityAnalysis"];

/** The steady portion the EF is computed on: first and last lap (1-based, as Lap.index). */
export type AnalysisPortion = Schemas["AnalysisPortion"];

/** Why EF or decoupling was not computed (code, translated by the front). */
export type Reason = Schemas["Reason"];

/** Why a computed result may be less reliable (code, translated by the front). */
export type Flag = Schemas["Flag"];

/** Reliability level of a computed result: high, medium or low. */
export type Reliability = Schemas["Reliability"];

/** Reading of the decoupling (negative, stable or drift), decided by the backend: no threshold in the front. */
export type DecouplingVerdict = Schemas["DecouplingVerdict"];

/** One run label of the catalogue: code, family and display order (GET /api/labels, F10). */
export type Label = Schemas["Label"];

/** Family of a label (aerobic, non_aerobic, context): fixed in the backend, the analysis depends on it. */
export type LabelFamily = Schemas["LabelFamily"];

/** The labels of one run, in display order: body and response of PUT /api/activities/{id}/labels. */
export type ActivityLabels = Schemas["ActivityLabels"];

/**
 * EF of the eligible runs of a period (GET /api/analysis/ef, Progress page): the points, the
 * overall trend and its change, and the run counts behind the empty states.
 */
export type EfSeries = Schemas["EfSeries"];

/** One eligible run of the EF series: its EF, 4-week average and what the tooltip shows. */
export type EfPoint = Schemas["EfPoint"];

/** Overall trend: the two ends of the Theil-Sen line (dates and EF of the line, not of runs). */
export type TrendLine = Schemas["TrendLine"];

/**
 * Aero's text, the same for every place: the EF card (GET /api/aero/progress-ef) and the
 * Activity page (GET /api/aero/activity/{id}). A status code (ok, not_enough_data, disabled,
 * error; the Activity page never gives not_enough_data) and, with "ok" only, a headline and
 * an answer.
 */
export type AeroAnswer = Schemas["AeroAnswer"];

/**
 * Pace per heart-rate band over a period (GET /api/analysis/speed-by-hr-band, Progress page,
 * science.md §14): a status, the HR max used and its source, the run counts and the minimum
 * of runs per band behind the states, and the bands from the lowest to the highest that has
 * a segment (a band in between without any is listed with 0 runs).
 */
export type SpeedByHrBandResult = Schemas["SpeedByHrBandResult"];

/** One HR band: its bounds in % and in bpm, status, counts and, with status ok, its paces. */
export type SpeedByHrBandProfile = Schemas["SpeedByHrBandProfile"];

/** The part of one steady stretch that falls in one band (listed by the API, not shown). */
export type SpeedByHrBandSegment = Schemas["SpeedByHrBandSegment"];
