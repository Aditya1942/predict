import type { PaperStrategy } from '../../api/types'
import { Check } from '../../components/Icons'
import { DASH } from './format'
import { strategyChips } from './labels'

/** H1–H10, or “Lead” when the account is not a Headline Strategy. */
export function HeadlineBadge({ name }: { name: string | null }) {
  if (!name) {
    return (
      <span title="Not a Headline Strategy. Its results are leads, not evidence." className="text-caption font-medium text-fg-subtle">
        Lead
      </span>
    )
  }
  return (
    <span
      title={`Headline ${name}`}
      className="inline-grid h-6 min-w-8 shrink-0 place-items-center rounded-md bg-accent-soft px-1.5 text-caption font-semibold tracking-wide text-accent-fg tabular-nums"
    >
      {name}
    </span>
  )
}

/**
 * Month-1 pass mark: at least 100 settled, ROI above 0, mean CLV above 0.
 * Only Headline Strategies are scored. `labelled` adds screen-reader text for the table cell.
 */
export function PassMark({ passes, headline, labelled = true }: { passes: boolean; headline: string | null; labelled?: boolean }) {
  if (!headline) {
    return <span className="text-fg-subtle">{DASH}</span>
  }
  const title = passes
    ? 'Passes month 1: at least 100 settled, ROI above 0, and mean CLV above 0'
    : 'Not at the pass mark yet'
  return (
    <span className="inline-flex items-center justify-center" title={title}>
      {passes ? (
        <Check className="size-4 text-accent-fg" />
      ) : (
        <span aria-hidden="true" className="inline-block size-3.5 rounded-full ring-1 ring-line-strong ring-inset" />
      )}
      {labelled && <span className="sr-only">{passes ? 'Passes month 1' : 'Not yet'}</span>}
    </span>
  )
}

const chipCls =
  'inline-flex h-6 max-w-full shrink-0 items-center rounded-full bg-surface-raised px-2 text-caption font-medium whitespace-nowrap text-fg ring-1 ring-line ring-inset'

/** Strategy dimensions as quiet tags. Compact is the leaderboard (markets, selection, Time Point, Stake). */
export function StrategyChips({ strategy, compact = false }: { strategy: PaperStrategy | null; compact?: boolean }) {
  if (!strategy) return <span className="text-fg-subtle">{DASH}</span>
  const chips = strategyChips(strategy, compact)
  return (
    <span className="flex min-w-0 flex-wrap items-center gap-1">
      {chips.map((c) => (
        <span key={c.title} title={c.title} className={chipCls}>
          {c.label}
        </span>
      ))}
    </span>
  )
}

type Tone = 'signed' | 'bankroll' | 'drawdown' | 'plain'

/**
 * A number that can be missing.
 * Signed metrics (profit, ROI, CLV) use the accent for a gain and danger for a loss.
 * Bankroll is coloured against its start, so ₹10,000 at the start of the experiment stays neutral.
 */
export function Signed({
  value,
  format,
  tone = 'signed',
  start,
}: {
  value: number | null | undefined
  format: (n: number) => string
  tone?: Tone
  start?: number
}) {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return <span className="text-fg-subtle">{DASH}</span>
  }
  let cls = 'text-fg'
  if (tone === 'signed') cls = value > 0 ? 'text-accent-fg' : value < 0 ? 'text-danger' : 'text-fg-muted'
  else if (tone === 'bankroll' && start !== undefined) cls = value > start ? 'text-accent-fg' : value < start ? 'text-danger' : 'text-fg'
  else if (tone === 'drawdown') cls = value > 0 ? 'text-danger' : 'text-fg-muted'
  return <span className={`tabular-nums ${cls}`}>{format(value)}</span>
}
