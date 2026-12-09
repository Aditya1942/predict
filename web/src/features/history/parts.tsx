import type { ReactNode } from 'react'
import { Button } from '../../components/Button'
import { ArrowDown, ChevronLeft, ChevronRight, ChevronUpDown } from '../../components/Icons'
import { ProbBar } from '../../components/ProbBar'
import { pct } from '../../lib/format'
import type { ResultPick } from '../../api/types'

/** Column header for a server-sorted column. The API sorts newest first only, so the header picks the key. */
export function ServerSortTh<K extends string>({
  sortKey,
  current,
  onSort,
  children,
}: {
  sortKey: K
  current: K
  onSort: (key: K) => void
  children: ReactNode
}) {
  const active = current === sortKey
  const Icon = active ? ArrowDown : ChevronUpDown
  return (
    <th
      scope="col"
      aria-sort={active ? 'descending' : 'none'}
      className="h-9 px-1.5 text-start font-medium whitespace-nowrap"
    >
      <button
        type="button"
        onClick={() => onSort(sortKey)}
        title={active ? 'Sorted newest first' : 'Sort newest first'}
        className={`inline-flex h-7 items-center gap-1 rounded-md px-1.5 transition-colors duration-150 hover:bg-hover hover:text-fg ${active ? 'text-fg' : ''}`}
      >
        {children}
        <Icon className={`size-3.5 ${active ? '' : 'opacity-50'}`} />
      </button>
    </th>
  )
}

/** Thin H/D/A (or W/D/L) bar with the three percentages beneath it. */
export function MiniResult({
  values,
  pick,
  labels,
  className = 'w-32',
}: {
  values: [number, number, number]
  pick: ResultPick
  labels: [string, string, string]
  className?: string
}) {
  const keys: ResultPick[] = ['home', 'draw', 'away']
  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <ProbBar
        home={values[0]}
        draw={values[1]}
        away={values[2]}
        pick={pick}
        size="sm"
        labels={{ home: labels[0], draw: labels[1], away: labels[2] }}
      />
      <div aria-hidden="true" className="flex justify-between text-caption text-fg-subtle tabular-nums">
        {keys.map((k, i) => (
          <span key={k} className={pick === k ? 'font-semibold text-accent-fg' : ''}>
            {labels[i]![0]} {pct(values[i])}
          </span>
        ))}
      </div>
    </div>
  )
}

/** Over probability for a Total Goals Line; the Pick side is emphasised. */
export function OverCell({ over, picked }: { over: number; picked: boolean }) {
  return <span className={picked ? 'font-semibold text-fg' : 'text-fg-muted'}>{pct(over)}</span>
}

/** "1–25 of 120" with previous/next. */
export function Pagination({
  page,
  pageSize,
  total,
  onPage,
}: {
  page: number
  pageSize: number
  total: number
  onPage: (page: number) => void
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  if (total <= pageSize) return null
  const first = (page - 1) * pageSize + 1
  const last = Math.min(page * pageSize, total)
  return (
    <nav aria-label="Pages" className="mt-4 flex items-center justify-between gap-3">
      <p className="text-body-sm text-fg-muted tabular-nums">
        <span className="font-medium text-fg">
          {first}–{last}
        </span>{' '}
        of {total}
      </p>
      <div className="flex items-center gap-2">
        <Button size="sm" disabled={page <= 1} onClick={() => onPage(page - 1)} className="ps-2">
          <ChevronLeft className="size-3.5" />
          Previous
        </Button>
        <Button size="sm" disabled={page >= pages} onClick={() => onPage(page + 1)} className="pe-2">
          Next
          <ChevronRight className="size-3.5" />
        </Button>
      </div>
    </nav>
  )
}

/** Small tag marking which side the team played: H or A. */
export function SideTag({ isHome }: { isHome: boolean }) {
  return (
    <span
      title={isHome ? 'Home' : 'Away'}
      className="inline-grid size-5 shrink-0 place-items-center rounded-[5px] bg-surface-raised text-[0.625rem] font-semibold text-fg-muted ring-1 ring-line ring-inset"
    >
      {isHome ? 'H' : 'A'}
    </span>
  )
}
