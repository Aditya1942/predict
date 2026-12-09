# predict web

React front end for `predict` (spec: `docs/specs/2026-12-09-web-app.md`; terms: `GLOSSARY.md`).

```sh
npm install
uv run predict serve      # API on 127.0.0.1:8765 (in another shell, from the repo root)
npm run dev               # http://localhost:5173, proxies /api → 127.0.0.1:8765
npm run build             # web/dist, served by `predict serve` when present
npx tsc -p tsconfig.app.json --noEmit
```

Stack: Vite, React 19, TypeScript (strict), Tailwind v4, `motion`, TanStack Query, React Router, Sonner (toasts).

## Layout

```
src/
  api/        types.ts (schema.py mirror + API shapes), client.ts (fetch), queries.ts (hooks), usePredictionJob.ts (SSE)
  app/        AppShell (top bar + <Outlet/>), Toaster
  components/ shared UI (below)
  features/matches/  Matches-page parts (DayStrip, CompetitionRail, MatchRow, PredictButton, StepTracker)
  lib/        format.ts, paths.ts, theme.ts, competitions.ts
  pages/      MatchesPage, HistoryPage, TeamPage, PredictionPage, NotFoundPage
```

## Tokens

Semantic CSS variables in `src/index.css`, exposed as Tailwind colors. Use only these:
`bg-canvas` (page), `bg-surface` (cards), `bg-surface-raised`, `bg-hover`, `border-line` / `ring-line`, `border-line-strong`,
`text-fg` / `text-fg-muted` / `text-fg-subtle`, `bg-accent` + `text-on-accent` (filled), `bg-accent-soft` + `text-accent-fg` (tinted),
`bg-seg-1..3` (non-Pick bar segments), `text-danger` / `bg-danger-soft`, `text-live`.
Accent means one thing: the Pick / primary / selected. Type sizes: `text-caption`, `text-body-sm`, `text-body`, `text-title`, `text-display`.
Easing: `ease-(--ease-out)`. Use `tabular-nums` on every number. Add `pressable` to custom buttons for press feedback.
Theme: `<html data-theme="dark|light">`, `useTheme()` from `lib/theme`.

## Shared components (`src/components`)

| Component | Props | Notes |
|---|---|---|
| `ProbBar` | `home, draw, away, pick?, size?: 'sm'\|'md', labels?` | Segmented Match Result bar. Pick segment = accent. `md` shows labels + %. |
| `OverUnderBar` | `over, under, line, pick?, size?` | Total Goals bar. |
| `PickChip` | `label, prob?, tone?: 'accent'\|'neutral', title?` | `[H 47%]` pill. Helpers: `resultPickLabel`, `totalGoalsPickLabel`. |
| `MarketPickChips` | `markets: Market[]` | 3 chips from a Prediction's `markets`. |
| `SummaryPickChips` | `summary: FlatMarkets` | 3 chips from a `PredictionSummary` or `latest_prediction.markets`. |
| `TeamName` | `name: string\|null, fallback?, crest?` | Links to `/teams/:name`. Use for every team name. `null` → muted, unlinked. |
| `Crest` | `name, size?: 'sm'\|'lg'` | Initials disc (no real crests). |
| `CompetitionBadge` | `code, name?, variant?: 'badge'\|'full'` | Short code square (UCL, PL…), optionally + name. |
| `Table`, `THead`, `TBody`, `Tr`, `Th`, `Td` | native props; `Tr interactive`, `Th/Td numeric\|align` | Card-styled scrollable table. |
| `SortableTh` + `useTableSort(rows, initial, accessors)` | `sortKey, sort, onSort, firstDirection?` | Client-side sorting; sets `aria-sort`. |
| `Skeleton`, `SkeletonRows` | `className` / `count, className` | Loading placeholders. |
| `Button` | `variant?: 'primary'\|'secondary'\|'ghost', size?: 'sm'\|'md'` | One `primary` per view. |
| `EmptyState` | `title, icon?, action?, children?` | Empty/error lists. |
| `PageContainer`, `PageHeader` | `title, subtitle?, actions?` | Standard page width/gutters + title row. |
| `Icons` | SVG props | `ChevronDown`, `ArrowUp/Down`, `Check`, `X`, `Alert`, `Spinner`, … (stroke = currentColor). |

## Data hooks (`src/api/queries.ts`)

`useMatches(from, to, competition?)`, `useCompetitions()`, `usePredictions({team, competition, limit, offset})`,
`usePrediction(id)`, `useTeamPredictions(name)`, `useSyncMatches()`. `usePredictions` also takes `sort: 'made_at'|'kickoff'`; `competition` is a code ("PL"). `usePredictionJob({onSaved})` → `{status, steps, current, predictionId, error, start(body), reset(), isBusy}`.
Formatting: `pct`, `formatDateTime`, `formatRelative`, `findMatchResult`, `findTotalGoals` (`lib/format`). Routes: `paths.team(name)`, `paths.prediction(id)` (`lib/paths`).
