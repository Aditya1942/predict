import type { KeyStats, Prediction } from '../../api/types'
import { TeamName } from '../../components/TeamName'
import { Card } from './Card'
import { num } from './util'

interface StatRow {
  label: string
  hint?: string
  get: (k: KeyStats) => number | null
  better: 'higher' | 'lower'
  signed?: boolean
}

const ROWS: StatRow[] = [
  { label: 'Attack', hint: 'Team Strength', get: (k) => k.attack, better: 'higher' },
  { label: 'Defence', hint: 'Team Strength · lower is better', get: (k) => k.defence, better: 'lower' },
  { label: 'xG for', hint: 'last 6', get: (k) => k.xg_for_last6, better: 'higher' },
  { label: 'xG against', hint: 'last 6 · lower is better', get: (k) => k.xg_against_last6, better: 'lower' },
  { label: 'League Strength', get: (k) => k.league_strength, better: 'higher', signed: true },
]

/** Key stats, home vs away: mirrored bars meeting in the middle; the better side's value is emphasised. */
export function KeyStatsCard({ doc, index, className }: { doc: Prediction; index: number; className?: string }) {
  const { home, away } = doc.key_stats
  const rows = ROWS.filter((r) => r.get(home) !== null || r.get(away) !== null)
  return (
    <Card className={className} title="Key stats" index={index}>
      <div className="mb-3 grid grid-cols-2 gap-3 text-body-sm font-medium">
        <TeamName name={doc.match.home} crest />
        <TeamName name={doc.match.away} crest className="flex-row-reverse justify-self-end" />
      </div>
      <dl className="flex flex-col gap-3.5">
        {rows.map((r) => (
          <Row key={r.label} row={r} h={r.get(home)} a={r.get(away)} home={doc.match.home} away={doc.match.away} />
        ))}
      </dl>
    </Card>
  )
}

function Row({ row, h, a, home, away }: { row: StatRow; h: number | null; a: number | null; home: string; away: string }) {
  const both = h !== null && a !== null
  const bars = both && h > 0 && a > 0
  const max = bars ? Math.max(h, a) : 1
  const homeBetter = both && h !== a && (row.better === 'higher' ? h > a : h < a)
  const awayBetter = both && h !== a && !homeBetter
  const fmt = (v: number | null) => (v !== null && row.signed && v > 0 ? `+${num(v)}` : num(v))
  return (
    <div>
      <dt className="mb-1 text-center text-caption text-fg-subtle">
        <span className="font-medium text-fg-muted">{row.label}</span>
        {row.hint && <span> · {row.hint}</span>}
      </dt>
      <dd className="grid grid-cols-[3rem_minmax(0,1fr)_minmax(0,1fr)_3rem] items-center gap-2 tabular-nums">
        <span className="sr-only">
          {home} {fmt(h)}, {away} {fmt(a)}
        </span>
        <span aria-hidden="true" className={`text-body-sm ${homeBetter ? 'font-semibold text-fg' : 'text-fg-muted'}`}>
          {fmt(h)}
        </span>
        <span aria-hidden="true" className="flex h-1.5 justify-end">
          {bars && (
            <span
              className={`rounded-s-full ${homeBetter ? 'bg-fg-muted' : 'bg-seg-2'}`}
              style={{ width: `${(h / max) * 100}%` }}
            />
          )}
        </span>
        <span aria-hidden="true" className="flex h-1.5">
          {bars && (
            <span
              className={`rounded-e-full ${awayBetter ? 'bg-fg-muted' : 'bg-seg-2'}`}
              style={{ width: `${(a / max) * 100}%` }}
            />
          )}
        </span>
        <span aria-hidden="true" className={`text-end text-body-sm ${awayBetter ? 'font-semibold text-fg' : 'text-fg-muted'}`}>
          {fmt(a)}
        </span>
      </dd>
    </div>
  )
}
