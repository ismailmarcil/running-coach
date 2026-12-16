# running-coach

🇬🇧 English · 🇫🇷 [Français](README.fr.md)

**A local, open-source running analyst. It reads your Garmin runs and answers one question: is my aerobic endurance improving?**

Running platforms show advanced metrics without saying how they are computed. Here every number has a written definition: its formula, the data it uses, when it is valid, its limits and its sources ([`science.md`](science.md)). The code follows that document, and an analysis is implemented only once it is defined there.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/progress-dark.png">
    <img src="assets/progress-light.png" alt="The Progress page: efficiency factor over twelve weeks, and pace by heart-rate band" width="720">
  </picture>
</p>

## What it does

- **Overview**: your runs and your weekly totals (distance, time, number of runs) over 4 weeks to a year, or between two dates.
- **Activity**: one run, lap by lap, with its labels (`easy`, `long`, `tempo`, `intervals`…), and arrows to the previous and next run.
- **Progress**: two measures of aerobic endurance, each with its own run filter:
  - **Efficiency factor (EF)**: the distance covered per heartbeat over the longest steady, aerobic part of each run, with a 4-week average, a robust trend line (Theil–Sen) and a verdict (`improving`, `declining`, `unclear`) from a 95 % confidence interval.
  - **Pace by heart-rate band**: at each band of 5 points of your maximum heart rate, how fast you run (mean and typical range), computed on steady stretches of at least 4 minutes. Bands with fewer than 6 runs are not given a pace.
- **Aero, the coach** (optional): a short written reading of the page you are on. It explains results produced by the code and cites the runs they come from; **it does not compute anything**, and its figures are checked against the results.

<p align="center">
  <img src="assets/overview-light.png" alt="Overview: weekly distance over twelve weeks" width="400">
  <img src="assets/aero-light.png" alt="Aero reading a run: the efficiency factor against the four-week average, and the decoupling" width="250">
</p>

Both measures and their limits are defined in [`science.md`](science.md): [§5 EF](science.md#5-efficiency-factor-ef), [§9 trends](science.md#9-trends-over-time), [§14 pace by heart-rate band](science.md#14-speed-by-heart-rate-band).

## Quick start (Docker)

You need [Docker](https://www.docker.com/products/docker-desktop/) with Compose and a Garmin Connect account.

```bash
git clone https://github.com/ismailmarcil/running-coach
cd running-coach
cp .env.example .env     # set TZ to your time zone, e.g. Europe/Paris
docker compose run --rm api coach login      # sign in to Garmin Connect
docker compose up --build
```

Then open <http://localhost:3000>. The first start is slower: Docker builds the images, then the sync imports the last 365 days of runs. On Linux, also set `UID` and `GID` in `.env` (`id -u`, `id -g`).

To get the pace-by-band card, tell the app your maximum heart rate (otherwise it uses the value set in your watch when available):

```bash
docker compose exec api coach profile --hr-max 190
```

The full guide (commands, data folders, running without Docker, troubleshooting) is in French: [README.fr.md](README.fr.md).

## Your data

- Your runs, the database and the Garmin tokens stay on your machine (`data/` and `~/.garminconnect`). Only the dashboard is exposed, on `127.0.0.1:3000`.
- The network is used for the Garmin import and, **only if you enable Aero with a remote model**, to send it the *analysis results* of your runs: never the FIT files nor the GPS track.
- Aero is off while `AERO_API_KEY` is empty and the rest works as usual. It speaks any OpenAI-format API: Groq's free tier by default, or a model on your machine with Ollama (see `.env.example`).

## Status and limits

This is an early version: the thresholds of both measures are still being calibrated on real runs, and the measures are validated on one runner's data so far.

- Speeds are raw: no grade, wind, heat or fatigue correction. A faster pace at the same heart rate can come from any of them, not only from fitness.
- Neighbouring low heart-rate bands can come out in the "wrong" order on few runs, and high bands are mostly fed by hard sessions unless you filter by label (see [§14, Limits](science.md#14-speed-by-heart-rate-band)).
- Your maximum heart rate can only be entered with `coach profile --hr-max` for now; there is no screen for it, nor for the Garmin sign-in.
- Garmin only, through the unofficial [`garminconnect`](https://github.com/cyberjunky/python-garminconnect) library, which can break when Garmin changes its service. Not affiliated with, nor endorsed by, Garmin.
- The phone layout of the pace-by-band card is not tuned yet.
- It is not medical advice.

**Next:** comparing two periods and an uncertainty on the pace-by-band values, the coach's reading of that card, a maximum heart rate and sign-in screen, per-run-type measures, other sources (Strava, Apple Watch).

## For developers

FastAPI and SQLite on the back end, Next.js on the front end. The code is organised in three layers: parsing of the FIT files, analyses as pure functions (`analytics/science/`) with their thresholds in one place, and an API that returns data and codes, never sentences. Tests: `cd backend && uv run pytest`, then `cd frontend && npm test`. Details: [README.fr.md](README.fr.md), section 6.

## License

[MIT](LICENSE).
