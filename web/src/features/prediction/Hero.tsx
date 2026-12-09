import type { CSSProperties } from 'react'
import type { Prediction } from '../../api/types'
import { CompetitionBadge } from '../../components/CompetitionBadge'
import { MarketPickChips } from '../../components/PickChip'
import { Crest, TeamName } from '../../components/TeamName'
import { formatDate, formatDateTime, formatRelative, formatTime } from '../../lib/format'
import { competitionCode, formatSpan, useNow } from './util'

/** Teams, Competition, kickoff countdown (or in-play score), made-at and the three Picks. */
export function Hero({ doc }: { doc: Prediction }) {
  const now = useNow()
  const { match } = doc
  const kickoffMs = new Date(match.kickoff).getTime()
  const madeMs = new Date(doc.made_at).getTime()
  const toKickoff = kickoffMs - now
  const inPlay = match.status === 'in_play'
  const lead = kickoffMs - madeMs
  const kickoffText = toKickoff > 0 ? `Kicks off in ${formatSpan(toKickoff)}` : `Kicked off ${formatRelative(match.kickoff, now)}`

  return (
    <section
      aria-label="Match"
      className="pv-enter relative overflow-hidden rounded-2xl bg-surface p-4 ring-1 ring-line sm:p-6"
      style={{ '--pv-rise': '10px' } as CSSProperties}
    >
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2 text-body-sm text-fg-muted">
        <CompetitionBadge code={competitionCode(match.competition)} name={match.competition_name} variant="full" />
        <span className="tabular-nums">Prediction #{doc.id ?? '–'}</span>
      </div>

      <div className="mt-5 grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-start gap-3 sm:gap-6">
        <Side name={match.home} role="Home" />

        <div className="flex min-w-[5.5rem] flex-col items-center pt-2 text-center sm:min-w-[6.5rem] sm:pt-1">
          {inPlay ? (
            <>
              <span className="inline-flex items-center gap-1.5 text-caption font-semibold tracking-[0.05em] text-live uppercase">
                <span className="size-1.5 rounded-full bg-live" aria-hidden="true" />
                In play{match.minute !== null && <span className="tabular-nums">· {match.minute}′</span>}
              </span>
              <span className="mt-1 text-[2rem] leading-none font-semibold tracking-tight tabular-nums sm:text-[2.5rem]">
                {match.score ? `${match.score.home}–${match.score.away}` : '–'}
              </span>
            </>
          ) : (
            <>
              <span className="text-[1.75rem] leading-none font-semibold tracking-tight tabular-nums sm:text-[2.25rem]">
                {formatTime(match.kickoff)}
              </span>
              <span className="mt-1.5 text-body-sm text-fg-muted">{formatDate(match.kickoff)}</span>
              <KickoffChip text={kickoffText} className="mt-2 hidden sm:inline-flex" />
            </>
          )}
        </div>

        <Side name={match.away} role="Away" />
      </div>
      {!inPlay && (
        <div className="mt-4 flex justify-center sm:hidden">
          <KickoffChip text={kickoffText} className="inline-flex" />
        </div>
      )}

      <div className="mt-6 flex flex-col items-center gap-3 border-t border-line pt-4 sm:flex-row sm:justify-between">
        <MarketPickChips markets={doc.markets} className="flex-wrap justify-center" />
        <p className="text-center text-caption text-fg-subtle tabular-nums sm:text-end">
          Made <time dateTime={doc.made_at}>{formatDateTime(doc.made_at)}</time>
          {' · '}
          {lead > 0 ? `${formatSpan(lead)} before kickoff` : `${formatSpan(-lead)} after kickoff`}
        </p>
      </div>
    </section>
  )
}

function KickoffChip({ text, className }: { text: string; className: string }) {
  return (
    <span
      className={`h-6 items-center rounded-full bg-surface-raised px-2.5 text-caption font-medium whitespace-nowrap text-fg-muted tabular-nums ring-1 ring-line ring-inset ${className}`}
    >
      {text}
    </span>
  )
}

function Side({ name, role }: { name: string; role: 'Home' | 'Away' }) {
  return (
    <div className="flex min-w-0 flex-col items-center gap-2.5 text-center">
      <Crest name={name} size="lg" />
      <TeamName
        name={name}
        className="justify-center text-body font-semibold sm:text-title [&>span]:overflow-visible [&>span]:text-balance [&>span]:whitespace-normal"
      />
      <span className="-mt-1 text-caption text-fg-subtle">{role}</span>
    </div>
  )
}
