# Science — how the analyses are computed

> Draft v0.8 — 2026-11-14 (v0.8: calibration of `ef-1`: warm-up removed, grade of the whole run from the elevation corrected by Garmin, `uneven_terrain` removed, flag `above_aerobic_ceiling`; v0.7: trends over time, §12: 4-week average and Theil–Sen trend line; v0.6: calibration of `ef-1`: steadiness threshold lowered to 0.05, decoupling code `negative`). Algorithm version: `ef-1` (lap granularity, **in calibration**). This document is the reference for every scientific analysis in the project: **an analysis is implemented only once it is defined here, and the code follows this definition exactly.**

## 1. Purpose and principles

Garmin Connect and similar tools show advanced metrics (VO2max, race predictor, training status) without saying how they are computed. This project takes the opposite approach:

- **Every number has a written definition**: the formula, the data it uses, the conditions under which it is valid, and its limits.
- **No silent correction.** When the data is questionable (hilly run, treadmill, few laps…), the analysis still says what it computed and flags *why* the result may be less reliable. It never quietly adjusts the data.
- **Computed from the raw files.** All analyses are computed from the original FIT files kept on disk. When an algorithm or one of its parameters changes, its version changes (§15) and the whole history can be recomputed.
- **The coach does not compute.** The conversational coach only explains results produced by this code, and cites the runs they come from.

## 2. Granularity: laps first, points later

### 2.1 Segments

All calculations work on **segments**, never directly on laps or on raw points. A segment is a piece of a run with:

| Field | Meaning |
|---|---|
| `lap_index` | Lap the segment comes from (names the first and last lap of the portion) |
| `start`, `end` | Start and end instants (UTC) |
| `duration_s` | Timer time (pauses excluded) |
| `distance_m` | Distance |
| `avg_speed_mps` | Average speed |
| `avg_hr` | Average heart rate, or none |

- In `ef-1`, **one segment = one lap** recorded by the watch. Laps with a distance of 0 m (for example a double press of the lap button) are **dropped** before any calculation.
- In a later version, one segment = one second of the resampled point series (§14).

The analysis receives the ordered list of segments of one run. It does not know which run it is: the caller loads the run, builds its segments, calls the analysis and stores the result with the run's identity.

### 2.2 Why laps first

- Lap values (`lap` message of the FIT file) are **computed by the watch from all its measurements**. The points stored in the file (`record`) are often sparse: with *smart recording*, about one every 4–5 s. Lap averages are therefore of better quality than averages recomputed from points.
- Laps are already parsed and stored.
- The price is a coarser analysis: a lap usually lasts several minutes (1 km at 5:00 /km = 5 min).

### 2.3 Data used (`ef-1`)

| Source | Fields | Use |
|---|---|---|
| FIT `lap` | `start_time`, `total_timer_time`, `total_distance`, `enhanced_avg_speed` (else `avg_speed`), `avg_heart_rate` | One segment per lap |
| FIT `session` | `sub_sport` | Treadmill detection |
| Garmin summary (JSON saved next to the FIT) | `elevationGain`, `elevationLoss`, read **only when `isElevationCorrected` is true** | Grade of the whole run (§8) |
| FIT `time_in_zone` | `max_heart_rate` (HRmax set in the watch on the day of the run) | Aerobic heart-rate ceiling, when the user has entered no value (§3) |
| User setting | HRmax entered by the user (§3) | Aerobic heart-rate ceiling |
| Run labels | Labels chosen by the user (§4) | Eligibility |

Internal units are SI: metres, seconds, m/s, bpm. Lap timer time already excludes the pauses (timer stopped).

## 3. User profile: maximum heart rate

HRmax is a property of the **runner**, not of each run.

- **Sources, by priority (`ef-1`)**:
  1. the value **entered by the user**;
  2. otherwise the HRmax **set in the watch**, as recorded in the FIT file of the run (`time_in_zone.max_heart_rate`). It is the value valid on the day of the run: if the setting changes, older runs keep the value they were recorded with.
- **Later**: the user's Garmin profile, read through python-garminconnect, once the fields it actually returns have been checked.
- **Storage**: a value entered by the user is user data, stored apart and kept when the database is rebuilt; the watch value is read from the raw FIT file like any other field.
- **Aerobic heart-rate ceiling**: a dedicated function turns the profile into a ceiling, or *none* if HRmax is unknown. Its contract stays the same when its method improves:
  - `ef-1`: **75 % of HRmax**. This approximates the aerobic threshold: in Friel's method it is about 30 bpm below the lactate-threshold heart rate, itself roughly 90 % of HRmax (for HRmax = 190: about 141 bpm, 74 %);
  - later, if a lactate-threshold heart rate is available: that value minus 30 bpm.
