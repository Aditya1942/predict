import type {
  Prediction,
  ResultPick,
  SecondOpinionMatchResult,
  SecondOpinionTotalGoals,
  TotalGoalsMarket,
} from '../../api/types'
import { ArrowDown, ArrowUp, Check, X } from '../../components/Icons'
import { OverUnderBar } from '../../components/OverUnderBar'
import { ProbBar } from '../../components/ProbBar'
import { findMatchResult, findTotalGoals, pct } from '../../lib/format'
import { Card, Eyebrow } from './Card'
import { formatPp, num, resultLabel } from './util'

const ORDER: ResultPick[] = ['home', 'draw', 'away']
/** Differences larger than this (10 pp) between our Match Result and the Second Opinion are called out. */
const DELTA_CALLOUT = 0.1

function secondOpinionResult(doc: Prediction) {
  if (doc.second_opinion.status !== 'ok') return undefined
  return doc.second_opinion.markets.find((m): m is SecondOpinionMatchResult => m.market === 'match_result')
}

function secondOpinionTotal(doc: Prediction, line: number) {
  if (doc.second_opinion.status !== 'ok') return undefined
  return doc.second_opinion.markets.find(
    (m): m is SecondOpinionTotalGoals => m.market === 'total_goals' && m.line === line,
  )
}

/** Match Result: our bar with the Pick, the Second Opinion bar beneath, and >10 pp differences called out. */
export function MatchResultCard({ doc, index, className }: { doc: Prediction; index: number; className?: string }) {
  const mr = findMatchResult(doc.markets)
  const { home, away } = doc.match
  if (!mr) return null
  const so = secondOpinionResult(doc)
  const skipped = doc.second_opinion.status === 'skipped'
  const labels = { home, draw: 'Draw', away }
  const deltas = so
    ? ORDER.map((k) => ({ k, ours: mr.probabilities[k], theirs: so.probabilities[k] })).filter(
        (d) => Math.abs(d.ours - d.theirs) > DELTA_CALLOUT,
      )
    : []

  return (
    <Card className={className} title="Match Result" index={index}>
      <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-1">
        <div className="min-w-0">
          <Eyebrow>Pick</Eyebrow>
          <p className="mt-0.5 truncate text-title font-semibold tracking-tight">
            {mr.pick === 'draw' ? 'Draw' : `${resultLabel(mr.pick, home, away)} win`}
          </p>
        </div>
        <p className="text-[2rem] leading-none font-semibold tracking-tight text-accent-fg tabular-nums">
          {pct(mr.probabilities[mr.pick])}
        </p>
      </div>

      <div className="mt-5">
        <ProbBar {...mr.probabilities} pick={mr.pick} labels={labels} />
      </div>

      <div className="mt-6 border-t border-line pt-4">
        <div className="mb-2.5 flex items-baseline justify-between gap-3">
          <Eyebrow>Second Opinion</Eyebrow>
          <span className="text-caption text-fg-subtle">API-Football</span>
        </div>
        {so ? (
          <ProbBar {...so.probabilities} labels={labels} />
        ) : (
          <p className="text-body-sm text-fg-muted">
            {skipped ? 'Skipped for this Prediction.' : 'No Match Result from the Second Opinion.'}
          </p>
        )}

        {deltas.length > 0 && (
          <ul className="mt-4 flex flex-col gap-1.5" aria-label="Differences over 10 percentage points">
            {deltas.map(({ k, ours, theirs }) => {
              const higher = ours > theirs
              const Arrow = higher ? ArrowUp : ArrowDown
              return (
                <li
                  key={k}
                  className="flex items-start gap-2 rounded-lg bg-surface-raised px-3 py-2 text-body-sm ring-1 ring-line ring-inset"
                >
                  <Arrow className="mt-0.5 size-3.5 shrink-0 text-fg-muted" />
                  <span className="flex min-w-0 flex-1 flex-wrap gap-x-2">
                    <span className="min-w-0 truncate font-medium text-fg">{k === 'draw' ? 'Draw' : `${labels[k]} win`}</span>
                    <span className="text-fg-muted tabular-nums">
                      ours {pct(ours)} · Second Opinion {pct(theirs)}
                    </span>
                  </span>
                  <span className="shrink-0 font-semibold text-fg tabular-nums">{formatPp(ours - theirs)}</span>
                </li>
              )
            })}
          </ul>
        )}

        {doc.second_opinion.advice && (
          <p className="mt-4 text-body-sm text-pretty text-fg-muted">
            <span className="text-fg-subtle">Advice: </span>“{doc.second_opinion.advice}”
          </p>
        )}
      </div>
    </Card>
  )
}

/** Total Goals at both Lines, each with its Pick and the Second Opinion's Pick. */
export function TotalGoalsCard({ doc, index, className }: { doc: Prediction; index: number; className?: string }) {
  const lines = [1.5, 2.5]
    .map((line) => findTotalGoals(doc.markets, line))
    .filter((m): m is TotalGoalsMarket => !!m)
  const total = doc.projected_goals.final.home + doc.projected_goals.final.away
  return (
    <Card className={className}
      title="Total Goals"
      index={index}
      aside={<span className="tabular-nums">Projected total {num(total)}</span>}
    >
      <div className="flex flex-col gap-6">
        {lines.map((m) => (
          <TotalGoalsLine key={m.line} market={m} so={secondOpinionTotal(doc, m.line)} skipped={doc.second_opinion.status === 'skipped'} />
        ))}
      </div>
    </Card>
  )
}

function TotalGoalsLine({
  market,
  so,
  skipped,
}: {
  market: TotalGoalsMarket
  so: SecondOpinionTotalGoals | undefined
  skipped: boolean
}) {
  const { line, pick, probabilities } = market
  const soPick = so?.pick ?? null
  const agrees = soPick !== null && soPick === pick
  return (
    <div>
      <div className="mb-2.5 flex items-baseline justify-between gap-3">
        <p className="text-body-sm font-medium text-fg-muted">
          Line <span className="tabular-nums">{line}</span>
        </p>
        <p className="text-body font-semibold tabular-nums">
          <span className="text-fg">{pick === 'over' ? 'Over' : 'Under'} {line}</span>{' '}
          <span className="text-accent-fg">{pct(probabilities[pick])}</span>
        </p>
      </div>
      <OverUnderBar over={probabilities.over} under={probabilities.under} line={line} pick={pick} />
      <p className="mt-2.5 flex items-center gap-1.5 text-caption text-fg-subtle">
        <span>Second Opinion:</span>
        {skipped ? (
          <span>skipped</span>
        ) : soPick === null ? (
          <span>no Pick</span>
        ) : (
          <>
            <span className="font-medium text-fg-muted">
              {soPick === 'over' ? 'Over' : 'Under'} {line}
            </span>
            <span className="inline-flex items-center gap-0.5 text-fg-muted">
              {agrees ? <Check className="size-3.5" /> : <X className="size-3.5" />}
              {agrees ? 'agrees' : 'differs'}
            </span>
          </>
        )}
      </p>
    </div>
  )
}
