import type { ResultPick } from '../api/types'
import { pct } from '../lib/format'

interface ProbBarProps {
  home: number
  draw: number
  away: number
  /** Highlighted in the accent color. Omit for an un-picked comparison bar. */
  pick?: ResultPick | null
  /** `sm`: thin bar, no labels (tables, rows). `md`: thicker bar with labels below. */
  size?: 'sm' | 'md'
  /** Override label text (e.g. team names); defaults to Home / Draw / Away. */
  labels?: Partial<Record<ResultPick, string>>
  className?: string
}

const ORDER: ResultPick[] = ['home', 'draw', 'away']
const SEG = { home: 'bg-seg-1', draw: 'bg-seg-2', away: 'bg-seg-3' } as const
const DEFAULT_LABELS: Record<ResultPick, string> = { home: 'Home', draw: 'Draw', away: 'Away' }

/** Segmented Match Result bar (H / D / A). The Pick segment is accent; the others are neutral. */
export function ProbBar({ home, draw, away, pick, size = 'md', labels, className = '' }: ProbBarProps) {
  const values = { home, draw, away }
  const names = { ...DEFAULT_LABELS, ...labels }
  const aria = ORDER.map((k) => `${names[k]} ${pct(values[k])}`).join(', ') + (pick ? `. Pick: ${names[pick]}` : '')
  return (
    <div className={`min-w-0 ${className}`} role="img" aria-label={aria}>
      <div className={`flex w-full gap-0.5 ${size === 'sm' ? 'h-1.5' : 'h-2.5'}`}>
        {ORDER.map((k, i) => (
          <div
            key={k}
            className={`min-w-1 ${pick === k ? 'bg-accent' : SEG[k]} ${i === 0 ? 'rounded-s-full' : ''} ${i === 2 ? 'rounded-e-full' : ''}`}
            style={{ flexGrow: Math.max(values[k], 0.001), flexBasis: 0 }}
          />
        ))}
      </div>
      {size === 'md' && (
        <div className="mt-2 grid grid-cols-3 gap-2 text-body-sm tabular-nums">
          {ORDER.map((k, i) => (
            // one line per answer: a long team name truncates, the % never wraps
            <div
              key={k}
              className={`flex min-w-0 items-baseline gap-1 ${i === 1 ? 'justify-center' : i === 2 ? 'justify-end' : ''} ${pick === k ? 'text-fg' : 'text-fg-muted'}`}
            >
              <span className="min-w-0 truncate" title={names[k]}>
                {names[k]}
              </span>
              <span className={`shrink-0 ${pick === k ? 'font-semibold text-accent-fg' : 'font-medium'}`}>{pct(values[k])}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
