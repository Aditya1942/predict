import type { OverUnderPick } from '../api/types'
import { pct } from '../lib/format'

interface OverUnderBarProps {
  over: number
  under: number
  /** The Line, e.g. 2.5. */
  line: number
  pick?: OverUnderPick | null
  size?: 'sm' | 'md'
  className?: string
}

/** Two-segment Total Goals bar: Over (start) vs Under (end). The Pick segment is accent. */
export function OverUnderBar({ over, under, line, pick, size = 'md', className = '' }: OverUnderBarProps) {
  const aria = `Over ${line} ${pct(over)}, Under ${line} ${pct(under)}` + (pick ? `. Pick: ${pick} ${line}` : '')
  return (
    <div className={`min-w-0 ${className}`} role="img" aria-label={aria}>
      <div className={`flex w-full gap-0.5 ${size === 'sm' ? 'h-1.5' : 'h-2.5'}`}>
        <div
          className={`min-w-1 rounded-s-full ${pick === 'over' ? 'bg-accent' : 'bg-seg-1'}`}
          style={{ flexGrow: Math.max(over, 0.001), flexBasis: 0 }}
        />
        <div
          className={`min-w-1 rounded-e-full ${pick === 'under' ? 'bg-accent' : 'bg-seg-3'}`}
          style={{ flexGrow: Math.max(under, 0.001), flexBasis: 0 }}
        />
      </div>
      {size === 'md' && (
        <div className="mt-2 flex justify-between gap-3 text-body-sm tabular-nums">
          <span className={pick === 'over' ? 'text-fg' : 'text-fg-muted'}>
            Over {line} <span className={pick === 'over' ? 'font-semibold text-accent-fg' : 'font-medium'}>{pct(over)}</span>
          </span>
          <span className={`text-end ${pick === 'under' ? 'text-fg' : 'text-fg-muted'}`}>
            Under {line}{' '}
            <span className={pick === 'under' ? 'font-semibold text-accent-fg' : 'font-medium'}>{pct(under)}</span>
          </span>
        </div>
      )}
    </div>
  )
}
