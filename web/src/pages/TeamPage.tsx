import { useMemo } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { useTeamPredictions } from '../api/queries'
import type { PredictionSummary } from '../api/types'
import { Button, buttonClass } from '../components/Button'
import { CompetitionBadge } from '../components/CompetitionBadge'
import { EmptyState } from '../components/EmptyState'
import { Alert } from '../components/Icons'
import { PageContainer } from '../components/Page'
import { PickChip, totalGoalsPickLabel } from '../components/PickChip'
import { Skeleton } from '../components/Skeleton'
import { SortableTh, TBody, THead, Table, Td, Th, Tr, useTableSort } from '../components/Table'
import { Crest, TeamName } from '../components/TeamName'
import { MiniResult, OverCell, SideTag } from '../features/history/parts'
import { OUTCOME_SHORT, teamView, type TeamOutcome, type TeamView } from '../features/history/perspective'
import { competitionRank } from '../lib/competitions'
import { formatDateTime, formatRelative } from '../lib/format'
import { paths } from '../lib/paths'

type Row = PredictionSummary & { view: TeamView }
type SortKey = 'made_at' | 'kickoff'

const OUTCOME_TO_SEGMENT = { win: 'home', draw: 'draw', loss: 'away' } as const
const PERSPECTIVE_LABELS: [string, string, string] = ['Win', 'Draw', 'Loss']
const OUTCOME_LABEL: Record<TeamOutcome, string> = { win: 'Win', draw: 'Draw', loss: 'Loss' }

/** Team History (/teams/:name): every Prediction involving the team, from its side. `name` is URL-decoded by the router. */
export function TeamPage() {
  const { name = '' } = useParams()
  const navigate = useNavigate()
  const q = useTeamPredictions(name)

  const rows: Row[] = useMemo(() => (q.data ?? []).map((s) => ({ ...s, view: teamView(s, name) })), [q.data, name])
  const { sorted, sort, setSort } = useTableSort<Row, SortKey>(
    rows,
    { key: 'made_at', direction: 'desc' },
    { made_at: (r) => r.made_at, kickoff: (r) => r.kickoff },
  )

  const competitions = useMemo(() => {
    const map = new Map<string, string>()
    for (const r of rows) map.set(r.competition, r.competition_name)
    return [...map].sort(([a], [b]) => competitionRank(a) - competitionRank(b))
  }, [rows])

  const open = (id: number) => navigate(paths.prediction(id))

  return (
    <PageContainer>
      {/* header */}
      <header className="mb-6 flex items-center gap-4">
        <Crest name={name} size="lg" />
        <div className="min-w-0">
          <p className="mb-1 text-caption font-medium tracking-[0.05em] text-fg-subtle uppercase">Team History</p>
          <h1 className="text-display font-semibold tracking-tight text-balance break-words">{name}</h1>
          {q.isPending ? (
            <Skeleton className="mt-2 h-4 w-48" />
          ) : (
            q.data &&
            rows.length > 0 && (
              <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-body-sm text-fg-muted">
                <span className="tabular-nums">
                  <span className="font-semibold text-fg">{rows.length}</span>{' '}
                  {rows.length === 1 ? 'Prediction' : 'Predictions'}
                </span>
                <span aria-hidden="true" className="text-fg-subtle">
                  ·
                </span>
                <span className="sr-only">Competitions:</span>
                <span className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
                  {competitions.map(([code, cname]) => (
                    <CompetitionBadge key={code} code={code} name={cname} variant="full" />
                  ))}
                </span>
              </div>
            )
          )}
        </div>
      </header>

      {q.isPending ? (
        <div aria-busy="true" aria-label="Loading Team History" className="flex flex-col gap-4">
          <Skeleton className="h-20 rounded-xl" />
          <Skeleton className="h-64 rounded-xl" />
        </div>
      ) : q.isError ? (
        <div className="rounded-xl bg-surface ring-1 ring-line">
          <EmptyState
            icon={<Alert />}
            title="Couldn’t load Team History"
            action={
              <Button size="sm" onClick={() => void q.refetch()}>
                Try again
              </Button>
            }
          >
            {q.error.message}
          </EmptyState>
        </div>
      ) : rows.length === 0 ? (
        <div className="rounded-xl bg-surface ring-1 ring-line">
          <EmptyState
            title={`No Predictions for ${name} yet`}
            action={
              <Link to={paths.matches()} className={buttonClass('secondary', 'sm')}>
                Go to Matches
              </Link>
            }
          >
            Team History lists every Prediction involving this team, home or away. Team names must match exactly.
          </EmptyState>
        </div>
      ) : (
        <>
          <AggregateStrip rows={rows} />

          {/* wide: table */}
          <div className="hidden md:block">
            <Table>
              <caption className="sr-only">Predictions involving {name}</caption>
              <THead>
                <tr>
                  <SortableTh sortKey="made_at" sort={sort} onSort={setSort}>
                    Made at
                  </SortableTh>
                  <SortableTh sortKey="kickoff" sort={sort} onSort={setSort}>
                    Kickoff
                  </SortableTh>
                  <Th>Opponent</Th>
                  <Th>
                    <span className="sr-only">Competition</span>
                  </Th>
                  <Th>Win / Draw / Loss</Th>
                  <Th numeric title="Over 1.5 Total Goals">
                    O1.5
                  </Th>
                  <Th numeric title="Over 2.5 Total Goals">
                    O2.5
                  </Th>
                  <Th>Picks</Th>
                </tr>
              </THead>
              <TBody>
                {sorted.map((r) => (
                  <TeamRow key={r.id} r={r} onOpen={open} />
                ))}
              </TBody>
            </Table>
          </div>

          {/* phones: cards */}
          <ul className="flex flex-col gap-2 md:hidden">
            {sorted.map((r) => (
              <TeamCard key={r.id} r={r} />
            ))}
          </ul>
        </>
      )}
    </PageContainer>
  )
}

