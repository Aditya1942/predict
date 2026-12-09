import { useMemo, useState, type ComponentProps, type ReactNode } from 'react'
import { ArrowDown, ArrowUp, ChevronUpDown } from './Icons'

export type SortDirection = 'asc' | 'desc'
export interface SortState<K extends string> {
  key: K
  direction: SortDirection
}

/** Scroll container + table. Horizontal scroll on narrow screens; header sticks inside the page. */
export function Table({ className = '', children, ...props }: ComponentProps<'table'>) {
  return (
    <div className="overflow-x-auto overscroll-x-contain rounded-xl bg-surface ring-1 ring-line">
      <table className={`w-full border-collapse text-body-sm ${className}`} {...props}>
        {children}
      </table>
    </div>
  )
}

export function THead({ className = '', ...props }: ComponentProps<'thead'>) {
  return <thead className={`border-b border-line text-caption text-fg-subtle ${className}`} {...props} />
}

export function TBody({ className = '', ...props }: ComponentProps<'tbody'>) {
  return <tbody className={`divide-y divide-line ${className}`} {...props} />
}

interface TrProps extends ComponentProps<'tr'> {
  /** Makes the whole row clickable (hover + pointer). Pair with a real link in the first cell for keyboard users. */
  interactive?: boolean
}

export function Tr({ interactive, className = '', ...props }: TrProps) {
  return (
    <tr
      className={`${interactive ? 'cursor-pointer transition-colors duration-150 hover:bg-hover' : ''} ${className}`}
      {...props}
    />
  )
}

interface CellAlign {
  align?: 'start' | 'end' | 'center'
  /** Use for numeric columns: end-aligned tabular figures. */
  numeric?: boolean
}

const alignCls = ({ align, numeric }: CellAlign) =>
  `${numeric ? 'tabular-nums text-end' : align === 'end' ? 'text-end' : align === 'center' ? 'text-center' : 'text-start'}`

export function Th({ align, numeric, className = '', ...props }: ComponentProps<'th'> & CellAlign) {
  return (
    <th
      scope="col"
      className={`h-9 px-3 font-medium whitespace-nowrap ${alignCls({ align, numeric })} ${className}`}
      {...props}
    />
  )
}

export function Td({ align, numeric, className = '', ...props }: ComponentProps<'td'> & CellAlign) {
  return <td className={`h-11 px-3 align-middle ${alignCls({ align, numeric })} ${className}`} {...props} />
}

interface SortableThProps<K extends string> extends CellAlign {
  sortKey: K
  sort: SortState<K>
  onSort: (next: SortState<K>) => void
  children: ReactNode
  /** Direction used when this column is first activated. Default `desc` (newest / highest first). */
  firstDirection?: SortDirection
  className?: string
}

/** A header cell that toggles sorting. Sets aria-sort; click toggles direction on the active column. */
export function SortableTh<K extends string>({
  sortKey,
  sort,
  onSort,
  children,
  firstDirection = 'desc',
  align,
  numeric,
  className = '',
}: SortableThProps<K>) {
  const active = sort.key === sortKey
  const Icon = !active ? ChevronUpDown : sort.direction === 'asc' ? ArrowUp : ArrowDown
  const end = numeric || align === 'end'
  return (
    <th
      scope="col"
      aria-sort={active ? (sort.direction === 'asc' ? 'ascending' : 'descending') : 'none'}
      className={`h-9 px-1.5 font-medium whitespace-nowrap ${alignCls({ align, numeric })} ${className}`}
    >
      <button
        type="button"
        onClick={() =>
          onSort({
            key: sortKey,
            direction: active ? (sort.direction === 'asc' ? 'desc' : 'asc') : firstDirection,
          })
        }
        className={`inline-flex h-7 items-center gap-1 rounded-md px-1.5 transition-colors duration-150 hover:bg-hover hover:text-fg ${end ? 'flex-row-reverse' : ''} ${active ? 'text-fg' : ''}`}
      >
        {children}
        <Icon className={`size-3.5 ${active ? '' : 'opacity-50'}`} />
      </button>
    </th>
  )
}

/**
 * Client-side sorting. `accessors` maps each sort key to a comparable value (number or string;
 * ISO dates sort correctly as strings).
 */
export function useTableSort<T, K extends string>(
  rows: readonly T[] | undefined,
  initial: SortState<K>,
  accessors: Record<K, (row: T) => number | string | null>,
) {
  const [sort, setSort] = useState<SortState<K>>(initial)
  const sorted = useMemo(() => {
    if (!rows) return []
    const get = accessors[sort.key]
    const dir = sort.direction === 'asc' ? 1 : -1
    return [...rows].sort((a, b) => {
      const va = get(a)
      const vb = get(b)
      if (va === vb) return 0
      if (va === null) return 1
      if (vb === null) return -1
      return (va < vb ? -1 : 1) * dir
    })
    // accessors are expected to be stable per column; sort only re-runs on rows/sort change
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, sort])
  return { sorted, sort, setSort }
}
