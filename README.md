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
- Runs a **recon-only** attack-surface mapping engine (rate-limited, robots-respecting) against
  targets you set, producing endpoints, parameters, API schemas, JS findings, historical URLs,
  directory listings, and a prioritized **manual-hunt brief**.
- Provides a **web dashboard** (React + Tailwind + FastAPI) and a **CLI**.

## What it does NOT do

Fahad0xFinder is a *discovery and monitoring* tool, not a security scanner. It does
**not** port scan, fuzz, exploit, authenticate to, bypass WAF, test XSS/SQLi/SSRF/IDOR, or
submit reports to any target. It only reads public bounty-program information.

The recon engine is **read-only** (`GET`/`HEAD` only): it respects `robots.txt` by default,
stays inside the target scope, is per-target rate-limited (with adaptive backoff on
`429`/`Retry-After`), never submits forms, and never sends attack payloads. Secrets found in
client code are **redacted before storage**. You hunt manually from the brief.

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

# Recon (recon-only attack-surface mapping)
fahad0xfinder recon add <URL> --webhook <discord-url>  # add a recon target (+per-target webhook)
fahad0xfinder recon targets         # list recon targets
fahad0xfinder recon scan <target>   # run a rate-limited recon scan (saves + notifies)
fahad0xfinder recon report <target> --save  # print / save the prioritized brief
```

Or, without installing the entry point:

```bash
python -m fahad0xfinder discover
```

---

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `DISCORD_WEBHOOK_URL` | — | Discord webhook for **program discovery** notifications |
| `RECON_WEBHOOK_URL` | — | Discord webhook for **recon** notifications (falls back to `DISCORD_WEBHOOK_URL`) |
| `DATABASE_PATH` | `data/fahad0xfinder.db` | SQLite database location |
| `REQUEST_TIMEOUT` | `15` | HTTP request timeout (seconds) |
| `MAX_CONCURRENT_REQUESTS` | `5` | Concurrent fetch limit |
| `MIN_REWARD` | `0` | Minimum reward (USD) to consider |
| `SELF_HOSTED_ONLY` | `true` | Focus on self-hosted programs |
| `RECON_REQUESTS_PER_SECOND` | `1` | Default recon rate limit (per target) |
| `RECON_MAX_CONCURRENCY` | `2` | Default recon concurrency (per target) |
| `RECON_MAX_DEPTH` | `3` | Default crawl depth |
| `RECON_MAX_PAGES` | `300` | Default max pages per scan |
| `RECON_RESPECT_ROBOTS` | `true` | Honour `robots.txt` (per-target overridable) |
| `RECON_FETCH_TIMEOUT` | `15` | Recon request timeout (seconds) |
| `HOST` / `PORT` | `127.0.0.1` / `8000` | Backend bind address |

Recon keyword weights, probe paths, static extensions, tracking params and the hidden-parameter
wordlist live in `config/recon.yaml` and `config/wordlists/params.txt` and can be edited freely.

Webhook URLs can be set in three places — the first **non-empty** value wins:

1. **`config/webhooks.yaml`** — manual edit (see `config/webhooks.example.yaml`). Keys:
   `programs_webhook_url`, `recon_webhook_url`.
2. **`data/settings.json`** — via the Settings UI.
3. **`.env`** — `DISCORD_WEBHOOK_URL` / `RECON_WEBHOOK_URL`.

`config/webhooks.yaml` is git-ignored (it holds secrets).

Search queries live in `config/queries.yaml` and can be edited freely.

The web UI **Settings** page can also configure the webhook, per-event
notification toggles, and an automatic discovery schedule (manual, 6h, 12h, 24h,
or a custom interval). Stored webhook secrets are never returned by the API.

---

## Recon (recon-only attack-surface mapping)

The **Recon** page (sidebar) lets you create a *recon target* — a domain or seed URL with its own
scope and per-target rate limit — and scan it. Use the resulting brief to hunt manually.

**Phases** (each toggleable per scan):

1. **known files** — `robots.txt` (Allow/Disallow + `Sitemap:` + `Crawl-delay`), XML sitemaps
   (incl. nested indexes), well-known files.
2. **historical** — Wayback Machine CDX (bounded, paginated) and optional Common Crawl.
3. **crawl** — depth-ordered BFS, same-scope, `GET`/`HEAD` only; rich HTML extraction (attributes,
   forms, htmx, meta-refresh, srcset, SVG href, nested `iframe`), response headers, and JS endpoint
   mining (inline + external bundles).
4. **swagger/openapi** — probes curated Swagger/OpenAPI/ReDoc paths, classifies, and parses specs
   into endpoints (SSO/login false positives rejected).
5. **dlisting** — walks parent paths and detects open directory listings.
6. **params** — inventories parameters from links/forms and discovers hidden ones by bounded,
   behavioural `GET` probing (status/length/reflection deltas).

**Recon intelligence (deterministic, offline).** Every endpoint is scored by interest keywords,
sensitive parameter names, method and kind; endpoints are grouped into route families; and the
brief maps the surface to manual-hunt leads (object-reference/BOLA candidates, admin/internal
surfaces, URL/file parameters, API families, JS secrets, source maps, config files, exposed API
docs, directory listings). No LLM and no external analysis — everything runs locally.

**Rate-limit control.** Each target has its own requests/second and concurrency, editable from the
UI (and applied **live** to a running scan). The limiter adapts to `429`/`Retry-After` with
exponential backoff and a per-host cooldown.

**Results, locally and to Discord.** On scan completion the brief is:

- **saved locally** as Markdown under `logs/recon/target-<id>/run-<runId>.md` (plus `latest.md`), and
  readable live in the UI and via `GET /api/recon/targets/{id}/report` (`text/markdown`),
  `GET .../brief` (JSON), and the CLI (`recon report <target>`, `--save`);
- **pushed to Discord** as a summary embed (counts, top leads, notable findings) with the **full
  Markdown report attached**. There are **two independent webhooks** — a *program discovery* webhook
  and a *recon* webhook — configured separately in **Settings** (each with its own Test button). Recon
  uses the recon webhook, falling back to the program webhook if the recon one is empty; any recon
  target can additionally override it with its own webhook on the target's detail page
  (`PUT /api/recon/targets/{id}/webhook`, test with `.../test-webhook`). The `notify_recon` toggle in
  Settings controls recon notifications.

**Safety.** Read-only `GET`/`HEAD`; `robots.txt` respected by default (opt out per target);
same-scope only; forms are never submitted; secrets are redacted before storage. Only run recon
against targets you are authorized to test.

Recon API is under `/api/recon/*` (targets, limits, webhook, scan control/status, endpoints, params,
findings, schemas, runs, `brief`, `report`). Storage lives in the `recon_targets`, `recon_runs`,
`recon_endpoints`, `recon_params`, `recon_findings`, and `recon_schemas` tables.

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
`program_changes`, `discovery_sources`, `notification_history`, `discovery_runs`,
and the recon tables `recon_targets`, `recon_runs`, `recon_endpoints`,
`recon_params`, `recon_findings`, and `recon_schemas`.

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