- If HRmax is unknown, the ceiling check is skipped and the result carries the flag `hr_max_unknown` (§11), unless the run has an aerobic label: the label already says the run is aerobic, so nothing is left unchecked (§4).
- Weight, age, VO2max and heart-rate values are health data: never logged, never sent anywhere.

## 4. Run labels

A run can carry **several labels**, chosen by the user. The list (the *catalogue*) is stored in the database and can grow; each label belongs to exactly one of three **families**, which are fixed in the code because the analysis depends on them:

| Family | Labels (v1 catalogue) | Effect on the analysis |
|---|---|---|
| Aerobic | `easy` (easy run), `recovery` (very easy run, the day after a hard session), `long` (long run) | The run is assumed aerobic: no heart-rate ceiling check; if the portion's heart rate is above the ceiling anyway, flag `above_aerobic_ceiling` (§11) |
| Non-aerobic | `tempo` (continuous, "comfortably hard" effort near threshold, often 20–40 min), `intervals`, `hills` (hill repeats), `fartlek`, `progression` (pace increasing from start to finish), `race_pace` (specific race pace), `race` | The run is excluded (reason `excluded_by_label`) |
| Context | `trail`, `track`, `treadmill`, `strides` (easy run with a few 15–20 s accelerations), `commute` | No effect on eligibility; `treadmill` adds the flag `treadmill` |

**Priority: a non-aerobic label always wins.** A run labelled *long* + *race* is excluded. A run with neither an aerobic nor a non-aerobic label goes through all the checks.

"Aerobic" is a family, not a label: `easy`, `recovery` and `long` already say it.

At lap granularity, labels are the only reliable way to exclude an interval session recorded with automatic 1 km laps (§5).

## 5. Finding the analysable portion

The question is not "is the run steady?" but **"is there a part of the run that is steady and aerobic, and which one?"**.

0. **Warm-up removed.** The first **10 minutes** of timer time are removed before anything else. The lap that contains the 10th minute is cut: only its part after the 10th minute is kept, with its values in proportion to time (speed and heart rate assumed constant within the lap, as for the halves in §7). During a warm-up, heart rate has not yet caught up with the effort: kept in the portion, it would raise the EF of the start and overstate the decoupling. Uphill Athlete's heart-rate drift test starts with a 10 to 15 minute warm-up, excluded from the analysis; the lower bound is used to lose as little data as possible. With the 20-minute minimum (step 4), a run must last at least 30 minutes to be analysed.
1. **A lap is usable** when it has a heart rate and, unless the run has an aerobic label, its average heart rate is at or below the aerobic ceiling (§3). If the ceiling is unknown, only the heart-rate presence is checked.
2. **Steadiness of a sequence of consecutive laps**: coefficient of variation of the lap speeds, weighted by lap duration (weighted standard deviation / weighted mean). The sequence is steady when it is at or below the threshold (§13).
3. **The portion** is the steady sequence of consecutive usable laps with the **longest total duration**. If several have the same duration, the earliest is kept. With at most a few dozen laps per run, all sequences can simply be tried.
4. **Checks on the portion**:
   - no portion at all → reason `no_steady_portion`;
   - portion shorter than **20 minutes** → reason `too_short` (below 20 minutes, decoupling is considered unreliable by TrainingPeaks; the same minimum is used for EF to keep both on the same portion).

The result always states the portion: first and last lap, start and end (the start can fall inside the first lap, after the warm-up), duration and distance.

**Limits at lap granularity:**
- **Heart-rate lag.** The warm-up removal (step 0) covers the start of the run. A change of effort later in the run (after a stop, a climb) is not corrected.
- **Cut lap.** The part of a lap kept after the 10th minute takes the lap's average speed and heart rate: inside that lap, the warm-up is not really removed, only its weight is reduced.
- **Steadiness inside a lap** is invisible: a lap that mixes fast and slow running has a regular average. In particular, an **interval session recorded with automatic 1 km laps** looks steady (each lap mixes efforts and recoveries): it is not detected. Until a check at point granularity exists (§14), such runs are excluded through their label (`intervals`, §4).
- A run recorded as a **single lap** cannot be checked for steadiness: it is flagged `few_laps` (§11).
- Standing still with auto-pause off is counted as running time.

