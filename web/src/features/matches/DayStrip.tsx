import { useEffect, useRef } from 'react'
import { formatWeekday } from '../../lib/format'

export interface Day {
  /** local YYYY-MM-DD */
  key: string
  date: Date
  count: number
}

interface DayStripProps {
  days: Day[]
  selected: string
  today: string
  onSelect: (key: string) => void
}

const monthFmt = new Intl.DateTimeFormat(undefined, { month: 'short' })

/** Horizontal day picker (today ± 7). Scrolls the selected day into view. */
export function DayStrip({ days, selected, today, onSelect }: DayStripProps) {
  const listRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = listRef.current?.querySelector<HTMLElement>(`[data-day="${selected}"]`)
    el?.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'instant' as ScrollBehavior })
  }, [selected])

  return (
    <div
      ref={listRef}
      role="tablist"
      aria-label="Day"
      className="no-scrollbar -mx-4 -my-1 flex snap-x gap-1 overflow-x-auto overscroll-x-contain px-4 py-1 sm:-mx-1 sm:px-1"
      onKeyDown={(e) => {
        if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return
        const i = days.findIndex((d) => d.key === selected)
        const next = days[i + (e.key === 'ArrowRight' ? 1 : -1)]
        if (next) {
          e.preventDefault()
          onSelect(next.key)
          listRef.current?.querySelector<HTMLElement>(`[data-day="${next.key}"]`)?.focus()
        }
      }}
    >
      {days.map((d) => {
        const active = d.key === selected
        const isToday = d.key === today
        return (
          <button
            key={d.key}
            type="button"
            role="tab"
            data-day={d.key}
            aria-selected={active}
            tabIndex={active ? 0 : -1}
            onClick={() => onSelect(d.key)}
            className={`pressable relative flex h-14 min-w-14 shrink-0 snap-center flex-col items-center justify-center rounded-xl px-2 ${
              active ? 'bg-accent text-on-accent' : 'text-fg-muted hover:bg-hover hover:text-fg'
            }`}
          >
            <span className={`text-caption font-medium ${active ? '' : isToday ? 'text-accent-fg' : ''}`}>
              {isToday ? 'Today' : formatWeekday(d.date)}
            </span>
            <span className="text-body font-semibold tabular-nums">
              {d.date.getDate()} <span className="text-caption font-medium">{monthFmt.format(d.date)}</span>
            </span>
            {d.count > 0 && (
              <span
                aria-label={`${d.count} ${d.count === 1 ? "Match" : "Matches"}`}
                className={`absolute bottom-1.5 size-1 rounded-full ${active ? 'bg-on-accent' : 'bg-fg-subtle'}`}
              />
            )}
          </button>
        )
      })}
    </div>
  )
}
