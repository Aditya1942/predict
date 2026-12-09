import type { Prediction, Side } from '../../api/types'
import { TeamName } from '../../components/TeamName'
import { Card } from './Card'
import { num } from './util'

/**
 * Projected Goals per side as a stats → final arrow on a shared goals scale.
 * Hollow ring = from stats (Team Strength); solid dot = final, after the Team News multiplier.
 */
export function ProjectedGoalsCard({ doc, index, className }: { doc: Prediction; index: number; className?: string }) {
  const pg = doc.projected_goals
  const max = Math.max(3, Math.ceil(Math.max(pg.stats.home, pg.stats.away, pg.final.home, pg.final.away) + 0.25))
  const ticks = Array.from({ length: max + 1 }, (_, i) => i)

  return (
    <Card className={className} title="Projected Goals" index={index} aside="stats → after Team News">
      <div className="flex flex-col gap-5">
        {(['home', 'away'] as Side[]).map((side) => (
          <Row
            key={side}
            name={doc.match[side]}
            stats={pg.stats[side]}
            final={pg.final[side]}
            multiplier={pg.team_news_multiplier[side]}
            max={max}
          />
        ))}
      </div>
      {/* shared scale */}
      <div className="relative mt-2 h-4 text-caption text-fg-subtle tabular-nums" aria-hidden="true">
        {ticks.map((t) => (
          <span
            key={t}
            className="absolute top-0 -translate-x-1/2"
            style={{ insetInlineStart: `${(t / max) * 100}%` }}
          >
            {t}
          </span>
        ))}
      </div>
    </Card>
  )
}

function Row({
  name,
  stats,
  final,
  multiplier,
  max,
}: {
  name: string
  stats: number
  final: number
  multiplier: number
  max: number
}) {
  const a = (stats / max) * 100
  const b = (final / max) * 100
  const changed = Math.abs(final - stats) >= 0.005
  const lo = Math.min(a, b)
  const hi = Math.max(a, b)
  const up = final > stats
  const mult = multiplier.toFixed(2)
  const label = `${name}: ${num(stats)} from stats, ${num(final)} after Team News (×${mult})`

  return (
    <div>
      <div className="mb-2 flex items-baseline justify-between gap-3">
        <TeamName name={name} crest className="text-body-sm font-medium" />
        <p className="shrink-0 text-body-sm tabular-nums">
          {changed && <span className="text-fg-subtle">{num(stats)} → </span>}
          <span className="text-title font-semibold text-fg">{num(final)}</span>
        </p>
      </div>
      <div className="relative h-5" role="img" aria-label={label}>
        {/* track */}
        <div className="absolute inset-x-0 top-1/2 h-1 -translate-y-1/2 rounded-full bg-line" />
        {/* integer gridlines */}
        {Array.from({ length: max - 1 }, (_, i) => (
          <div
            key={i}
            className="absolute top-1/2 h-2.5 w-px -translate-y-1/2 bg-line-strong"
            style={{ insetInlineStart: `${((i + 1) / max) * 100}%` }}
          />
        ))}
        {/* filled up to final */}
        <div className="absolute top-1/2 h-1 -translate-y-1/2 rounded-full bg-seg-1" style={{ insetInlineStart: 0, width: `${b}%` }} />
        {changed && (
          <>
            {/* the Team News shift */}
            <div
              className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-fg-muted"
              style={{ insetInlineStart: `${lo}%`, width: `${hi - lo}%` }}
            />
            {/* stats: hollow ring */}
            <div
              className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full bg-surface ring-2 ring-fg-subtle"
              style={{ insetInlineStart: `${a}%` }}
            />
          </>
        )}
        {/* final: solid dot */}
        <div
          className="absolute top-1/2 size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-fg ring-2 ring-surface"
          style={{ insetInlineStart: `${b}%` }}
        />
      </div>
      <p className="mt-1.5 text-caption text-fg-subtle tabular-nums">
        {changed ? (
          <>
            <span className="font-medium text-fg-muted">×{mult}</span> Team News{' '}
            <span>({up ? 'up' : 'down'} {num(Math.abs(final - stats))})</span>
          </>
        ) : (
          <>
            <span className="font-medium text-fg-muted">×{mult}</span> Team News · no change
          </>
        )}
      </p>
    </div>
  )
}
