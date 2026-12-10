import type { Factor, ScoreLevel, LevelProbabilities, Prediction, Side } from '../../api/types'
import { ArrowDown, ArrowUp } from '../../components/Icons'
import { TeamName } from '../../components/TeamName'
import { formatTime, pct } from '../../lib/format'
import { Card } from './Card'
import { ExternalLink, KIND } from './icons'
import { domainOf } from './util'

const LEVEL_RANK: Record<ScoreLevel, number> = { no: 0, small: 1, clear: 2, major: 3 }
const LEVEL_LABEL: Record<ScoreLevel, string> = { no: 'No', small: 'Small', clear: 'Clear', major: 'Major' }
const MISSES: Record<Factor['misses_match'], string | null> = {
  yes: 'Misses the Match',
  likely: 'Likely misses',
  no: 'Available',
  'n/a': null,
}

/** Team News: News Factors grouped by side, with each side's multiplier and the lineups status. */
export function TeamNewsCard({ doc, index, className }: { doc: Prediction; index: number; className?: string }) {
  const { factors, lineups } = doc.team_news
  const skipped = doc.warnings.find((w) => w.source === 'team_news')
  const lineupsText =
    lineups.status === 'confirmed'
      ? 'Lineups confirmed'
      : lineups.expected_at
        ? `Lineups not out · expected ${formatTime(lineups.expected_at)}`
        : 'Lineups not out'

  return (
    <Card className={className}
      title="Team News"
      index={index}
      aside={
        <span className="inline-flex items-center gap-1.5">
          <span
            className={`size-1.5 rounded-full ${lineups.status === 'confirmed' ? 'bg-fg-muted' : 'border border-fg-subtle'}`}
            aria-hidden="true"
          />
          <span className="tabular-nums">{lineupsText}</span>
        </span>
      }
    >
      {factors.length === 0 ? (
        <p className="rounded-xl bg-surface-raised px-4 py-5 text-center text-body-sm text-pretty text-fg-muted ring-1 ring-line ring-inset">
          {skipped ? 'Team News was skipped for this Prediction, so it uses stats only.' : 'No News Factors for either team.'}
        </p>
      ) : (
        <div className="grid gap-6 md:grid-cols-2 md:gap-8">
          {(['home', 'away'] as Side[]).map((side) => (
            <SideNews
              key={side}
              name={doc.match[side]}
              multiplier={doc.projected_goals.team_news_multiplier[side]}
              factors={factors.filter((f) => f.team === side)}
            />
          ))}
        </div>
      )}
    </Card>
  )
}

function SideNews({ name, multiplier, factors }: { name: string; multiplier: number; factors: Factor[] }) {
  return (
    <div className="min-w-0">
      <div className="mb-3 flex items-center justify-between gap-3 border-b border-line pb-2.5">
        <TeamName name={name} crest className="text-body font-semibold" />
        <span className="shrink-0 text-caption text-fg-subtle tabular-nums" title="Team News multiplier on Projected Goals">
          <span className="font-semibold text-fg-muted">×{multiplier.toFixed(2)}</span> Projected Goals
        </span>
      </div>
      {factors.length === 0 ? (
        <p className="text-body-sm text-fg-subtle">No News Factors.</p>
      ) : (
        <ul className="flex flex-col divide-y divide-line">
          {factors.map((f, i) => (
            <FactorItem key={i} factor={f} />
          ))}
        </ul>
      )}
    </div>
  )
}

function FactorItem({ factor: f }: { factor: Factor }) {
  const kind = KIND[f.kind]
  const misses = MISSES[f.misses_match]
  return (
    <li className="flex gap-3 py-3 first:pt-0 last:pb-0">
      <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-surface-raised text-fg-muted ring-1 ring-line ring-inset">
        <kind.Icon className="size-4" />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <p className="min-w-0 text-body font-semibold text-fg">
            {f.player ?? kind.label}
            {f.player && <span className="ms-1.5 text-body-sm font-normal text-fg-subtle">{kind.label}</span>}
          </p>
          {misses && (
            <span
              className={`inline-flex h-5 items-center rounded-full px-2 text-caption font-medium whitespace-nowrap ${
                f.misses_match === 'yes'
                  ? 'bg-fg text-canvas'
                  : 'bg-surface-raised text-fg-muted ring-1 ring-line ring-inset'
              }`}
            >
              {misses}
            </span>
          )}
        </div>
        <p className="mt-1 text-body-sm text-pretty text-fg-muted">{f.summary}</p>

        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-caption text-fg-subtle tabular-nums">
          <Effect factor={f} />
          {f.p_start !== null && (
            <span>
              Start chance <span className="font-medium text-fg-muted">{pct(f.p_start)}</span>
            </span>
          )}
          {f.matches_missed_of_last_6 !== null && (
            <span>
              Missed <span className="font-medium text-fg-muted">{f.matches_missed_of_last_6} of last 6</span>
            </span>
          )}
          {f.sources.map((url) => (
            <a
              key={url}
              href={url}
              target="_blank"
              rel="noreferrer noopener"
              className="inline-flex max-w-full min-w-0 items-center gap-1 rounded text-fg-subtle underline decoration-line-strong underline-offset-[3px] transition-colors duration-150 hover:text-fg hover:decoration-fg-subtle"
              title={url}
            >
              <span className="truncate">{domainOf(url)}</span>
              <ExternalLink className="size-3" />
              <span className="sr-only">(opens in a new tab)</span>
            </a>
          ))}
        </div>
      </div>
    </li>
  )
}

/** "Attack ↓ Major" with a 3-step meter; the full News Scorer distribution is in the title / screen-reader text. */
function Effect({ factor: f }: { factor: Factor }) {
  if (f.direction === 'none' || !f.level || f.level === 'no') {
    return <span className="font-medium text-fg-muted">No effect</span>
  }
  const Arrow = f.direction === 'down' ? ArrowDown : ArrowUp
  const rank = LEVEL_RANK[f.level]
  const dist = f.scores && f.affects ? f.scores[f.affects] : null
  const distText = dist ? `News Scorer ${f.affects}: ${describe(dist)}` : undefined
  const affects = f.affects === 'defence' ? 'Defence' : f.affects === 'attack' ? 'Attack' : 'Level'
  return (
    <span className="inline-flex items-center gap-1.5 font-medium text-fg-muted" title={distText}>
      <span>{affects}</span>
      <Arrow className="size-3.5" />
      <span>{LEVEL_LABEL[f.level]}</span>
      <span className="flex h-3 items-end gap-[2px]" aria-hidden="true">
        {[1, 2, 3].map((step) => (
          <span
            key={step}
            className={`w-[3px] rounded-full ${step <= rank ? 'bg-fg-muted' : 'bg-line-strong'}`}
            style={{ height: `${4 + step * 2.5}px` }}
          />
        ))}
      </span>
      {distText && <span className="sr-only">. {distText}</span>}
    </span>
  )
}

function describe(d: LevelProbabilities): string {
  return (['no', 'small', 'clear', 'major'] as ScoreLevel[]).map((k) => `${k} ${pct(d[k])}`).join(', ')
}