/** Averages and the Match Result Pick split, from this team's side. */
function AggregateStrip({ rows }: { rows: Row[] }) {
  const n = rows.length
  const avgFor = rows.reduce((a, r) => a + r.view.goalsFor, 0) / n
  const avgAgainst = rows.reduce((a, r) => a + r.view.goalsAgainst, 0) / n
  const counts: Record<TeamOutcome, number> = { win: 0, draw: 0, loss: 0 }
  for (const r of rows) counts[r.view.pick]++
  const outcomes: TeamOutcome[] = ['win', 'draw', 'loss']

  return (
    <section
      aria-label="Summary"
      className="mb-4 grid grid-cols-2 gap-px overflow-hidden rounded-xl bg-line ring-1 ring-line sm:grid-cols-3"
    >
      <Stat label="Avg Projected Goals for" value={avgFor.toFixed(2)} />
      <Stat label="Avg Projected Goals against" value={avgAgainst.toFixed(2)} />
      <div className="col-span-2 flex flex-col gap-1 bg-surface px-4 py-3 sm:col-span-1">
        <p className="text-caption text-fg-subtle">Match Result Picks</p>
        <p className="flex flex-wrap gap-x-5 gap-y-1 text-body-sm text-fg-muted tabular-nums">
          {outcomes.map((o) => (
            <span key={o}>
              <span className="text-title font-semibold text-fg">{counts[o]}</span> {OUTCOME_LABEL[o]}
            </span>
          ))}
        </p>
      </div>
    </section>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col justify-between gap-1 bg-surface px-4 py-3">
      <p className="text-caption text-pretty text-fg-subtle">{label}</p>
      <p className="text-title font-semibold tabular-nums">{value}</p>
    </div>
  )
}

