# Science — how the analyses are computed

> Version 0.10 — 2026-11-15. Algorithm `ef-1` (lap granularity, **in calibration**: its thresholds may still be adjusted on real runs).

Running platforms show advanced metrics (VO2max, race predictor, training status) without saying how they are computed. This project does the opposite: **every number has a written definition** — its formula, the data it uses, when it is valid, its limits and its sources. The code follows this document exactly; an analysis is implemented only once it is defined here.

Two more principles:
- **No silent correction.** When the data is questionable, the analysis still says what it computed, and flags *why* the result may be less reliable.
- **The coach does not compute.** It only explains results produced by this code, and cites the runs they come from.

## 1. Data

All analyses are computed from the original files kept on disk (the FIT file of each run, and the summary Garmin provides with it). When an algorithm changes, its version changes and the whole history can be recomputed.

| Source | Fields | Use |
|---|---|---|
| FIT `lap` | start, timer time, distance, average speed, average heart rate | One segment per lap |
| FIT `session` | `sub_sport` | Treadmill detection |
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
| < 0 % | `negative` | The second half was more efficient (terrain, wind, cooler air, a faster finish heart rate had not followed). Not a problem |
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

All thresholds live in one place in the code (`analytics/science/parameters.py`), passed as an argument, versioned with the algorithm — not user settings.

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

Changing a value changes the algorithm version, except while a version is in calibration.

## 11. Planned

- **Point granularity** (`ef-2`): one-second segments from the FIT points, steadiness checked inside laps, exact warm-up removal, grade per stretch from smoothed altitude.
- **Grade-adjusted pace** (Minetti et al., 2002), once the grade per stretch is reliable.
- **Speed by heart-rate band**: the distribution of speed in each heart-rate range over a period (to be defined here before it is implemented).

## 12. Versions

| Version | Date | Changes |
|---|---|---|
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
