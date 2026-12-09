import { useEffect, useMemo } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { useCompetitions, usePredictions } from '../api/queries'
import type { PredictionSummary } from '../api/types'
import { Button, buttonClass } from '../components/Button'
import { CompetitionBadge } from '../components/CompetitionBadge'
import { EmptyState } from '../components/EmptyState'
import { Alert, ChevronDown } from '../components/Icons'
import { PageContainer, PageHeader } from '../components/Page'
import { SummaryPickChips } from '../components/PickChip'
import { Skeleton } from '../components/Skeleton'
import { TBody, THead, Table, Td, Th, Tr } from '../components/Table'
import { TeamName } from '../components/TeamName'
import { MiniResult, OverCell, Pagination, ServerSortTh } from '../features/history/parts'
import { distinctTeams } from '../features/history/perspective'
import { TeamCombobox } from '../features/history/TeamCombobox'
import { competitionName, competitionRank } from '../lib/competitions'
import { formatDateTime, formatRelative } from '../lib/format'
import { paths } from '../lib/paths'

type SortKey = 'made_at' | 'kickoff'
const PAGE_SIZE = 25
const RESULT_LABELS: [string, string, string] = ['Home', 'Draw', 'Away']

/** Prediction History (/history): every Prediction, filterable by Competition and team. URL: ?c=CODE&team=NAME&sort=kickoff&page=N */
export function HistoryPage() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const competition = params.get('c')
  const team = params.get('team')
  const sort: SortKey = params.get('sort') === 'kickoff' ? 'kickoff' : 'made_at'
  const page = Math.max(1, Number.parseInt(params.get('page') ?? '1', 10) || 1)

  const update = (patch: Record<string, string | null>) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        for (const [k, v] of Object.entries(patch)) {
          if (v === null) next.delete(k)
          else next.set(k, v)
        }
        if (!('page' in patch)) next.delete('page') // a new filter or sort starts at page 1
        return next
      },
      { replace: true },
    )

  const listQ = usePredictions({
    competition: competition ?? undefined,
    team: team ?? undefined,
    sort,
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  })
  // Team search options: every team in the most recent 500 Predictions.
  const allQ = usePredictions({ limit: 500 })
  const competitionsQ = useCompetitions()

  const teams = useMemo(() => distinctTeams(allQ.data?.items ?? []), [allQ.data])
  const competitions = useMemo(
    () => [...(competitionsQ.data ?? [])].sort((a, b) => competitionRank(a.code) - competitionRank(b.code)),
    [competitionsQ.data],
  )

  const total = listQ.data?.total ?? 0
  const items = listQ.data?.items ?? []
  const filtered = competition !== null || team !== null

  // Past the last page (e.g. after a filter change elsewhere): go back to the last one.
  useEffect(() => {
    if (listQ.data && items.length === 0 && total > 0 && page > 1) {
      update({ page: String(Math.ceil(total / PAGE_SIZE)) })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [listQ.data, page])

  const open = (id: number) => navigate(paths.prediction(id))

  return (
    <PageContainer>
      <PageHeader
        title="Prediction History"
        actions={
          listQ.data && total > 0 && (
            <p className="text-body-sm text-fg-muted tabular-nums">
              {total} {total === 1 ? 'Prediction' : 'Predictions'}
              {filtered ? ' match' : ''}
            </p>
          )
        }
      />

      {/* filter bar */}
      <div role="search" aria-label="Filter Predictions" className="mb-4 flex flex-wrap items-center gap-2">
        <CompetitionSelect
          value={competition}
          options={competitions}
          onChange={(c) => update({ c })}
          className="w-full min-[480px]:w-52"
        />
        <TeamCombobox
          teams={teams}
          value={team}
          loading={allQ.isPending}
          onChange={(t) => update({ team: t })}
          className="w-full min-[480px]:w-64"
        />
        {/* the table headers sort on wide screens; phones get this control */}
        <SortToggle value={sort} onChange={(s) => update({ sort: s === 'made_at' ? null : s })} className="md:hidden" />
        {/* the empty state carries its own Clear filters */}
        {filtered && !(listQ.data && items.length === 0) && (
          <Button variant="ghost" size="sm" onClick={() => update({ c: null, team: null })} className="ms-auto">
            Clear filters
          </Button>
        )}
      </div>

      {listQ.isPending ? (
        <LoadingList />
      ) : listQ.isError ? (
        <div className="rounded-xl bg-surface ring-1 ring-line">
          <EmptyState
            icon={<Alert />}
            title="Couldn’t load Prediction History"
            action={
              <Button size="sm" onClick={() => void listQ.refetch()}>
                Try again
              </Button>
            }
          >
            {listQ.error.message}
          </EmptyState>
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl bg-surface ring-1 ring-line">
          {filtered ? (
            <EmptyState
              title="No Predictions match these filters"
              action={
                <Button size="sm" onClick={() => update({ c: null, team: null })}>
                  Clear filters
                </Button>
              }
            >
              {team ? `${team} has no Predictions` : 'No Predictions'}
              {competition ? ` in ${competitionName(competition)}` : ''} yet.
            </EmptyState>
          ) : (
            <EmptyState
              title="No Predictions yet"
              action={
                <Link to={paths.matches()} className={buttonClass('secondary', 'sm')}>
                  Go to Matches
                </Link>
              }
            >
              Run Predict on a Match and it will be kept here.
            </EmptyState>
          )}
        </div>
      ) : (
        <div
          className={`transition-opacity duration-150 ${listQ.isPlaceholderData ? 'opacity-60' : ''}`}
          aria-busy={listQ.isPlaceholderData}
        >
          {/* wide: table */}
          <div className="hidden md:block">
            <Table>
              <caption className="sr-only">Prediction History, newest first by {sort === 'kickoff' ? 'kickoff' : 'made at'}</caption>
              <THead>
                <tr>
                  <ServerSortTh sortKey="made_at" current={sort} onSort={(s) => update({ sort: s === 'made_at' ? null : s })}>
                    Made at
                  </ServerSortTh>
                  <ServerSortTh sortKey="kickoff" current={sort} onSort={(s) => update({ sort: s === 'made_at' ? null : s })}>
                    Kickoff
                  </ServerSortTh>
                  <Th>Match</Th>
                  <Th>
                    <span className="sr-only">Competition</span>
                  </Th>
                  <Th>Match Result</Th>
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
                {items.map((s) => (
                  <HistoryRow key={s.id} s={s} onOpen={open} />
                ))}
              </TBody>
            </Table>
          </div>

          {/* phones: cards */}
          <ul className="flex flex-col gap-2 md:hidden">
            {items.map((s) => (
              <HistoryCard key={s.id} s={s} />
            ))}
          </ul>

          <Pagination page={page} pageSize={PAGE_SIZE} total={total} onPage={(p) => update({ page: String(p) })} />
        </div>
      )}
    </PageContainer>
  )
}

function HistoryRow({ s, onOpen }: { s: PredictionSummary; onOpen: (id: number) => void }) {
  const mr = s.match_result
  return (
    <Tr interactive onClick={() => onOpen(s.id)}>
      <Td className="whitespace-nowrap tabular-nums">
        <Link
          to={paths.prediction(s.id)}
          onClick={(e) => e.stopPropagation()}
          title={formatRelative(s.made_at)}
          className="font-medium text-fg"
        >
          {formatDateTime(s.made_at)}
        </Link>
      </Td>
      <Td className="whitespace-nowrap text-fg-muted tabular-nums">{formatDateTime(s.kickoff)}</Td>
      <Td className="max-w-64 py-2">
        <div className="flex min-w-0 flex-col gap-1 font-medium">
          <TeamName name={s.home} crest />
          <TeamName name={s.away} crest />
        </div>
      </Td>
      <Td>
        <CompetitionBadge code={s.competition} name={s.competition_name} />
      </Td>
      <Td className="py-2">
        <MiniResult values={[mr.home, mr.draw, mr.away]} pick={mr.pick} labels={RESULT_LABELS} />
      </Td>
      <Td numeric>
        <OverCell over={s.total_goals_1_5.over} picked={s.total_goals_1_5.pick === 'over'} />
      </Td>
      <Td numeric>
        <OverCell over={s.total_goals_2_5.over} picked={s.total_goals_2_5.pick === 'over'} />
      </Td>
      <Td>
        <SummaryPickChips summary={s} />
      </Td>
    </Tr>
  )
}

function HistoryCard({ s }: { s: PredictionSummary }) {
  const mr = s.match_result
  return (
    <li className="relative flex flex-col gap-3 rounded-xl bg-surface p-3 ring-1 ring-line transition-colors duration-150 has-[>a:hover]:bg-hover">
      <Link
        to={paths.prediction(s.id)}
        aria-label={`Open Prediction: ${s.home} v ${s.away}, made ${formatDateTime(s.made_at)}`}
        className="absolute inset-0 rounded-xl"
      />
      <div className="flex items-center justify-between gap-3 text-caption text-fg-subtle tabular-nums">
        <span className="flex min-w-0 items-center gap-2">
          <CompetitionBadge code={s.competition} name={s.competition_name} />
          <span className="truncate">Kickoff {formatDateTime(s.kickoff)}</span>
        </span>
        <span className="shrink-0" title={`Made at ${formatDateTime(s.made_at)}`}>
          Made {formatRelative(s.made_at)}
        </span>
      </div>
      <div className="flex min-w-0 flex-col gap-1.5 text-body font-medium">
        <TeamName name={s.home} crest className="relative" />
        <TeamName name={s.away} crest className="relative" />
      </div>
      <MiniResult values={[mr.home, mr.draw, mr.away]} pick={mr.pick} labels={RESULT_LABELS} className="w-full" />
      <SummaryPickChips summary={s} className="flex-wrap" />
    </li>
  )
}

function CompetitionSelect({
  value,
  options,
  onChange,
  className = '',
}: {
  value: string | null
  options: { code: string; name: string }[]
  onChange: (code: string | null) => void
  className?: string
}) {
  return (
    <div className={`relative ${className}`}>
      <label htmlFor="history-competition" className="sr-only">
        Competition
      </label>
      <select
        id="history-competition"
        value={value ?? ''}
        onChange={(e) => onChange(e.target.value || null)}
        className="h-9 w-full cursor-pointer appearance-none rounded-[10px] bg-surface ps-3 pe-9 text-base text-fg ring-1 ring-line transition-shadow duration-150 ring-inset hover:ring-line-strong focus-visible:outline-2 focus-visible:outline-offset-0 sm:text-body"
      >
        <option value="">All Competitions</option>
        {options.map((c) => (
          <option key={c.code} value={c.code}>
            {c.name}
          </option>
        ))}
      </select>
      <ChevronDown className="pointer-events-none absolute end-3 top-1/2 size-3.5 -translate-y-1/2 text-fg-subtle" />
    </div>
  )
}

function SortToggle({
  value,
  onChange,
  className = '',
}: {
  value: SortKey
  onChange: (s: SortKey) => void
  className?: string
}) {
  const opts: [SortKey, string][] = [
    ['made_at', 'Made at'],
    ['kickoff', 'Kickoff'],
  ]
  return (
    <div role="group" aria-label="Sort newest first by" className={`flex h-9 rounded-[10px] bg-surface p-0.5 ring-1 ring-line ring-inset ${className}`}>
      {opts.map(([key, label]) => (
        <button
          key={key}
          type="button"
          aria-pressed={value === key}
          onClick={() => onChange(key)}
          className={`pressable rounded-lg px-3 text-body-sm font-medium ${value === key ? 'bg-surface-raised text-fg shadow-[0_0_0_1px_var(--line)]' : 'text-fg-muted hover:text-fg'}`}
        >
          {label}
        </button>
      ))}
    </div>
  )
}

function LoadingList() {
  return (
    <div aria-busy="true" aria-label="Loading Predictions">
      <div className="hidden overflow-hidden rounded-xl bg-surface ring-1 ring-line md:block">
        <div className="h-9 border-b border-line" />
        {Array.from({ length: 6 }, (_, i) => (
          <div key={i} className="flex h-15 items-center gap-6 border-b border-line px-3 last:border-0">
            <Skeleton className="h-3.5 w-24" />
            <Skeleton className="h-3.5 w-24" />
            <Skeleton className="h-3.5 w-40" />
            <Skeleton className="h-3.5 w-8" />
            <Skeleton className="h-3.5 w-32" />
            <Skeleton className="ms-auto h-6 w-48 rounded-full" />
          </div>
        ))}
      </div>
      <div className="flex flex-col gap-2 md:hidden">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-44 rounded-xl" />
        ))}
      </div>
    </div>
  )
}
