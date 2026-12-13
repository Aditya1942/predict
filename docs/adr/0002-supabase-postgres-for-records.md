# Records live in Supabase Postgres; caches stay on disk

The Prediction History, Upcoming Matches and every paper-betting record (Paper Accounts, odds and Model Snapshots, Paper Bets, Missed, the API-Football call budget) live in one Supabase Postgres database, reached over the Postgres protocol through Supavisor's Session pooler with `psycopg`. Before, they were three SQLite files under `~/.predict`. The app will move to a remote host that may be replaced, so the records must outlive the machine. Caches (HTTP responses, Dixon-Coles fits, Team News) stay on local disk: they can be rebuilt, and the 112 MB HTTP cache would take a fifth of the 500 MB free database.

Only the server touches the database, as the table owner. Every table has RLS on with no policies, and the `anon`/`authenticated` roles get no grants, so the Data API exposes nothing. The schema lives in `supabase/migrations/`; the app never creates tables. SQLite is gone entirely: tests run against a throwaway local Postgres 17, so production and tests speak one dialect.

## Considered Options

- **Keep SQLite on the VM's boot volume**: simplest and fastest, but the records die with a reclaimed or rebuilt VM unless backups are added and kept working.
- **supabase-py over the REST Data API**: no password in `.env`, but no multi-statement transactions (the Bankroll sums, idempotent bet placement and budget checks need them), and every table would have to be exposed to the API.
- **Direct connection instead of the pooler**: Supabase's direct host is IPv6-only, and the VM is IPv4.
- **SQLite kept for tests only**: two SQL dialects, so a passing test would not show the Postgres query works.

## Consequences

- Every store call is a network round trip. The project is in `ap-northeast-1` (Tokyo); the VM is in Mumbai, roughly 120 ms each way.
- The free tier pauses a project after a week with no activity. The paper daemon writes every few minutes, so it stays awake while the daemon runs.
- `predict db import-sqlite` copied the old SQLite records in once, keeping ids.