function TeamPicks({ r, className = '' }: { r: Row; className?: string }) {
  const v = r.view
  const a = r.total_goals_1_5
  const b = r.total_goals_2_5
  const self = v.isHome ? r.home : r.away
  return (
    <span className={`flex items-center gap-1 ${className}`}>
      <PickChip
        label={OUTCOME_SHORT[v.pick]}
        prob={v[v.pick]}
        title={`Match Result Pick: ${v.pick === 'draw' ? 'draw' : `${v.pick === 'win' ? self : v.opponent} win`}`}
      />
      <PickChip label={totalGoalsPickLabel(a.pick, 1.5)} prob={a[a.pick]} title={`Total Goals 1.5 Pick: ${a.pick}`} />
      <PickChip label={totalGoalsPickLabel(b.pick, 2.5)} prob={b[b.pick]} title={`Total Goals 2.5 Pick: ${b.pick}`} />
    </span>
  )
}

function TeamRow({ r, onOpen }: { r: Row; onOpen: (id: number) => void }) {
  const v = r.view
  return (
    <Tr interactive onClick={() => onOpen(r.id)}>
      <Td className="whitespace-nowrap tabular-nums">
        <Link
          to={paths.prediction(r.id)}
          onClick={(e) => e.stopPropagation()}
          title={formatRelative(r.made_at)}
          className="font-medium text-fg"
        >
          {formatDateTime(r.made_at)}
        </Link>
      </Td>
      <Td className="whitespace-nowrap text-fg-muted tabular-nums">{formatDateTime(r.kickoff)}</Td>
      <Td className="max-w-64">
        <span className="flex min-w-0 items-center gap-2 font-medium">
          <SideTag isHome={v.isHome} />
          <TeamName name={v.opponent} crest />
        </span>
      </Td>
      <Td>
        <CompetitionBadge code={r.competition} name={r.competition_name} />
      </Td>
      <Td className="py-2">
        <MiniResult values={[v.win, v.draw, v.loss]} pick={OUTCOME_TO_SEGMENT[v.pick]} labels={PERSPECTIVE_LABELS} />
      </Td>
      <Td numeric>
        <OverCell over={r.total_goals_1_5.over} picked={r.total_goals_1_5.pick === 'over'} />
      </Td>
      <Td numeric>
        <OverCell over={r.total_goals_2_5.over} picked={r.total_goals_2_5.pick === 'over'} />
      </Td>
      <Td>
        <TeamPicks r={r} />
      </Td>
    </Tr>
  )
}

function TeamCard({ r }: { r: Row }) {
  const v = r.view
  return (
    <li className="relative flex flex-col gap-3 rounded-xl bg-surface p-3 ring-1 ring-line transition-colors duration-150 has-[>a:hover]:bg-hover">
      <Link
        to={paths.prediction(r.id)}
        aria-label={`Open Prediction: ${r.home} v ${r.away}, made ${formatDateTime(r.made_at)}`}
        className="absolute inset-0 rounded-xl"
      />
      <div className="flex items-center justify-between gap-3 text-caption text-fg-subtle tabular-nums">
        <span className="flex min-w-0 items-center gap-2">
          <CompetitionBadge code={r.competition} name={r.competition_name} />
          <span className="truncate">Kickoff {formatDateTime(r.kickoff)}</span>
        </span>
        <span className="shrink-0" title={`Made at ${formatDateTime(r.made_at)}`}>
          Made {formatRelative(r.made_at)}
        </span>
      </div>
      <div className="flex min-w-0 items-center gap-2 text-body font-medium">
        <SideTag isHome={v.isHome} />
        <TeamName name={v.opponent} crest className="relative" />
      </div>
      <MiniResult
        values={[v.win, v.draw, v.loss]}
        pick={OUTCOME_TO_SEGMENT[v.pick]}
        labels={PERSPECTIVE_LABELS}
        className="w-full"
      />
      <TeamPicks r={r} className="flex-wrap" />
    </li>
  )
}
