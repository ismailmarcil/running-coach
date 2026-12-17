# running-coach

**A local, open-source dashboard for your Garmin runs: your training history, metrics for each run, and evidence to help answer questions about your progress.**

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/progress-dark.png">
    <img src="assets/progress-light.png" alt="The Progress page: efficiency factor over twelve weeks, and pace by heart-rate band" width="760">
  </picture>
</p>

## Why

- **Every metric is explained and sourced.** Its formula, the data it uses, when it is valid, its limits and its references are written in [`science.md`](science.md).
- **Your raw data is yours.** The original watch files stay on your machine, untouched, next to a SQLite database you can query however you like.

## What you see

### Overview: your history

Weekly distance, time and number of runs over 4 weeks to a year, or between two dates, with the list of your runs. You can filter by run type.

<p align="center"><img src="assets/overview-light.png" alt="Overview: weekly distance over twelve weeks and the latest runs" width="640"></p>

### A run: what happened

Lap by lap pace and heart rate, the run types (`easy`, `long`, `tempo`, `intervals`…), and, when the run allows it, its efficiency factor and aerobic decoupling.

<p align="center"><img src="assets/activity-aero-light.png" alt="A long run with its laps, and Aero's comment on it" width="640"></p>

### Progress: questions about your training

This page gathers evidence to help answer questions about your progress. There is one question so far, **is my aerobic endurance improving?**, looked at from two sides:

- **Efficiency factor (EF)**: the distance covered per heartbeat on the steady, aerobic part of each run, with a 4-week average and the change over the period along a robust trend line ([§5](science.md#5-efficiency-factor-ef), [§9](science.md#9-trends-over-time)).
- **Pace by heart-rate band**: how fast you run in each band of your maximum heart rate. A band with fewer than 6 runs gets no pace ([§14](science.md#14-speed-by-heart-rate-band)).

### Aero, the optional coach

A short written comment on a run or on your EF trend. It explains results produced by the code and computes nothing. It is off until you give it a model key, and everything else works without it.

## Your data

| Where | What |
|---|---|
| `data/raw/` | The files downloaded from Garmin: the original FIT of each run and its JSON summary, never modified |
| `data/coach.db` | A SQLite database built from them: runs, laps, and the points recorded during each run |

For example, your weekly volume over the last four weeks you ran:

```bash
sqlite3 -header -column data/coach.db \
  "SELECT iso_year, iso_week, count(*) AS runs, round(sum(distance_m) / 1000, 1) AS km
   FROM activities GROUP BY iso_year, iso_week
   ORDER BY iso_year DESC, iso_week DESC LIMIT 4"
```

The network is used for the Garmin import and, only if you enable Aero with a remote model, to send it the analysis results of your runs, **including their names**. FIT files and GPS tracks are never sent. The dashboard is only reachable from your machine.

## Install

You need Git, [Docker](https://www.docker.com/products/docker-desktop/) with Compose and a Garmin Connect account.

```bash
git clone https://github.com/ismailmarcil/running-coach
cd running-coach
cp .env.example .env                       # set TZ, e.g. Europe/Paris
docker compose run --rm api coach login    # sign in to Garmin Connect
docker compose up --build
```

Open <http://localhost:3000>. The first start is slower: Docker builds the images, then imports the last 365 days of runs. On Linux, also set `UID` and `GID` in `.env` (`id -u`, `id -g`) and run `mkdir -p ~/.garminconnect` before signing in.

The maximum heart rate set in your watch is used when available. To enter your own:

```bash
docker compose exec api coach profile --hr-max 190
```

To enable Aero, set `AERO_API_KEY` in `.env`: Groq's free tier by default, or a local model with Ollama (see [`.env.example`](.env.example)).

## Limits

- Early version: the thresholds are still being calibrated, on a single runner's data so far.
- Speeds are raw: no correction for hills, wind, heat or fatigue.
- Garmin only, through the unofficial [`garminconnect`](https://github.com/cyberjunky/python-garminconnect) library, which can break. Not affiliated with Garmin.
- It is not medical advice.

## Guide

### Everyday commands

| Command | Use |
|---|---|
| `docker compose up` | Start the app; new runs are imported at startup |
| `docker compose up --build` | Start after updating the code |
| `docker compose down` | Stop (your data is kept) |
| `docker compose exec api coach sync` | Import new runs while the app is running… |
| `docker compose exec api coach process` | …then add them to the database |
| `docker compose run --rm api coach login` | Sign in to Garmin again |
| `docker compose logs api` | See what the import did |

### Without Docker

You need Python 3.12+, [uv](https://docs.astral.sh/uv/) and Node.js 20.9+.

```bash
cd backend
uv sync
uv run coach login
uv run coach sync
uv run coach process
uv run coach serve
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

### Common problems

| You see | Do this |
|---|---|
| `No valid Garmin session, run coach login` | Sign in again |
| `Stopped by Garmin rate limit` | Wait a while, then sync again |
| `required variable TZ is missing a value` | Set `TZ` in `.env` |
| Port 3000 already in use | Stop the other program, for example `npm run dev` |

To erase everything, delete `data/` and `~/.garminconnect`, then revoke the access in your Garmin account's security settings.

## For developers

FastAPI and SQLite on the back end, Next.js on the front end. The code is organised in three layers: parsing of the FIT files, analyses as pure functions (`analytics/science/`) with their thresholds in one place, and an API that returns data and codes, never sentences. Tests: `cd backend && uv run pytest`, then `cd frontend && npm test`.

## License

[MIT](LICENSE).
