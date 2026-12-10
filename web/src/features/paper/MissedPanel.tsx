import type { MissedByDay } from '../../api/types'
import { Button } from '../../components/Button'
import { Skeleton } from '../../components/Skeleton'
import { TBody, THead, Td, Th } from '../../components/Table'
import { formatCount } from './format'
import { orderedReasons, reasonLabel, recentUtcDays, utcDayParts } from './labels'

const DAYS = 7

/** Last 7 days of Missed counts by reason. An empty week is a sentence, not a table of zeros. */
export function MissedPanel({
  data,
  isPending,
  isError,
  onRetry,
}: {
  data: MissedByDay | undefined
  isPending: boolean
  isError: boolean
  onRetry: () => void
}) {
  return (
    <section aria-labelledby="paper-missed-heading" className="rounded-xl bg-surface px-4 py-3 ring-1 ring-line">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="paper-missed-heading" className="text-body font-semibold tracking-tight">
          Missed
        </h2>
        <p className="text-caption text-fg-subtle">Last {DAYS} days</p>
      </div>
      {isPending ? (
        <Skeleton className="mt-3 h-10 w-full" />
      ) : isError ? (
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <p className="text-body-sm text-fg-muted">Couldn’t load Missed counts.</p>
          <Button size="sm" variant="ghost" onClick={onRetry}>
            Try again
          </Button>
        </div>
      ) : (
        <MissedBody data={data ?? {}} />
      )}
    </section>
  )
}

function MissedBody({ data }: { data: MissedByDay }) {
  const days = [...new Set([...recentUtcDays(DAYS), ...Object.keys(data)])].sort()
  const reasons = orderedReasons(days.flatMap((day) => Object.keys(data[day] ?? {})))
  const total = days.reduce((sum, day) => sum + dayTotal(data[day]), 0)

  if (total === 0) {
    return (
      <p className="mt-1 max-w-[65ch] text-body-sm text-pretty text-fg-muted">
        No Time Points missed. A Missed row is recorded when a Strategy cannot look — no Price, no Prediction, or the machine is off — and it is never filled in later.
      </p>
    )
  }

  return (
    <div className="mt-3 overflow-x-auto overscroll-x-contain">
      <table className="w-full min-w-[36rem] border-collapse text-body-sm">
        <caption className="sr-only">Missed Time Points by reason over the last {DAYS} days</caption>
        <THead>
          <tr>
            <Th>Reason</Th>
            {days.map((day) => {
              const parts = utcDayParts(day)
              return (
                <Th key={day} numeric title={parts.weekday}>
                  {parts.date}
                </Th>
              )
            })}
          </tr>
        </THead>
        <TBody>
          {reasons.map((reason) => (
            <tr key={reason}>
              <Td className="whitespace-nowrap font-medium">{reasonLabel(reason)}</Td>
              {days.map((day) => {
                const n = data[day]?.[reason] ?? 0
                return (
                  <Td key={day} numeric className={n === 0 ? 'text-fg-subtle' : 'text-fg'}>
                    {formatCount(n)}
                  </Td>
                )
              })}
            </tr>
          ))}
          <tr>
            <Td className="font-medium text-fg-muted">Total</Td>
            {days.map((day) => (
              <Td key={day} numeric className="font-medium">
                {formatCount(dayTotal(data[day]))}
              </Td>
            ))}
          </tr>
        </TBody>
      </table>
    </div>
  )
}

function dayTotal(counts: Record<string, number> | undefined): number {
  if (!counts) return 0
  return Object.values(counts).reduce((sum, n) => sum + n, 0)
}
