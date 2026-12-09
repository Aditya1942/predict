import type { FlatMarkets, Market, OverUnderPick, ResultPick } from '../api/types'
import { findMatchResult, findTotalGoals, pct, RESULT_SHORT } from '../lib/format'

interface PickChipProps {
  /** Short Pick text, e.g. "H", "O2.5". */
  label: string
  /** Probability of the Pick (0–1); omitted → label only. */
  prob?: number | null
  /** `accent` (default) for our Pick; `neutral` for e.g. a Second Opinion Pick. */
  tone?: 'accent' | 'neutral'
  title?: string
  className?: string
}

/** A small pill showing one Pick and its probability, e.g. [H 47%]. */
export function PickChip({ label, prob, tone = 'accent', title, className = '' }: PickChipProps) {
  const toneCls = tone === 'accent' ? 'bg-accent-soft text-accent-fg' : 'bg-surface-raised text-fg-muted ring-1 ring-line ring-inset'
  return (
    <span
      title={title}
      className={`inline-flex h-6 shrink-0 items-center gap-1 rounded-full px-2 text-caption font-medium whitespace-nowrap tabular-nums ${toneCls} ${className}`}
    >
      <span className="font-semibold">{label}</span>
      {prob !== undefined && prob !== null && <span className="opacity-85">{pct(prob)}</span>}
    </span>
  )
}

/** Chip text for a Match Result Pick: "H" / "D" / "A". */
export const resultPickLabel = (pick: ResultPick) => RESULT_SHORT[pick]
/** Chip text for a Total Goals Pick: "O2.5" / "U1.5". */
export const totalGoalsPickLabel = (pick: OverUnderPick, line: number) => `${pick === 'over' ? 'O' : 'U'}${line}`

/** The three Picks of a Prediction as chips (Match Result, Total Goals 1.5, Total Goals 2.5). */
export function MarketPickChips({ markets, className = '' }: { markets: Market[]; className?: string }) {
  const mr = findMatchResult(markets)
  const tg15 = findTotalGoals(markets, 1.5)
  const tg25 = findTotalGoals(markets, 2.5)
  return (
    <span className={`flex items-center gap-1 ${className}`}>
      {mr && (
        <PickChip
          label={resultPickLabel(mr.pick)}
          prob={mr.probabilities[mr.pick]}
          title={`Match Result Pick: ${mr.pick}`}
        />
      )}
      {tg15 && (
        <PickChip
          label={totalGoalsPickLabel(tg15.pick, 1.5)}
          prob={tg15.probabilities[tg15.pick]}
          title={`Total Goals 1.5 Pick: ${tg15.pick}`}
        />
      )}
      {tg25 && (
        <PickChip
          label={totalGoalsPickLabel(tg25.pick, 2.5)}
          prob={tg25.probabilities[tg25.pick]}
          title={`Total Goals 2.5 Pick: ${tg25.pick}`}
        />
      )}
    </span>
  )
}

/** Same three chips from flat markets: a PredictionSummary or `latest_prediction.markets`. */
export function SummaryPickChips({ summary, className = '' }: { summary: FlatMarkets; className?: string }) {
  const { match_result: mr, total_goals_1_5: a, total_goals_2_5: b } = summary
  return (
    <span className={`flex items-center gap-1 ${className}`}>
      <PickChip label={resultPickLabel(mr.pick)} prob={mr[mr.pick]} />
      <PickChip label={totalGoalsPickLabel(a.pick, 1.5)} prob={a[a.pick]} />
      <PickChip label={totalGoalsPickLabel(b.pick, 2.5)} prob={b[b.pick]} />
    </span>
  )
}
