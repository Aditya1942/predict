import { useId } from 'react'
import type { PaperCurvePoint } from '../../api/types'
import { formatDate } from '../../lib/format'
import { formatInr } from './format'

const VB_W = 640
const VB_H = 208
const PAD = { l: 8, r: 8, t: 12, b: 28 }

/**
 * Bankroll after each settled Paper Bet. The dashed line is the account’s start (₹10,000).
 * Static on purpose: this is a figure people read, not a transition.
 */
export function BankrollChart({ points, start }: { points: PaperCurvePoint[]; start: number }) {
  const titleId = useId()
  if (points.length === 0) {
    return <p className="text-body-sm text-fg-muted">No Bankroll yet.</p>
  }

  const values = points.map((p) => p.bankroll)
  let lo = Math.min(start, ...values)
  let hi = Math.max(start, ...values)
  if (lo === hi) {
    const pad = Math.max(500, Math.abs(lo) * 0.05)
    lo -= pad
    hi += pad
  } else {
    const pad = (hi - lo) * 0.12
    lo -= pad
    hi += pad
  }
  const span = hi - lo || 1
  const plotW = VB_W - PAD.l - PAD.r
  const plotH = VB_H - PAD.t - PAD.b
  const xAt = (i: number) => PAD.l + (points.length === 1 ? plotW / 2 : (i / (points.length - 1)) * plotW)
  const yAt = (v: number) => PAD.t + (1 - (v - lo) / span) * plotH

  const line = points.map((p, i) => `${i === 0 ? 'M' : 'L'}${xAt(i).toFixed(2)} ${yAt(p.bankroll).toFixed(2)}`).join(' ')
  const last = points.length - 1
  const base = PAD.t + plotH
  const area =
    points.length > 1 ? `${line} L${xAt(last).toFixed(2)} ${base.toFixed(2)} L${xAt(0).toFixed(2)} ${base.toFixed(2)} Z` : null
  const yStart = yAt(start)
  const first = points[0]!
  const end = points[last]!
  const sameDay = formatDate(first.at) === formatDate(end.at)
  const low = Math.min(...values)
  const high = Math.max(...values)
  const summary = chartSummary(points, start)

  return (
    <figure>
      <svg
        viewBox={`0 0 ${VB_W} ${VB_H}`}
        role="img"
        aria-labelledby={titleId}
        className="block h-auto w-full max-w-full text-caption text-fg-subtle"
      >
        <title id={titleId}>{summary}</title>
        <line
          x1={PAD.l}
          x2={VB_W - PAD.r}
          y1={yStart}
          y2={yStart}
          stroke="currentColor"
          strokeWidth="1"
          strokeDasharray="3 4"
          vectorEffect="non-scaling-stroke"
        />
        {area && <path d={area} fill="var(--accent)" opacity="0.12" />}
        {points.length > 1 && (
          <path
            d={line}
            fill="none"
            stroke="var(--accent)"
            strokeWidth="2"
            strokeLinejoin="round"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />
        )}
        <circle cx={xAt(last)} cy={yAt(end.bankroll)} r="3.5" fill="var(--accent)" />
        <text x={xAt(0)} y={VB_H - 8} textAnchor={points.length === 1 ? 'middle' : 'start'} fill="currentColor">
          {formatDate(first.at)}
        </text>
        {points.length > 1 && !sameDay && (
          <text x={xAt(last)} y={VB_H - 8} textAnchor="end" fill="currentColor">
            {formatDate(end.at)}
          </text>
        )}
      </svg>
      <figcaption className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-caption text-fg-muted">
        <span className="inline-flex items-center gap-1.5">
          <svg width="16" height="8" aria-hidden="true" className="shrink-0">
            <line x1="0" x2="16" y1="4" y2="4" stroke="var(--accent)" strokeWidth="2" strokeLinecap="round" />
          </svg>
          Bankroll
        </span>
        <span className="inline-flex items-center gap-1.5">
          <svg width="16" height="8" aria-hidden="true" className="shrink-0 text-fg-subtle">
            <line x1="0" x2="16" y1="4" y2="4" stroke="currentColor" strokeWidth="1.5" strokeDasharray="3 3" />
          </svg>
          Start {formatInr(start)}
        </span>
        {points.length > 1 && (
          <>
            <span className="tabular-nums">Low {formatInr(low)}</span>
            <span className="tabular-nums">High {formatInr(high)}</span>
            <span className="tabular-nums">Latest {formatInr(end.bankroll)}</span>
          </>
        )}
      </figcaption>
    </figure>
  )
}

function chartSummary(points: PaperCurvePoint[], start: number): string {
  const end = points[points.length - 1]!
  const banks = points.map((p) => p.bankroll)
  const lo = Math.min(...banks)
  const hi = Math.max(...banks)
  if (points.length === 1) {
    return `Bankroll has not moved from the ${formatInr(start)} start. No Paper Bet has settled. The dashed line is that start.`
  }
  return `Bankroll from ${formatInr(points[0]!.bankroll)} on ${formatDate(points[0]!.at)} to ${formatInr(end.bankroll)} on ${formatDate(end.at)}. Lowest ${formatInr(lo)}, highest ${formatInr(hi)}. The dashed line is the ${formatInr(start)} start.`
}