## 6. Efficiency factor (EF)

### 6.1 Definition

```
EF = mean speed (m/min) / mean heart rate (bpm)
```

Over the portion:
- mean speed = total distance / total timer time;
- mean heart rate = average of the lap heart rates, weighted by lap duration.

Since bpm means *beats per minute*, the units simplify:

> **EF is the distance covered per heartbeat, in metres.**

Example: 6:00 /km is 166.7 m/min; at 145 bpm, EF = 166.7 / 145 = **1.15 m per beat**.

### 6.2 Interpretation

- A single EF value means little on its own. It is meaningful **compared across runs**: a rising EF over weeks means more speed for the same heart rate, so aerobic fitness is improving; a falling EF means the opposite.
- Only eligible runs are compared, each with its reliability flags (§11).
- `ef-1` uses the **raw speed**: no grade correction, no normalisation (§10). Values are not comparable with TrainingPeaks, which also uses yards per minute.

### 6.3 Limits

Anything that raises heart rate without changing fitness lowers the EF:
- heat and humidity;
- fatigue, poor sleep, stress, illness;
- caffeine;
- altitude;
- **terrain**: climbs cost more than descents give back, so a hilly loop shows a lower EF than a flat one at the same fitness (§8).

Wrist-based heart rate can also be wrong (drop-outs, heart rate locked onto the cadence). The analysis does not correct any of this; it flags what it can detect.

## 7. Decoupling (Pa:HR)

### 7.1 Definition

The portion is split **at the middle of its duration**, not at the middle of its number of laps. The lap that contains the middle is **shared in proportion to time**: the part before the middle counts in the first half, the part after in the second, each with that lap's average speed and heart rate. This assumes the effort is constant inside that lap, which is reasonable since the portion is steady.

Example: 5 laps of 5 minutes = 25 minutes; the middle is at 12 min 30, inside lap 3, which contributes 2 min 30 to each half. The same rule works with laps of different lengths, and later with one-second segments.

EF is computed on each half:

```
decoupling (%) = (EF first half − EF second half) / EF first half × 100
```

At least **2 laps** are needed in the portion; otherwise both halves come from the same lap and the decoupling is 0 by construction (reason `not_enough_laps`; the EF is still given).

### 7.2 Interpretation

Three levels in `ef-1`, each with a code (the 5 % threshold is a parameter, §13):

| Decoupling | Code | Meaning |
|---|---|---|
| Below 0 % | `negative` | The second half was more efficient than the first. Often due to terrain (downhill or tailwind in the second half), cooler conditions, or a faster second half that heart rate did not have time to follow. Not a sign of a problem |
| 0 % to below 5 % | `stable` | Good aerobic endurance at that duration and that pace |
| 5 % or more | `drift` | Heart rate drifted up and/or speed dropped in the second half |

The 0 % boundary is not a tuned threshold: it is where the meaning changes (second half less efficient, or more efficient). TrainingPeaks reports negative values in very fit athletes (in cycling, in a steady group ride) and reads them as a good sign; in running, the causes listed above are the usual explanations.

No code when there is no decoupling (reason `not_enough_laps`, or run not analysable).

The three levels of Uphill Athlete (0–3.5 %, 3.5–5 %, above 5 %) are not used: they belong to a test of the aerobic threshold (40 to 60 min of constant effort), not to the reading of any run.

- Positive: in the second half, heart rate drifted up and/or speed dropped.
- Negative values are possible and get their own code (`negative`, see above).
- Decoupling compares the run **with itself**. Weather, fatigue and average terrain are roughly the same in both halves, so it is less sensitive to daily conditions than a comparison of EF between runs.
- It is more meaningful on long steady runs than on a 20-minute portion.

### 7.3 Limits

- Same eligibility rules and data limits as EF, including the heart-rate lag at the start of the portion (§5).
- With few laps, the halves are coarse: flag `few_laps`.
- If the climbing is concentrated in one half, decoupling measures the terrain rather than endurance. `ef-1` cannot detect it (§8.3).

## 8. Grade (measured on the whole run, not corrected in `ef-1`)

### 8.1 Function

