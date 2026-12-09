import type { CSSProperties } from 'react'
import type { Prediction } from '../../api/types'
import { pct } from '../../lib/format'
import { Card } from './Card'

const GOALS = ['0', '1', '2', '3', '4', '5', '6+']
/** Strongest cell = this share of the ink color mixed into the cell background. */
const MAX_MIX = 70
/** Above this intensity the cell is dark enough (dark theme: light enough) to need inverse text. */
const INVERSE_AT = 0.75

/**
 * Scoreline Probabilities heatmap: rows = home goals, columns = away goals, "6+" tail.
 * A real <table> (row/column headers, a caption); each cell's accessible name is the full score + probability.
 * Sequential neutral ramp (accent is reserved for Picks); the top 3 scorelines carry a rank.
 */
export function ScorelineCard({ doc, index, className }: { doc: Prediction; index: number; className?: string }) {
  const grid = doc.scorelines?.grid
  const { home, away } = doc.match

  if (!grid || grid.length === 0) {
    return (
      <Card className={className} title="Scoreline probabilities" index={index}>
        <p className="text-body-sm text-fg-muted">Not available for this Prediction.</p>
      </Card>
    )
  }

  const cells = grid.flatMap((row, h) => row.map((p, a) => ({ h, a, p })))
  const max = Math.max(...cells.map((c) => c.p))
  const top = [...cells].sort((x, y) => y.p - x.p).slice(0, 3)
  const rankOf = (h: number, a: number) => top.findIndex((c) => c.h === h && c.a === a)
  const score = (h: number, a: number) => `${GOALS[h]}–${GOALS[a]}`

  return (
    <Card className={className} title="Scoreline probabilities" index={index}>
      <ol className="mb-4 grid grid-cols-3 gap-2" aria-label="Most likely scorelines">
        {top.map((c, i) => (
          <li key={i} className="rounded-xl bg-surface-raised px-3 py-2.5 ring-1 ring-line ring-inset">
            <p className="text-caption text-fg-subtle tabular-nums">#{i + 1}</p>
            <p className="text-title font-semibold tracking-tight tabular-nums">{score(c.h, c.a)}</p>
            <p className="text-body-sm text-fg-muted tabular-nums">{pct(c.p, 1)}</p>
          </li>
        ))}
      </ol>

      <div className="flex min-w-0 items-stretch gap-2">
        {/* row axis title */}
        <div className="flex w-4 shrink-0 items-center justify-center" aria-hidden="true">
          <span className="max-h-48 rotate-180 truncate text-caption font-medium whitespace-nowrap text-fg-subtle [writing-mode:vertical-rl]">
            {home} goals
          </span>
        </div>
        <div className="min-w-0 flex-1">
          <p className="mb-1.5 truncate ps-8 text-center text-caption font-medium text-fg-subtle" aria-hidden="true">
            {away} goals
          </p>
          <table className="w-full table-fixed border-separate border-spacing-0.5 text-caption tabular-nums">
            <caption className="sr-only">
              Scoreline probabilities. Rows: {home} goals. Columns: {away} goals. Top 3 scorelines are ranked.
            </caption>
            <thead>
              <tr>
                <th scope="col" className="w-6">
                  <span className="sr-only">
                    {home} goals \ {away} goals
                  </span>
                </th>
                {GOALS.map((g) => (
                  <th key={g} scope="col" className="h-6 font-medium text-fg-subtle">
                    <span className="sr-only">{away} </span>
                    {g}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {grid.map((row, h) => (
                <tr key={h}>
                  <th scope="row" className="pe-1 text-end font-medium text-fg-subtle">
                    <span className="sr-only">{home} </span>
                    {GOALS[h]}
                  </th>
                  {row.map((p, a) => {
                    const t = max > 0 ? p / max : 0
                    const rank = rankOf(h, a)
                    const inverse = t > INVERSE_AT
                    const style = {
                      background: `color-mix(in oklab, var(--fg) ${(t * MAX_MIX).toFixed(1)}%, var(--surface-raised))`,
                    } as CSSProperties
                    const shown = p >= 0.005 ? `${Math.round(p * 100)}` : ''
                    return (
                      <td
                        key={a}
                        style={style}
                        title={`${home} ${GOALS[h]} – ${GOALS[a]} ${away}: ${pct(p, 1)}`}
                        className={`relative h-9 rounded-md text-center sm:h-10 lg:h-11 align-middle ${
                          inverse ? 'text-canvas' : t > 0.3 ? 'text-fg' : 'text-fg-muted'
                        } ${rank >= 0 ? 'font-semibold' : ''} ${h === a ? 'ring-1 ring-line-strong ring-inset' : ''}`}
                      >
                        <span className="sr-only">
                          {home} {GOALS[h]}, {away} {GOALS[a]}: {pct(p, 1)}
                          {rank >= 0 ? `, rank ${rank + 1}` : ''}
                        </span>
                        <span aria-hidden="true">{shown}</span>
                        {rank >= 0 && (
                          <span
                            aria-hidden="true"
                            className={`absolute end-0.5 top-0 text-[0.5625rem] leading-tight font-semibold ${inverse ? 'text-canvas/80' : 'text-fg-muted'}`}
                          >
                            {rank + 1}
                          </span>
                        )}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 ps-8 text-caption text-fg-subtle">
            Home goals first. Cells in %; stronger fill = more likely; outlined = draw.
          </p>
        </div>
      </div>
    </Card>
  )
}
