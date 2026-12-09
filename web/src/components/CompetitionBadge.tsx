import { competitionName, competitionShort } from '../lib/competitions'

interface CompetitionBadgeProps {
  /** Competition code, e.g. "PL", "CL". */
  code: string
  /** Full name; defaults to the known name for the code. */
  name?: string
  /** `badge`: the short code only; `full`: short code + name. */
  variant?: 'badge' | 'full'
  className?: string
}

/** A compact Competition marker: neutral square with the short code, optionally followed by the name. */
export function CompetitionBadge({ code, name, variant = 'badge', className = '' }: CompetitionBadgeProps) {
  const full = competitionName(code, name)
  return (
    <span className={`inline-flex min-w-0 items-center gap-2 ${className}`} title={full}>
      <span className="inline-grid h-5 min-w-7 shrink-0 place-items-center rounded-[5px] bg-surface-raised px-1 text-[0.625rem] font-semibold tracking-wide text-fg-muted ring-1 ring-line ring-inset">
        {competitionShort(code)}
      </span>
      {variant === 'full' && <span className="truncate">{full}</span>}
    </span>
  )
}