- **Mean absolute grade** (%) of the run = (elevation gain + elevation loss) / distance × 100, on the **whole run**.
- Gain and loss come from the **Garmin summary** (§2.3), only when Garmin has corrected them (`isElevationCorrected`): Garmin recomputes them from a terrain model, not from the watch's altitude.
- **Why not the watch's values.** A watch without a barometric altimeter takes its altitude from GPS: its oscillations add up as gain and loss. Observed on a Forerunner 55: 375 m of gain and 362 m of loss recorded on a flat 6 km run, against 26 m and 26 m after Garmin's correction. The grade then reached 12 % instead of 0.9 %, and flagged almost every run as hilly.
- **Unknown grade**: no Garmin summary (a FIT imported by hand), or values not corrected. It is never replaced by 0, which would wrongly suggest a flat run.

### 8.2 Use in `ef-1`

- **Hilly run**: mean absolute grade of the run above **2 %** → flag `hilly`. The interpretation of the EF then warns that it is probably underestimated.
- **Unknown grade** → flag `grade_unknown`; the `hilly` check cannot be made.

### 8.3 Limits

- The grade describes the **whole run**, not the portion: a flat portion inside a hilly run is flagged `hilly`, and a hilly portion inside a mostly flat run may not be.
- The grade of each half is no longer measured: a climb concentrated in one half, which distorts the decoupling, is not detected (the former flag `uneven_terrain` needed lap altitudes, unreliable without a barometer).
- Grade correction of the speed (§10) needs a reliable grade per stretch: it waits for smoothed altitudes at point granularity (§14).

## 9. What is computed for a run (overview)

1. Build the segments (one per lap) and remove the warm-up (§5, step 0).
2. Read the labels: a non-aerobic label stops here (`excluded_by_label`); an aerobic label skips the ceiling check.
3. Compute the aerobic ceiling from the profile, or none (`hr_max_unknown`, except with an aerobic label).
4. Find the portion (§5); stop if there is none or if it is too short.
5. Compute the EF on the portion.
6. Split the portion into two halves (§7) and compute the decoupling, if the portion has at least 2 laps.
7. Measure the grade of the whole run (§8).
8. Set the flags and the reliability level (§11).
9. Return: analysable or not, with reason codes; the portion; EF; decoupling; flags; reliability level; algorithm version.

## 10. Normalised and graded pace (future versions)

TrainingPeaks computes EF with the *Normalized Graded Pace* (NGP). It combines two separate corrections:

- **Graded**: speed corrected for slope (*grade* = slope). A climb at 6:00 /km costs as much as a faster pace on the flat; it is counted as that equivalent flat pace. Reference model: Minetti et al. (2002), energy cost of running on slopes.
- **Normalised**: a weighting that accounts for variations in pace. An irregular run costs more than a steady run at the same average pace.

`ef-1` applies neither. Normalisation is not needed as long as only steady portions are analysed. Grade correction is a planned later version, which needs a reliable grade per stretch (§8.3, §14).

## 11. Reliability flags

Each EF and decoupling result comes with the list of flags that apply to it. The API returns **codes**; the interface translates them.

| Code | Applies to | Detected when | Effect on interpretation |
|---|---|---|---|
| `hilly` | EF, decoupling | Mean absolute grade of the whole run > 2 % (§8) | EF probably underestimated |
| `few_laps` | EF, decoupling | Fewer than 4 laps in the portion | Steadiness poorly checked; coarse halves |
| `treadmill` | EF, decoupling | `sub_sport` is treadmill, or label *treadmill* | Speed comes from the accelerometer, not GPS |
| `hr_max_unknown` | EF, decoupling | No HRmax available, and no aerobic label | Aerobic intensity not checked |
| `grade_unknown` | EF, decoupling | No corrected elevation for the run (§8) | Terrain not checked: a hilly run cannot be detected |
| `above_aerobic_ceiling` | EF, decoupling | An aerobic label skipped the ceiling check (§4) and the average heart rate of the portion is above the ceiling (§3) | Measured above aerobic intensity: not comparable with runs below the ceiling |

**Reliability level**, derived from the number of flags (simple on purpose, and kept after the 2026-11-14 calibration: weighting flags by severity would need weights that no source gives): no flag → `high`; one flag → `medium`; two or more → `low`.

**Reason codes** when nothing is computed: `excluded_by_label`, `no_steady_portion`, `too_short`; for the decoupling only: `not_enough_laps`.

## 12. Trends over time

The period is chosen by the user. **One point per eligible run** (date, EF), with its reliability level. Two lines are computed by the backend from the same points: **all eligible runs of the period, with the same weight, whatever their reliability** (the reliability is shown per point). With no eligible run, a message says so.

### 12.1 4-week average

