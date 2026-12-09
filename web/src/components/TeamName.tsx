import { Link } from 'react-router'
import { initials, nameHue } from '../lib/format'
import { paths } from '../lib/paths'

interface TeamNameProps {
  /** Canonical team name. `null` = placeholder team (shown muted, not linked). */
  name: string | null
  /** Shown when `name` is null, e.g. the feed's "Winner Group A". */
  fallback?: string
  /** Show a crest disc with initials before the name. */
  crest?: boolean
  className?: string
}

/** A team name that links to its Team History (/teams/:name). Use for every team name in the app. */
export function TeamName({ name, fallback, crest = false, className = '' }: TeamNameProps) {
  if (!name) {
    return (
      <span className={`flex min-w-0 items-center gap-2 text-fg-subtle italic ${className}`} title={fallback}>
        {crest && <span className="size-5 shrink-0 rounded-full border border-dashed border-line-strong" />}
        <span className="truncate">{fallback ?? 'To be decided'}</span>
      </span>
    )
  }
  return (
    <Link
      to={paths.team(name)}
      className={`group/team flex w-fit max-w-full min-w-0 items-center gap-2 ${className}`}
      title={name}
      onClick={(e) => e.stopPropagation()}
    >
      {crest && <Crest name={name} size="sm" />}
      <span className="truncate decoration-fg-subtle underline-offset-[3px] group-hover/team:underline">{name}</span>
    </Link>
  )
}

/** Colored disc with the team's initials (no real crests). */
export function Crest({ name, size = 'sm' }: { name: string; size?: 'sm' | 'lg' }) {
  const hue = nameHue(name)
  const cls = size === 'lg' ? 'size-14 text-body font-semibold' : 'size-5 text-[0.5625rem] font-semibold'
  return (
    <span
      aria-hidden="true"
      className={`grid shrink-0 place-items-center rounded-full tracking-tight ${cls}`}
      style={{ background: `oklch(0.42 0.09 ${hue})`, color: `oklch(0.97 0.02 ${hue})` }}
    >
      {initials(name)}
    </span>
  )
}
