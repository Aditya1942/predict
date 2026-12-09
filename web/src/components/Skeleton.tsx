/** Shimmering placeholder block. Size it with className (e.g. "h-4 w-24"). Static under reduced motion. */
export function Skeleton({ className = '' }: { className?: string }) {
  return <div aria-hidden="true" className={`skeleton rounded-md ${className}`} />
}

/** `count` placeholder lines of varying width, for table bodies and lists. */
export function SkeletonRows({ count = 5, className = 'h-10' }: { count?: number; className?: string }) {
  const widths = ['w-full', 'w-11/12', 'w-10/12', 'w-full', 'w-9/12']
  return (
    <div className="flex flex-col gap-2" aria-busy="true" aria-label="Loading">
      {Array.from({ length: count }, (_, i) => (
        <Skeleton key={i} className={`${className} ${widths[i % widths.length]}`} />
      ))}
    </div>
  )
}
