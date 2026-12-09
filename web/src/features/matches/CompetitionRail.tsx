import type { ReactNode } from 'react'
import { CompetitionBadge } from '../../components/CompetitionBadge'
import { competitionName } from '../../lib/competitions'

export interface RailItem {
  code: string
  name?: string
  count: number
}

interface CompetitionRailProps {
  items: RailItem[]
  total: number
  /** null = All */
  selected: string | null
  onSelect: (code: string | null) => void
}

/** Competition filter. Vertical rail on wide screens, a chip row on phones. */
export function CompetitionRail({ items, total, selected, onSelect }: CompetitionRailProps) {
  return (
    <>
      {/* wide: vertical list */}
      <nav aria-label="Competitions" className="hidden lg:block">
        <p className="mb-2 px-3 text-caption font-medium tracking-[0.05em] text-fg-subtle uppercase">Competitions</p>
        <ul className="flex flex-col gap-0.5">
          <li>
            <RailButton active={selected === null} onClick={() => onSelect(null)} count={total}>
              <span className="inline-grid h-5 min-w-7 place-items-center rounded-[5px] bg-surface-raised px-1 text-[0.625rem] font-semibold text-fg-muted ring-1 ring-line ring-inset">
                All
              </span>
              <span className="truncate">All Competitions</span>
            </RailButton>
          </li>
          {items.map((c) => (
            <li key={c.code}>
              <RailButton active={selected === c.code} onClick={() => onSelect(c.code)} count={c.count}>
                <CompetitionBadge code={c.code} name={c.name} variant="full" />
              </RailButton>
            </li>
          ))}
        </ul>
      </nav>

      {/* narrow: chips */}
      <div
        role="group"
        aria-label="Competitions"
        className="no-scrollbar -mx-4 -my-1 flex gap-1.5 overflow-x-auto overscroll-x-contain px-4 py-1 lg:hidden"
      >
        <Chip active={selected === null} onClick={() => onSelect(null)}>
          All
        </Chip>
        {items.map((c) => (
          <Chip key={c.code} active={selected === c.code} onClick={() => onSelect(c.code)}>
            {competitionName(c.code, c.name)}
            {c.count > 0 && <span className="tabular-nums opacity-70">{c.count}</span>}
          </Chip>
        ))}
      </div>
    </>
  )
}

function RailButton({
  active,
  onClick,
  count,
  children,
}: {
  active: boolean
  onClick: () => void
  count: number
  children: ReactNode
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`pressable flex h-9 w-full min-w-0 items-center gap-2 rounded-lg px-3 text-start text-body-sm ${
        active ? 'bg-accent-soft font-medium text-fg' : 'text-fg-muted hover:bg-hover hover:text-fg'
      }`}
    >
      <span className="flex min-w-0 flex-1 items-center gap-2">{children}</span>
      <span className={`shrink-0 text-caption tabular-nums ${active ? 'text-accent-fg' : 'text-fg-subtle'}`}>
        {count || ''}
      </span>
    </button>
  )
}

function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`pressable inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full px-3 text-body-sm font-medium whitespace-nowrap ${
        active ? 'bg-accent-soft text-fg ring-1 ring-accent/40 ring-inset' : 'bg-surface text-fg-muted ring-1 ring-line ring-inset hover:bg-hover hover:text-fg'
      }`}
    >
      {children}
    </button>
  )
}
