# Science — how the analyses are computed

> Version 0.13 — 2026-12-13 (public edition: contents, wording fixes, known limits of §14, full reference for Schimpchen et al.; no algorithm changed). Version 0.12 — 2026-12-13 (§14: what a result lists, display only; the algorithm is unchanged). Version 0.11 — 2026-12-11. Algorithm `ef-1` (lap granularity, **in calibration**: its thresholds may still be adjusted on real runs). New: speed by heart-rate band, algorithm `speed-by-hr-band-1` (§14).

Running platforms show advanced metrics (VO2max, race predictor, training status) without saying how they are computed. This project does the opposite: **every number has a written definition** — its formula, the data it uses, when it is valid, its limits and its sources. The code follows this document exactly; an analysis is implemented only once it is defined here.

Two more principles:
- **No silent correction.** When the data is questionable, the analysis still says what it computed, and flags *why* the result may be less reliable.
- **The coach does not compute.** It only explains results produced by this code, and cites the runs they come from.

**Contents.** 1 Data · 2 Maximum heart rate and aerobic ceiling · 3 Run labels · 4 The analysed portion · 5 Efficiency factor · 6 Decoupling · 7 Grade · 8 Reliability · 9 Trends over time · 10 Parameters · 11 Planned · 12 Versions · 13 Sources · 14 Speed by heart-rate band. Sections 1–10 define the efficiency factor (EF); section 14 defines the second measure, speed by heart-rate band. Both answer one question: *is my aerobic endurance improving?*

## 1. Data

All analyses are computed from the original files kept on disk (the FIT file of each run, and the summary Garmin provides with it). When an algorithm changes, its version changes and the whole history can be recomputed.

| Source | Fields | Use |
|---|---|---|
| FIT `lap` | start, timer time, distance, average speed, average heart rate | One segment per lap |
| FIT `session` | `sub_sport` | Treadmill detection |
| FIT `record` | time, heart rate, cumulative distance, timer segment | Speed by heart-rate band (§14) |
| FIT `time_in_zone` | `max_heart_rate` (HRmax set in the watch on the day of the run) | Aerobic ceiling, when the user entered no HRmax |
| Garmin summary | elevation gain and loss, **only when corrected by Garmin** | Grade of the run (§7) |
| User | HRmax; labels of each run | Aerobic ceiling; eligibility |

Units are SI (metres, seconds, m/s, bpm). Timer time excludes pauses.

**Segments.** Calculations work on *segments* (start, timer time, distance, average speed, average heart rate). In `ef-1`, one segment = one lap recorded by the watch: lap values are computed by the watch from all its measurements, while the points stored in the file are sparse (about one every 4–5 s). Laps of 0 m are dropped.

## 2. Maximum heart rate and aerobic ceiling

- **HRmax**: the value entered by the user; otherwise the one set in the watch on the day of the run.
- **Aerobic ceiling = 75 % of HRmax.** It approximates the aerobic threshold: in Friel's method, about 30 bpm below the lactate-threshold heart rate, itself about 90 % of HRmax.
- HRmax unknown: the ceiling is not checked, and the result is flagged `hr_max_unknown`.

## 3. Run labels

A run can carry several labels. Each belongs to one of three families:

| Family | Labels | Effect |
|---|---|---|
| Aerobic | `easy`, `recovery`, `long` | The run is assumed aerobic: the ceiling is not checked; if the portion's heart rate is above it anyway, flag `above_aerobic_ceiling` |
| Non-aerobic | `tempo`, `intervals`, `hills`, `fartlek`, `progression`, `race_pace`, `race` | The run is excluded (`excluded_by_label`) |
| Context | `trail`, `track`, `treadmill`, `strides`, `commute` | No effect, except `treadmill`, which adds a flag |

A non-aerobic label always wins (`long` + `race` is excluded).

## 4. The analysed portion

The question is: **is there a part of the run that is steady and aerobic, and which one?**