- At the date *t* of each run: the **arithmetic mean** of the EF of the eligible runs dated in (*t* − 28 days, *t*], the run itself included. The window looks **back only**: the value is the level at that moment, known on that day.
- The window is counted in **days**, not in runs: the axis is time.
- Eligible runs up to 28 days before the start of the period feed the first values; they are neither shown nor counted.
- A value exists only with **at least 3 runs** in the window; otherwise there is a gap. This is a readability safeguard, not a sourced threshold.
- **Why 28 days.** A trade-off, not a sourced value: a longer window averages more runs (about 12 at 3 runs a week; the noise of a mean falls with the square root of the number of runs), a shorter one reacts faster. 28 days lags about two weeks behind a real change, and still works at 2 runs a week. To be checked against 14 days during calibration.
- **Limits.** It lags behind real changes; with few runs in the window, one extreme run moves it. *Possible improvement:* an exponentially weighted mean (recent runs weigh more), which lags less.

### 12.2 Overall trend and change over the period

- **Line:** Theil–Sen estimator (Theil 1950, Sen 1968), with *x* = date in days and *y* = EF.
  - **Slope** = the median of the slopes of all pairs of runs with different dates, (EF_j − EF_i) / (day_j − day_i). With *n* runs: *n*(*n* − 1)/2 pairs.
  - **Intercept** = the median of (EF_i − slope × day_i).
- **Why not least squares.** One extreme run (heat, hills), especially near the start or the end of the period, can tilt a least-squares line. The median of pairwise slopes is barely moved by it: Theil–Sen stays reliable with up to about 29 % aberrant points.
- **Change over the period** = (line at the last run − line at the first run) / line at the first run × 100.
- **Conditions:** at least **5** eligible runs in the period, **and** at least **14 days** between the first and the last. Otherwise, no line and no %. (Safeguards, not sourced thresholds.)
- **No verdict** ("improving", "stable") in this version. Sen (1968) gives a confidence interval for the slope from the same pairwise slopes. If the whole interval is above 0, the change is unlikely to be noise. This could support a verdict later (Garmin Coach). It assumes runs are independent, which is only roughly true.
- **Limits.** A straight line ignores the shape (a rise then a fall can look flat): that is the role of the 4-week average. Over long periods with phases (build, taper, break), the % summarizes the period but does not describe it.
- Finer comparability rules (similar duration, same route, conditions) are left for later versions.

## 13. Parameters

All thresholds are explicit parameters, defined in **one place in the code** (`analytics/science/parameters.py`): an immutable object holding the current values and the algorithm version.

- The analysis functions **receive** this object as an argument (no global state). The application uses the default values; tests can pass other values without touching any configuration.
- These values are **not** in `.env`: they are part of the algorithm, identical for every user and versioned with the code. A user changing them locally would get numbers that no longer match this document.
- **Changing a value changes the algorithm version** (§15) and requires recomputing the history. **Exception: while a version is in calibration**, its values are adjusted on real runs without changing its name; each adjustment is logged in §15. The version is frozen once calibrated; from then on, any change creates a new version.

Values marked *to calibrate* are first estimates, to be checked on real runs.

**Why 0.05 for the steadiness of laps.**
- The coefficient of variation is **relative** (standard deviation / mean): it does not depend on how fast the runner is. 0.05 means the lap speeds vary by about 5 % around their mean, i.e. about ±17 s/km at 5:40 /km, or ±20 s/km at 6:40 /km. The same rule applies to a beginner and to a fast runner.
- Lap averages are already smoothed by the watch, so their variation is much lower than the per-second variation: a lap threshold must be lower than a per-second one.
- First calibration (`ef-1` data, 27 runs of one runner, mostly automatic 1 km laps): steady easy runs had a lap variation between 0.01 and 0.05; sessions with manual laps around efforts reached 0.12 to 0.14. 0.10 let mixed runs through; 0.05 keeps the steady runs and excludes them.
- This is a first estimate from one runner: it must be checked on other runners (different levels, terrain, lap settings) before being considered stable.
- It does not solve interval sessions recorded with automatic 1 km laps (§5): those need the label `intervals` (§4), or a check at point granularity (§14).

