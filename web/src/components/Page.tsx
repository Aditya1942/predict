import type { ReactNode } from 'react'

/** Standard page width + gutters. Use on every page. */
export function PageContainer({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 ${className}`}>{children}</div>
}

/** Page title row with optional subtitle (above title, small) and trailing actions. */
export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        {subtitle && <p className="mb-1 text-caption font-medium tracking-[0.05em] text-fg-subtle uppercase">{subtitle}</p>}
        <h1 className="text-display font-semibold tracking-tight text-balance">{title}</h1>
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  )
}
