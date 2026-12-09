import type { ReactNode } from 'react'

/** Centered message for empty or failed lists. */
export function EmptyState({
  icon,
  title,
  children,
  action,
  className = '',
}: {
  icon?: ReactNode
  title: string
  children?: ReactNode
  action?: ReactNode
  className?: string
}) {
  return (
    <div className={`flex flex-col items-center gap-2 px-6 py-14 text-center ${className}`}>
      {icon && <div className="mb-1 grid size-10 place-items-center rounded-full bg-surface-raised text-fg-subtle">{icon}</div>}
      <p className="text-body font-semibold text-pretty text-fg">{title}</p>
      {children && <div className="max-w-sm text-body-sm text-pretty text-fg-muted">{children}</div>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  )
}