| Parameter | Value (`ef-1`) | Status |
|---|---|---|
| Aerobic heart-rate ceiling | 75 % of HRmax | To calibrate |
| Maximum coefficient of variation of lap speeds | 0.05 | To calibrate on more runners (see below) |
| Warm-up removed at the start of the run | 10 min | Sourced (Uphill Athlete: 10 to 15 min) |
| Minimum portion duration | 20 min | Fixed (TrainingPeaks) |
| Minimum laps for decoupling | 2 | Fixed (definition) |
| Laps below which `few_laps` applies | 4 | To calibrate |
| Hilly threshold (mean absolute grade of the whole run) | 2 % | To calibrate |
| Good decoupling threshold | 5 % | Fixed (TrainingPeaks) |
| Trend rolling window | 4 weeks | To calibrate |
| Minimum eligible runs in the window for a 4-week average | 3 | To calibrate |
| Minimum eligible runs for a trend line | 5 | To calibrate |
| Minimum days between the first and the last run for a trend line | 14 | To calibrate |

## 14. Moving to point granularity (planned)

The segment contract (§2.1) and the steps of §9 stay the same. EF, decoupling, grade, flags, reliability levels, the API result and the interface do not change.

What changes:
1. **Parsing**: read the `record` messages (instant, distance, speed, heart rate, altitude) and the timer `event` messages; a "point" object in the domain.
2. **Storage**: a table of points, or a computation at processing time that stores only the results (to decide).
3. **Building the segments**: points → one-second segments: resampling to 1 s, no filling of gaps longer than 10 s, pauses and standing-still seconds removed. The lap builder stays.
4. **Finding the portion**: same role, different computation: variation of the speed over a sliding window of a few minutes, instead of a comparison between laps.
5. **Heart-rate lag**: the warm-up removal (§5, step 0) becomes exact (no cut lap); a short stabilisation time could also be removed after each change of effort.
6. **Heart-rate coverage** becomes measurable: at least 90 % of the portion, flag when gaps remain.
7. **Altitude**: smoothed before computing gain and loss (raw altitude is noisy, and GPS-only on watches without a barometer: §8), to measure the grade per stretch.
8. **Parameters and version**: new values (window length, a per-second variation threshold), a new algorithm version, and the history recomputed from the raw files.
9. **Tests**: point series in addition to the lap series.

## 15. Algorithm versions

| Version | Date | Changes |
|---|---|---|
| `ef-1` (calibration) | 2026-11-14 | First 10 minutes removed before finding the portion (§5); grade of the whole run from the elevation corrected by Garmin, flag `uneven_terrain` and lap elevation removed (§8); new flag `above_aerobic_ceiling` (§11); portion distance returned |
| `ef-1` (calibration) | 2026-11-13 | Trends (§12): 4-week average shown only with at least 3 runs in the window; overall trend line (Theil–Sen) and change over the period, with at least 5 runs over at least 14 days |
| `ef-1` (calibration) | 2026-11-11 | Steadiness threshold lowered from 0.10 to 0.05 (§13); decoupling code `negative` for values below 0 (§7.2) |
| `ef-1` | 2026-11 | First version: lap granularity; longest steady and aerobic portion; aerobic ceiling at 75 % of HRmax (user value, else the watch value of the run); labels with priority to non-aerobic ones; decoupling split at the middle of the duration; grade measured but not corrected |

Each stored result records the version that produced it. A new version means recomputing the history from the raw files.

## 16. Sources

- Joe Friel, TrainingPeaks — *Efficiency Factor and Decoupling*: <https://trainingpeaks.com/blog/efficiency-factor-and-decoupling>
- Joe Friel, TrainingPeaks — *The Efficiency Factor in Running*: <https://www.trainingpeaks.com/blog/the-efficiency-factor-in-running/>
- TrainingPeaks Help Center — *Aerobic Decoupling and Efficiency Factor*: <https://help.trainingpeaks.com/hc/en-us/articles/204071724-Aerobic-Decoupling-and-Efficiency-Factor>
- Minetti A. E. et al. (2002), *Energy cost of walking and running at extreme uphill and downhill slopes*, Journal of Applied Physiology 93(3) — basis for the future grade correction.
- Theil H. (1950), *A rank-invariant method of linear and polynomial regression analysis*, Proceedings of the Koninklijke Nederlandse Akademie van Wetenschappen 53 — trend line (§12.2).
- Sen P. K. (1968), *Estimates of the regression coefficient based on Kendall's tau*, Journal of the American Statistical Association 63(324), 1379–1389 — trend line and confidence interval of its slope (§12.2).
- Uphill Athlete — *Understanding the Heart Rate Drift Test*: <https://uphillathlete.com/heart-rate-drift/> — warm-up of 10 to 15 minutes excluded from the analysis (§5).
