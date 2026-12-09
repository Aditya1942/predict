import { useId, type CSSProperties, type ReactNode } from 'react'
import { enterDelay } from './util'

interface CardProps {
  title: string
  /** Trailing header content, e.g. a lineups status or a caption. */
  aside?: ReactNode
  /** Position in the entrance stagger. */
  index: number
  className?: string
  children: ReactNode
}

/** A Prediction View section: titled surface card with the one-time staggered entrance. */
export function Card({ title, aside, index, className = '', children }: CardProps) {
  const id = useId()
  return (
    <section
      aria-labelledby={id}
      className={`pv-enter min-w-0 rounded-2xl bg-surface p-4 ring-1 ring-line sm:p-5 ${className}`}
      style={{ '--pv-delay': `${enterDelay(index)}ms` } as CSSProperties}
    >
      <header className="mb-4 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id={id} className="text-body font-semibold tracking-tight text-fg">
          {title}
        </h2>
        {aside && <div className="min-w-0 text-caption text-fg-subtle">{aside}</div>}
      </header>
      {children}
    </section>
  )
}

/** Small uppercase label above a value or bar. */
export function Eyebrow({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <p className={`text-caption font-medium tracking-[0.05em] text-fg-subtle uppercase ${className}`}>{children}</p>
  )
}
