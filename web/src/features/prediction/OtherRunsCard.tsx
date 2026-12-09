import { Link } from 'react-router'
import { useTeamPredictions } from '../../api/queries'
import type { Prediction, PredictionSummary, ResultPick } from '../../api/types'
import { ProbBar } from '../../components/ProbBar'
import { SummaryPickChips } from '../../components/PickChip'
import { Skeleton } from '../../components/Skeleton'
import { formatDateTime, pct } from '../../lib/format'
import { paths } from '../../lib/paths'
import { Card } from './Card'
import { formatPp } from './util'

const ORDER: ResultPick[] = ['home', 'draw', 'away']

/** Every Prediction of the same Match (same teams and kickoff), oldest first, with how the % moved between runs. */
export function OtherRunsCard({ doc, index, className }: { doc: Prediction; index: number; className?: string }) {
  const { home, away, kickoff } = doc.match
  const q = useTeamPredictions(home)
  const kickoffMs = new Date(kickoff).getTime()
  const runs = (q.data ?? [])
    .filter((s) => s.home === home && s.away === away && new Date(s.kickoff).getTime() === kickoffMs)
    .sort((a, b) => a.made_at.localeCompare(b.made_at))

  const count = runs.length
  return (
    <Card className={className}
      title="Other runs"
      index={index}
      aside={count > 0 && <span className="tabular-nums">{count} {count === 1 ? 'run' : 'runs'} of this Match</span>}
    >
      {q.isPending ? (
        <div className="flex flex-col gap-3" aria-busy="true" aria-label="Loading other runs">
          <Skeleton className="h-14" />
          <Skeleton className="h-14 w-11/12" />
        </div>
      ) : q.isError ? (
        <p className="text-body-sm text-fg-muted">Couldn’t load the other runs.</p>
      ) : count <= 1 ? (
        <p className="text-body-sm text-fg-muted">This is the only run for this Match so far.</p>
      ) : (
        <>
          <Movement first={runs[0]!} last={runs[count - 1]!} home={home} away={away} />
          <ol className="relative mt-4">
            {runs.map((run, i) => (
              <RunItem
                key={run.id}
                run={run}
                prev={runs[i - 1]}
                current={run.id === doc.id}
                last={i === count - 1}
                home={home}
                away={away}
              />
            ))}
          </ol>
        </>
      )}
    </Card>
  )
}

/** First → latest for each Match Result answer. */
function Movement({ first, last, home, away }: { first: PredictionSummary; last: PredictionSummary; home: string; away: string }) {
  const names = { home, draw: 'Draw', away }
  return (
    <dl className="grid grid-cols-3 gap-2">
      {ORDER.map((k) => {
        const a = first.match_result[k]
        const b = last.match_result[k]
        return (
          <div key={k} className="min-w-0 rounded-xl bg-surface-raised px-3 py-2.5 ring-1 ring-line ring-inset">
            <dt className="truncate text-caption text-fg-subtle" title={names[k]}>
              {names[k]}
            </dt>
            <dd className="mt-0.5 tabular-nums">
              <span className="text-body-sm text-fg-subtle">{pct(a)} → </span>
              <span className="text-body font-semibold text-fg">{pct(b)}</span>
              <span className="block text-caption font-medium text-fg-muted">{formatPp(b - a)}</span>
            </dd>
          </div>
        )
      })}
    </dl>
  )
}

function RunItem({
  run,
  prev,
  current,
  last,
  home,
  away,
}: {
  run: PredictionSummary
  prev: PredictionSummary | undefined
  current: boolean
  last: boolean
  home: string
  away: string
}) {
  const mr = run.match_result
  const pick = mr.pick
  const delta = prev ? mr[pick] - prev.match_result[pick] : null
  const pickName = pick === 'draw' ? 'Draw' : pick === 'home' ? home : away
  const body = (
    <>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <p className="text-body-sm tabular-nums">
          <span className={current ? 'font-semibold text-fg' : 'font-medium text-fg-muted'}>{formatDateTime(run.made_at)}</span>
          <span className="ms-2 text-caption text-fg-subtle">#{run.id}</span>
          {current && (
            <span className="ms-2 inline-flex h-5 items-center rounded-full bg-accent-soft px-2 text-caption font-medium text-accent-fg">
              Viewing
            </span>
          )}
        </p>
        <SummaryPickChips summary={run} className="flex-wrap" />
      </div>
      <ProbBar home={mr.home} draw={mr.draw} away={mr.away} pick={pick} size="sm" className="mt-2.5" />
      <p className="mt-1.5 text-caption text-fg-subtle tabular-nums">
        <span className="truncate">{pickName}</span> {pct(mr[pick])}
        {delta !== null && <span className="ms-1.5 font-medium text-fg-muted">{formatPp(delta)} vs previous</span>}
        {run.warnings_count > 0 && (
          <span className="ms-1.5">
            · {run.warnings_count} {run.warnings_count === 1 ? 'warning' : 'warnings'}
          </span>
        )}
      </p>
    </>
  )
  return (
    <li className="relative ps-6 pb-4 last:pb-0">
      {/* rail */}
      {!last && <span className="absolute start-[5px] top-4 bottom-0 w-px bg-line" aria-hidden="true" />}
      <span
        className={`absolute start-0 top-1.5 size-[11px] rounded-full ${current ? 'bg-accent' : 'bg-surface ring-2 ring-line-strong ring-inset'}`}
        aria-hidden="true"
      />
      {current ? (
        <div aria-current="page" className="-mx-2 -my-1.5 rounded-xl px-2 py-1.5">
          {body}
        </div>
      ) : (
        <Link
          to={paths.prediction(run.id)}
          className="pressable -mx-2 -my-1.5 block rounded-xl px-2 py-1.5 hover:bg-hover"
          aria-label={`Open Prediction #${run.id}, made ${formatDateTime(run.made_at)}`}
        >
          {body}
        </Link>
      )}
    </li>
  )
}