0. **Warm-up removed**: the first **10 minutes** are left out; the lap containing the 10th minute is cut in proportion to time. During a warm-up, heart rate has not caught up with the effort yet (source: Uphill Athlete, 10–15 min warm-up excluded).
1. **A lap is usable** if it has a heart rate at or below the aerobic ceiling (not checked with an aerobic label).
2. **A sequence of consecutive laps is steady** if the coefficient of variation of the lap speeds, weighted by lap duration, is **≤ 0.05** (lap speeds within about 5 % of their mean, whatever the runner's level).
3. **The portion** is the steady sequence of usable laps with the longest duration (the earliest on a tie).
4. No portion → `no_steady_portion`; shorter than **20 minutes** → `too_short` (TrainingPeaks' minimum for decoupling). A run must therefore last at least 30 minutes.

**Limits.** Variations *inside* a lap are invisible: an interval session recorded with automatic 1 km laps looks steady, and must be labelled `intervals`. A later change of effort (after a stop, a climb) is not corrected. The cut lap keeps its average values.

## 5. Efficiency factor (EF)

```
EF = mean speed (m/min) / mean heart rate (bpm)
```

over the portion (mean speed = distance / timer time; mean heart rate weighted by duration). Since bpm are beats per minute, **EF is the distance covered per heartbeat, in metres**. Example: 6:00 /km at 145 bpm → 166.7 / 145 = **1.15 m per beat**.

- A single value means little: EF is meaningful **compared across runs**. A rising EF means more speed for the same heart rate: aerobic fitness is improving.
- Raw speed is used: no grade correction, no normalisation. Values are not comparable with TrainingPeaks.
- **Limits**: anything that raises heart rate without changing fitness lowers EF — heat, humidity, fatigue, poor sleep, illness, caffeine, altitude, hills. Wrist heart rate can also be wrong (drop-outs, cadence lock).

## 6. Decoupling (Pa:HR)

The portion is split **at the middle of its duration** (the lap containing the middle is shared in proportion to time), and:

```
decoupling (%) = (EF first half − EF second half) / EF first half × 100
```

At least 2 laps are needed (`not_enough_laps` otherwise; EF is still given).

| Decoupling | Code | Meaning |
|---|---|---|
| < 0 % | `negative` | The second half was more efficient (terrain, wind, cooler air, or a faster finish whose heart rate had not yet caught up). Not a problem |
| 0 to < 5 % | `stable` | Good aerobic endurance at that pace and duration (5 %: TrainingPeaks) |
| ≥ 5 % | `drift` | Heart rate drifted up and/or speed dropped |

Decoupling compares the run **with itself**, so it is less sensitive to daily conditions than EF across runs. **Limit**: a climb concentrated in one half distorts it, and is not detected.

## 7. Grade

- **Mean absolute grade** of the run = (gain + loss) / distance × 100, on the **whole run**, from the elevation **corrected by Garmin** (terrain model).
- The watch's own elevation is not used: without a barometer, it comes from GPS and its noise adds up (375 m of gain recorded on a flat 6 km run, against 26 m corrected).
- Above **2 %** → flag `hilly` (EF probably underestimated). No corrected value → flag `grade_unknown`, never 0.
- **Limit**: it describes the whole run, not the portion.

## 8. Reliability

| Flag | When | Meaning |
|---|---|---|
| `hilly` | Grade of the run > 2 % | EF probably underestimated |
| `few_laps` | Fewer than 4 laps in the portion | Steadiness poorly checked |
| `treadmill` | Treadmill run or label | Speed from the accelerometer, not GPS |
| `hr_max_unknown` | No HRmax and no aerobic label | Intensity not checked |
| `grade_unknown` | No corrected elevation | Terrain not checked |
| `above_aerobic_ceiling` | Aerobic label, but portion heart rate above the ceiling | Not comparable with runs below the ceiling |

**Level**: no flag → `high`; one → `medium`; two or more → `low`. Simple on purpose: weighting flags would need weights that no source gives.

## 9. Trends over time

One point per eligible run (date, EF), each with its reliability. Both lines use all eligible runs of the chosen period, with the same weight.

**4-week average.** At each run's date *t*: the mean EF of the eligible runs in (*t* − 28 days, *t*], looking back only (runs before the period feed the first values). Shown only with **at least 3 runs** in the window. 28 days is a trade-off between noise and lag (about two weeks behind a real change).

**Overall trend: Theil–Sen line** (Theil 1950, Sen 1968), *x* = date in days, *y* = EF.
- Slope = median of the slopes of all pairs of runs with different dates; intercept = median of (EF − slope × day).
- Why not least squares: one extreme run near the start or the end can tilt it; the median of pairwise slopes barely moves (robust up to about 29 % aberrant points).
- **Change over the period** = (line at the last run − line at the first run) / line at the first run × 100.
- Shown only with **at least 5 runs over at least 14 days**.
- **Confidence interval and verdict** (Sen 1968). The *n*(*n* − 1)/2 pairwise slopes are sorted (*N* of them). With *C* = 1.96 × √(*n*(*n* − 1)(2*n* + 5) / 18), the 95 % interval of the slope goes from the slope of rank (*N* − *C*) / 2 to the slope of rank (*N* + *C*) / 2 + 1 (ranks rounded to the nearest integer and kept within 1…*N*). Both bounds are converted into a change over the period, like the change itself. **Verdict**: `improving` if the whole interval is above 0, `declining` if it is below 0, `unclear` if it contains 0 (the change could still be noise). Without a trend line, no verdict. The interval assumes runs are independent and the dates distinct, which is only roughly true: it is a guide, not a proof.
- **Limits**: a straight line ignores the shape (the role of the 4-week average); over a period ending with few runs, the line extends a past trend.

## 10. Parameters

All thresholds live in one place in the code (`analytics/science/common/parameters.py`, one class per metric), passed as an argument, versioned with the algorithm — not user settings.

| Parameter | Value | Status |
|---|---|---|
| Aerobic ceiling | 75 % of HRmax | To calibrate |
| Steadiness (coefficient of variation of lap speeds) | ≤ 0.05 | To calibrate on more runners |
| Warm-up removed | 10 min | Sourced (Uphill Athlete) |
| Minimum portion | 20 min | Sourced (TrainingPeaks) |
| Minimum laps for decoupling | 2 | Definition |
| `few_laps` below | 4 laps | To calibrate |
| `hilly` above | 2 % | To calibrate |
| Decoupling `drift` from | 5 % | Sourced (TrainingPeaks) |
| Trend window | 28 days, at least 3 runs | To calibrate |
| Trend line | at least 5 runs over 14 days | To calibrate |
| Confidence of the trend verdict | 95 % | Convention (Sen 1968) |

Changing a value changes the algorithm version, except while a version is in calibration. The parameters of the speed by heart-rate band are in §14.

## 11. Planned

- **Point granularity** (`ef-2`): one-second segments from the FIT points, steadiness checked inside laps, exact warm-up removal, grade per stretch from smoothed altitude.
- **Grade-adjusted pace** (Minetti et al., 2002), once the grade per stretch is reliable.
- **Speed by heart-rate band**, next steps (§14 defines the profile): uncertainty and comparison of two periods, then a speed-heart-rate curve with an index per run.

## 12. Versions

| Version | Date | Changes |
|---|---|---|
| `speed-by-hr-band-1` (calibration) | 2026-12-13 | Result also lists empty bands, bounds in bpm and the number of runs of the period (display only; the computation is unchanged) |
| `speed-by-hr-band-1` (calibration) | 2026-12-11 | First version: profile of speed by heart-rate band over a period (§14) |
| `ef-1` (calibration) | 2026-11-15 | Confidence interval of the trend and verdict (`improving`, `declining`, `unclear`) |
| `ef-1` (calibration) | 2026-11-14 | Warm-up removed; grade from Garmin's corrected elevation; flag `above_aerobic_ceiling` |
| `ef-1` (calibration) | 2026-11-13 | Trends: 4-week average, Theil–Sen line and change |
| `ef-1` (calibration) | 2026-11-11 | Steadiness threshold 0.10 → 0.05; decoupling code `negative` |
| `ef-1` | 2026-11 | First version, lap granularity |

Every result carries the version that produced it.

## 13. Sources

- Joe Friel, TrainingPeaks — *Efficiency Factor and Decoupling*: <https://trainingpeaks.com/blog/efficiency-factor-and-decoupling>
- Joe Friel, TrainingPeaks — *The Efficiency Factor in Running*: <https://www.trainingpeaks.com/blog/the-efficiency-factor-in-running/>
- TrainingPeaks Help Center — *Aerobic Decoupling and Efficiency Factor*: <https://help.trainingpeaks.com/hc/en-us/articles/204071724-Aerobic-Decoupling-and-Efficiency-Factor>
- Uphill Athlete — *Understanding the Heart Rate Drift Test*: <https://uphillathlete.com/heart-rate-drift/>
- Theil H. (1950), *A rank-invariant method of linear and polynomial regression analysis*, Proc. Koninklijke Nederlandse Akademie van Wetenschappen 53.
- Sen P. K. (1968), *Estimates of the regression coefficient based on Kendall's tau*, Journal of the American Statistical Association 63(324), 1379–1389 — trend line and confidence interval of its slope.
- Minetti A. E. et al. (2002), *Energy cost of walking and running at extreme uphill and downhill slopes*, Journal of Applied Physiology 93(3).
- Vesterinen V. et al. (2017), *A submaximal running test with post-exercise cardiac autonomic and neuromuscular function in monitoring endurance training adaptation*, Journal of Strength and Conditioning Research, doi:10.1519/JSC.0000000000001458 — stages at 70, 80 and 90 % of HRmax; the speed at 90 % is the most sensitive to training adaptation (§14).
- Schimpchen J., Freitas Correia P., Meyer T. (2023), *Minimally invasive ways to monitor changes in cardiocirculatory fitness in running-based sports: a systematic review*, International Journal of Sports Medicine 44(2), 95–107, doi:10.1055/a-1925-7468 — heart rate at a standardised submaximal speed follows changes in aerobic fitness in most studies, more clearly at higher intensity (§14).

## 14. Speed by heart-rate band

> Algorithm `speed-by-hr-band-1` (point granularity, **in calibration**: its thresholds may still be adjusted on real runs).

The question: **at a given heart rate, how fast does the runner run?** The answer is a profile over a period chosen by the user (`from`, `to`: local dates, both included). It describes where the runner stands; it does not say whether the runner is progressing (see "Not in this version").

**Vocabulary.** A *slice* is 60 s of a run, classed by its own mean heart rate. A *stretch* is a continuous, steady sequence of slices lasting at least 4 minutes. A *band* is a range of 5 points of % of HRmax.

**Data.** The points of the FIT files (`record`: time, heart rate, cumulative distance, timer segment), not the laps. The watch records a point only when speed or heart rate changes enough (Smart recording): the median gap between points is 4 s and the largest observed gap is 13 s. A point is an instantaneous reading, not an average over the gap.

**Definition.**

0. **Runs and HRmax.** All runs of the period, except those removed by the selection of runs: this analysis excludes none; the only filter is the one the user sets (labels), the same as for EF. HRmax is the value entered by the user, otherwise the most recent HRmax set in the watch, and it is applied to **all** the runs of the computation. HRmax unknown: no computation (status `hr_max_unknown`). (EF keeps its own rule, one HRmax per run.)
1. **Cuts.** Each run's points are cut at every change of timer segment and at every gap of more than 30 s between two points: nothing is interpolated across a cut. Points without heart rate (or with a heart rate of 0: no reading) or without distance are ignored.
2. **Slices.** In each piece, slices follow one another, each ending at the first point at least 60 s after its start. The speed of a slice is its distance (difference of the cumulative distance) divided by its duration; the recorded speed field is not used. Its heart rate is the mean over its duration, with linear interpolation between consecutive points (trapezoid). Slices starting within the first **10 minutes of timer time** are left out (warm-up, as in §4). Timer time is the time since the first point minus the pauses, a pause being the gap between the last point of a timer segment and the first point of the next one (the exact stop and start times are not kept: a few seconds of error). It is computed on all points, those without heart rate or distance included. A last part of a piece shorter than 60 s gives no slice.
3. **Stretches.** Consecutive slices of the same piece form a stretch as long as the speed of each one is within **5 %** of the mean speed of the slices already in the stretch (weighted by duration: their total distance over their total time; the bound is included). The first slice outside starts a new stretch. A stretch is kept if it lasts **at least 4 minutes** (its first minute included).
4. **First minute removed.** The first slice of every kept stretch is left out: the heart rate has not caught up with the effort yet.
5. **Bands.** Each remaining slice goes into the band of its own heart rate, *p* = 100 × HR / HRmax: band = ⌊*p* / 5⌋ × 5, from 50 to 100 %. A band contains its lower bound, not its upper bound (55 % exactly is in 55–60 %), except the last one: 100 % exactly is in 95–100 %. Two open bands complete them: below 50 % and above 100 % (possible when the HRmax entered is too low). They are computed like the others; whether to show them is the client's choice. A slice is classed by its own heart rate: a stretch can span several bands, and no filter removes slices whose heart rate drifts.
6. **Per band**, over the *segments* (the slices of one stretch that fall in the band, consecutive or not; each has the id of its run, its mean heart rate in % of HRmax (the mean of its slices, weighted by duration), its distance, its duration and its speed, distance / duration):
   - **mean speed**, weighted by duration (equal to total distance / total time);
   - **first and third quartiles** of the speeds of the segments, weighted by duration: segments sorted by speed, the quartile *q* is the speed of the first segment at which the cumulative duration reaches *q* × the total duration (no interpolation);
   - number of runs, minutes of data, and the segments themselves.
7. **Display rule.** The mean and the quartiles are given only for a band with **at least 6 runs**. Below that the band is listed with its number of runs and minutes only.

Speeds are in m/s inside the analysis; showing a pace (min/km) is the job of the client.

**Statuses of a result.** `ok`; `hr_max_unknown` (no computation); `no_steady_stretch` (no run, or no stretch, in the period). A band with fewer than 6 runs is `not_enough_runs`.

**What a result lists (display, no effect on the computation).** Every band between the lowest and the highest band that has a segment, in increasing heart-rate order: a band in between without any segment is listed with 0 runs, 0 minutes and the status `not_enough_runs`, so that a client never has to guess a missing band. Each band comes with its bounds in bpm, HRmax × bound / 100 rounded to the nearest integer (half up); an open end has no bound. The result also gives the number of runs of the period that passed the label filter, whether or not they have a stretch, so that a client can say how many runs were looked at when none has one.

| Parameter | Value | Status |
|---|---|---|
| Slice | 60 s | To calibrate (30 s gives fewer stretches; the band medians are almost the same) |
| Warm-up removed | 10 min of timer time | Sourced (§4) |
| Cut at a gap above | 30 s | To calibrate (largest observed gap: 13 s) |
| Stability of a slice | within 5 % of the mean speed of the stretch | To calibrate (depends on the slice size) |
| Minimum stretch | 4 min (first minute included) | To calibrate |
| Removed at the start of a stretch | 1 slice (about 60 s) | To calibrate |
| Band width | 5 points of % of HRmax, from 50 to 100 %, plus an open band below 50 % and one above 100 % | Convention (the bands of Vesterinen et al. 2017 are 70, 80 and 90 %) |
| Minimum runs per band | 6 | To calibrate |

**Limits.**
- The speed is raw: no grade correction, no wind, heat or fatigue correction. At equal heart rate, a faster pace can come from any of them, not only from fitness.
- The cumulative distance is 2.2 % higher on average than the integral of the recorded speed (−7.5 % to +0.5 % depending on the run, cause unknown): the speeds follow the distance.
- Heart rate lags the effort at the start of a stretch, which the first minute removed only partly covers, and it drifts inside a long stretch (median +0.29 bpm/min). Slices are classed one by one, so no band is polluted by a whole stretch.
- A single long run can carry a large part of a band (41 % of the minutes of one band in the first data set). The number of runs is given for that reason.
- Treadmill runs are not excluded in this version; their speed comes from a foot pod or the belt and their heart rate response differs from outdoors.
- The mean is more sensitive to atypical values than the median. On the first data set the two differ by 1.4 % at most per band, and removing the largest run of a band moved the mean by 1.0 to 3.3 % and the median by 0.4 to 3.6 %.
- **The profile is not guaranteed to rise with heart rate.** On the first data set, the 70–75 % band came out slightly faster than the 75–80 % band, and the 70–75 % band rested on few minutes (15 min over 7 runs). No calculation error was found; plausible causes are stretches whose heart rate sits near a band edge (74–75 %), a fractionated session whose slices are classed one by one, and the lag of heart rate behind speed. Neighbouring low bands should be compared with caution.
- **High bands are fed mostly by non-aerobic runs.** The only filter is the one the user sets (labels), so by default every run counts. Easy and long runs rarely reach 85 % of HRmax: on the first data set, runs with a non-aerobic label made up 61 % of the minutes of the 85–90 % band. Filtering by label changes what the band describes: aerobic runs only, or all runs.
- There are **two definitions of "steady"** in this document: the coefficient of variation of lap speeds in §4 (EF) and the 5 % band around the mean of slice speeds here.

**Not in this version.** An uncertainty on the values, a comparison between two periods, and a verdict on progress. They need a statistical layer that takes into account that stretches of the same run are not independent. Candidate methods: a mean ± 1.96 standard errors over the per-run values, then a speed-heart-rate curve with a per-run index followed by a Theil–Sen trend (§9).
