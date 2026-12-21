# LIFE · ONE · DAY — A Day in Someone Else's Shoes

> Swap bodies. Would it be any better? Blind-draw a person and live their day all over again.

🌐 [中文](README.ch.md) ｜ English

- **Live demo**: https://life-one-day.pages.dev/
- **GitHub**: https://github.com/palaom/life-one-day
- **Gitee**: https://gitee.com/palaom/life-one-day

## What is this

A single-file static web prototype. The system randomly draws a person based on public job statistics — occupation, age, gender, location, and circumstances — then runs a timeline from **00:00 to 23:59**. Events and decision points appear along the way; at the end, health, mood, income, and working hours are summarized with a one-line reflection and a soul-searching question.

> Demo data, not real people. Individual figures are estimates, not precise statistics.

## Features

- **Blind draw**: job × profile randomized; once confirmed, the day starts directly — no nudge to re-roll.
- **0–24 timeline**: covers late-night and cross-midnight shifts, including noon break and overnight sleep nodes.
- **Decision points**: a choice is locked once made and cannot be undone; skipping the whole day lets the system choose automatically.
- **Live status**: five dimensions — health / mood / income / hours / delivery — updated in real time.
- **End-of-day review**: health, sleep, income, and hours compared against public reference values and their sources.
- **Sharing**: copyable text summary, a runtime-generated share card, and a cross-platform share fallback.

## Built-in jobs (18)

Different employment types: piece-rate, commission, monthly/daily salaried.

| Job | Pay model | Job | Pay model |
| --- | --- | --- | --- |
| Food delivery rider | Piece-rate | Night-shift nurse | Salaried |
| Ride-hailing driver | Commission | Attending physician | Salaried |
| Restaurant server | Salaried | Lawyer | Commission |
| Courier | Piece-rate | Financial analyst | Salaried |
| Factory line worker | Salaried | University teacher | Salaried |
| Office clerk | Salaried | Grain farmer | Piece-rate |
| Civil servant | Salaried | Housekeeper / hourly cleaner | Piece-rate |
| School teacher | Salaried | Street-food shop owner | Commission |
| Software engineer | Salaried | Warehouse hourly sorter | Piece-rate |

## Tech stack

- Plain HTML / CSS / JavaScript, **single-file self-contained**; no framework, no build step.
- Data is inlined as the `DB_JOBS` JSON; Python scripts handle the local pipeline "data source → engine → output".
- Fonts load from CDN (Noto Sans SC) with system-font fallbacks; the app still works if the CDN is unavailable.

## Local build

```bash
python3 db/build_jobs.py    # data source -> jobs-db.json
python3 db/build_html.py    # engine inlined -> index.html
python3 db/make_og.py       # only when og.png needs redrawing
cp index.html deploy/index.html
```

Open `index.html` in a browser to preview.

## Project layout

| Path | Description |
| --- | --- |
| `index.html` | Final single-file output (inlined 18-job `DB_JOBS`, no local static deps) |
| `deploy/index.html` | Pages deployment copy (identical to root `index.html`) |
| `deploy/og.png` | Default social share thumbnail (1200×630, Open Graph / Twitter Card) |
| `db/build_jobs.py` | Job data source |
| `db/jobs-db.json` | Generated data output |
| `db/build_html.py` | Frontend engine |
| `db/cities.py` | Place database (real prefecture-level cities + county/town generic labels) |
| `db/make_og.py` | Script to regenerate `og.png` |

## Deploy to Cloudflare Pages

The `deploy/` directory is the site root; pure static, no build step:

```bash
npx wrangler pages deploy deploy --project-name life-one-day --branch main
```

## Data notes

- Income baselines are estimated by **job × region × age / gender**, based on public sources such as NBS industry average wages, time-use surveys, and migrant-worker monitoring reports.
- **Total compensation (pre-tax package)**: for formal salaried roles, pre-tax pay plus employer-borne social insurance, housing fund, and annuity contributions; piece-rate, commission, self-employed, and daily-wage roles count daily net income with no fixed employer contributions.
- **Take-home pay**: estimated after individual social insurance, housing fund, and income tax deductions; rates are simplified to common ranges, and special tax deductions are not applied.
- Health, sleep, and working-hour references come from public surveys and statistical releases; see "Reference sources" on the review page.

## Version

**V0.1.0** · 老猫出品 (By Lao Mao)

---

*Code and content are for learning and demonstration only. People, income, and status shown are randomly generated estimates.*
