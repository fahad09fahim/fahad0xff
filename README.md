# Fahad0xFinder

A **local-first** tool for discovering legitimate, active, **self-hosted** bug
bounty programs that offer **real monetary rewards** — while filtering out spam,
scams, dead programs, generic VDPs, and programs hosted on third-party bounty
platforms.

Fahad0xFinder runs entirely on your machine. The only external output is optional
**Discord notifications** via a webhook.

---

## What it does

- Searches public sources (DuckDuckGo, Bing, GitHub) using configurable queries.
- Checks `/.well-known/security.txt` and `/security.txt` on discovered domains.
- Normalizes and deduplicates candidate URLs and organizations.
- Detects **self-hosted** vs **third-party** (HackerOne, Bugcrowd, Intigriti, …) programs.
- Extracts **monetary rewards**, **scope**, **reporting method**, and **security contact**.
- Verifies the official organization/domain relationship and program status.
- Classifies programs as **Paid / VDP / Hall of Fame / Swag / Unknown**.
- Stores everything in a local **SQLite** database with **per-field evidence**.
- Detects **new / changed / closed** programs and sends targeted Discord alerts.
- Provides a **web dashboard** (React + Tailwind + FastAPI) and a **CLI**.

## What it does NOT do

Fahad0xFinder is a *discovery and monitoring* tool, not a security scanner. It does
**not** port scan, subdomain enumerate, fuzz, exploit, authenticate to, bypass
WAF, test XSS/SQLi/SSRF/IDOR, or submit reports to any target. It only reads
public bounty-program information.

---

## Installation

Requires **Python 3.10+** and **Node.js 18+**.

```bash
git clone <repo>
cd fahad0xfinder

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt

cp .env.example .env
```

Edit `.env` and add your Discord webhook URL:

```env
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...
```

> `.env` is git-ignored and is never committed.

### Frontend

```bash
cd frontend
npm install --include=dev
```

---

## Running

### One command (web dashboard + backend)

```bash
./start.sh
```

Then open **http://localhost:3000**.

The script starts the FastAPI backend on `127.0.0.1:8000` and the Vite dev
server on `127.0.0.1:3000`, and sets up a virtual environment / dependencies on
first run.

### CLI

```bash
fahad0xfinder discord-test   # test the Discord webhook
fahad0xfinder discover       # run discovery
fahad0xfinder verify         # re-verify existing programs
fahad0xfinder changes        # show recent changes
fahad0xfinder new            # show recently discovered programs
fahad0xfinder programs       # list stored programs
fahad0xfinder program <URL>  # analyze a single URL
fahad0xfinder status         # summary
fahad0xfinder review         # manual review queue
```

Or, without installing the entry point:

```bash
python -m fahad0xfinder discover
```

---

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `DISCORD_WEBHOOK_URL` | — | Discord webhook (the only external output) |
| `DATABASE_PATH` | `data/fahad0xfinder.db` | SQLite database location |
| `REQUEST_TIMEOUT` | `15` | HTTP request timeout (seconds) |
| `MAX_CONCURRENT_REQUESTS` | `5` | Concurrent fetch limit |
| `MIN_REWARD` | `0` | Minimum reward (USD) to consider |
| `SELF_HOSTED_ONLY` | `true` | Focus on self-hosted programs |
| `HOST` / `PORT` | `127.0.0.1` / `8000` | Backend bind address |

Search queries live in `config/queries.yaml` and can be edited freely.

The web UI **Settings** page can also configure the webhook, per-event
notification toggles, and an automatic discovery schedule (manual, 6h, 12h, 24h,
or a custom interval). Stored webhook secrets are never returned by the API.

---

## How it works

```text
Search public sources → collect candidate URLs → normalize → identify org
→ determine hosting/platform → extract rewards/scope/contact → verify official
domain → check status → classify → deduplicate → compare with DB
→ detect NEW/CHANGED/CLOSED → store evidence → notify Discord
```

Only **`SELF_HOSTED + ACTIVE + PAID`** programs trigger a "new program" alert.
Programs with incomplete evidence go to a **manual review queue** rather than
being silently marked verified.

Every important classification is backed by stored **evidence** — the system
never invents reward values or verification facts.

---

## Database

SQLite file at `data/fahad0xfinder.db` with tables: `programs`, `evidence`,
`program_changes`, `discovery_sources`, `notification_history`, and
`discovery_runs`.

---

## Troubleshooting

- **`fahad0xfinder` command not found** — ensure the virtual environment is active, or
  run `pip install -e .` to install the console script.
- **Frontend builds missing dev deps** — if `NODE_ENV=production` is set in your
  shell, use `npm install --include=dev`.
- **Discord test fails** — verify the webhook URL and that the backend is running.
- **No results** — the tool returns fewer results rather than inventing them.
  Broaden `config/queries.yaml` or check network access to search providers.

---

## Responsible-use boundary

Use Fahad0xFinder only against programs you are authorized to research. It is a
discovery aid; it does not perform any offensive testing and should not be used
to target systems you do not own or are not permitted to test.
