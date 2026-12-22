# predict

Football Match probabilities from the terminal. Name a Match (or one team) and it finds the next Match in the
Premier League, La Liga, Bundesliga, Serie A, Ligue 1 or Champions League, and gives three Markets: Match Result,
Total Goals 1.5 and Total Goals 2.5, each with a % and a Pick.

- A time-decayed Dixon-Coles goals model sets every % (plus League Strength for Champions League Matches).
- Team News is researched by Claude and scored by local Kev (or Claude, when Kev isn't running) into a small,
  capped nudge to Projected Goals.
- API-Football's prediction is shown beside ours as a Second Opinion, never blended in.
- Claude writes a short Conclusion. Every Prediction is saved to the Prediction History.

## Setup

1. `uv sync`
2. Log in to Claude once: `claude login`. Claude runs on that subscription login; do not set `ANTHROPIC_API_KEY`.
3. Put your keys in `~/.predict/.env` (a `.env` in the current directory overrides it; see `.env.example`):

   ```
   FOOTBALL_DATA_ORG_TOKEN=...   # required, free at football-data.org
   API_FOOTBALL_KEY=...          # optional, free at api-football.com; no key, no Second Opinion
   # PREDICT_CLAUDE_MODEL=sonnet
   # KEV_URL=http://127.0.0.1:8009
   # PREDICT_SCORER_MODEL=haiku   # Claude model that scores Team News when Kev isn't running
   # OBSCURA_PATH=                # only if `obscura` is not on PATH
   ```

4. Optional: start Kev in its own terminal before predicting: `scripts/kev-serve.sh`. Not running, Claude scores
   Team News instead (with a note); if Claude fails too, the Prediction runs with no Team News nudge.

## Usage

```sh
uv run predict "Arsenal"                          # Arsenal's next Match
uv run predict "Arsenal v Real Madrid"            # next Match between them (also vs, -, –, —)
uv run predict "Inter" --date 2026-12-14          # the Match on that date (within 14 days)
uv run predict "Arsenal" --no-news                # skip Team News (research + scoring); stats only
uv run predict "Arsenal" --fresh                  # re-fetch fixtures, Team News and Second Opinion
uv run predict "Arsenal" --json                   # raw Prediction document instead of the view
uv run predict history [--team arsenal] [--limit 20]   # past Predictions, newest first
uv run predict history 1 [--json]                 # redraw one stored Prediction
```

- A full Prediction takes about 1 minute (mostly Claude). The first run takes ~2 minutes more while it caches
  team lists and UEFA results.
- Caches live in `~/.predict/cache/`; delete it for a full reset. Records (Prediction History, Upcoming Matches,
  paper betting) live in the Supabase Postgres database named by `DATABASE_URL`; see [Database](#database).
- If a team name is ambiguous the terminal asks; under `--json` it stops with the candidates.

## Web app

A local web client: Matches by day with a Predict button, Prediction History, Team History and a Prediction View.
Needs the Setup above (keys, Claude login; Kev optional).

1. Install the client once: `cd web && npm install`
2. Load Matches once (and again whenever you want fresh fixtures): `uv run predict upcoming sync`.
   The **Sync** button in the app does the same.
3. Run it, either way:
   - **One server**: `cd web && npm run build`, then `uv run predict serve` and open http://127.0.0.1:8765
   - **Dev with hot reload**: `uv run predict serve` in one terminal, `cd web && npm run dev` in another, and open
     http://localhost:5173 (it forwards `/api` to port 8765)
4. `uv run predict serve --port 9000` changes the port. It only listens on 127.0.0.1.

- A Predict click takes about 1 minute; the row shows each step live, then opens the Prediction.
- Predictions made in the app and from the terminal share the same Prediction History (the `predictions` table).
- [Web app spec](docs/specs/2026-12-09-web-app.md)

## Paper betting

A one-month experiment: about 9,000 pretend Paper Accounts, each following one Strategy, bet on every Match using
API-Football's free odds. No real money and no bookmaker accounts. The aim is to find out whether any Strategy
has a real Edge. [Spec](docs/specs/2026-12-10-paper-betting.md)

### First time

1. Put `API_FOOTBALL_KEY` (free plan) in `~/.predict/.env`.
2. Load Matches: `uv run predict upcoming sync`.
3. Create the Paper Accounts (₹10,000 each): `uv run predict paper seed`. Running it again only adds new ones.
4. Optional dry run: `uv run predict paper tick` runs one pass and exits.

### Start and stop betting

The daemon (`predict paper run`) loads Matches each day, takes odds at each Time Point, places Paper Bets and
settles them. On macOS it runs as a launchd agent and starts at login; on Linux it runs as a systemd user service
and starts at boot. Either way it restarts if it stops. Run it on one machine only: they share the database.

- Start: `scripts/paper-launchd.sh install` (macOS) or `scripts/paper-systemd.sh install` (Linux)
- Check it is running: the same script with `status`
- Stop: the same script with `uninstall`
- Run it in this terminal instead (stop with Ctrl-C): `uv run predict paper run`

On a Mac, keep it awake. A Time Point that passes while it sleeps is recorded as Missed. Matches kick off in the
European evening, so the in-play Time Points fall late at night in India. Plug in and run
`sudo pmset -c sleep 0`, or keep `caffeinate -is` open in a terminal. On battery, closing the lid still puts the
Mac to sleep.

### See the results

- Terminal: `uv run predict paper report --headline` shows the 10 Headline Strategies against the pass mark.
- Browser: `cd web && npm run build` once, then `uv run predict serve` and open http://127.0.0.1:8765/paper
  for every Paper Account. Stop the server with Ctrl-C. Betting carries on without it.
- `uv run predict paper settle` settles finished Matches now instead of waiting for the daemon.

### Other

- `uv run predict paper replay --strategy ID` runs a new Strategy over stored odds. Replay results never count
  as evidence.
- Data lives in the database (`paper_*`, `odds_snapshots`, `model_snapshots`, `tp_runs`, `missed`, `api_calls`
  tables); logs in `~/.predict/paper.log`. To start over, stop the daemon, empty those tables, then seed again.
- The free plan allows 100 API-Football requests a day. Predictions made in the web app or the terminal use the
  same allowance, but the daemon does not count them.

## Development

```sh
uv run pytest           # never touches the network
uv run pytest -m live   # one real Prediction end to end (needs keys, Claude login; Kev optional); saves nothing
uv run ruff check
```

## More

- [Spec](docs/specs/2026-12-09-predict-rewrite.md): what it does and why
- [GLOSSARY.md](GLOSSARY.md): the terms used here (Match, Market, Pick, News Factor, ...)
- [ADR 0001](docs/adr/0001-stats-model-sets-probabilities-ai-only-adjusts.md): the stats model sets the %; AI only adjusts
- v1 lives at commit `a844373` (branch `archive/v1` was deleted)

## Database

All records live in one Postgres database on Supabase ([ADR 0002](docs/adr/0002-supabase-postgres-for-records.md)).
Caches stay on disk under `~/.predict/cache/`.

1. Put the **Session pooler** URI in `~/.predict/.env` (Supabase dashboard → Connect → Session pooler, port 5432;
   the direct connection is IPv6-only):
   `DATABASE_URL=postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres`
   (no `[ ]` around the password; URL-encode `@ : / # ?` in it).
2. Schema: `supabase/migrations/`. Apply new files with the Supabase CLI (`supabase db push`) or the Supabase MCP
   server. The app never creates tables itself.
3. Moving old local data, once, into an empty database: stop the daemon, then `uv run predict db import-sqlite`
   (reads `~/.predict/history.db`, `upcoming.db`, `paper.db`; ids are kept).
4. Tests need no Supabase: they start a throwaway local Postgres 17 (`brew install postgresql@17`), or use
   `PREDICT_TEST_DATABASE_URL` if set.
