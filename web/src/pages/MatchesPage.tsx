import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { useCompetitions, useMatches, useSyncMatches } from '../api/queries'
import type { UpcomingMatch } from '../api/types'
import { Button } from '../components/Button'
import { CompetitionBadge } from '../components/CompetitionBadge'
import { EmptyState } from '../components/EmptyState'
import { Alert, Calendar, Refresh, Spinner } from '../components/Icons'
import { PageContainer } from '../components/Page'
import { Skeleton } from '../components/Skeleton'
import { competitionName, competitionRank } from '../lib/competitions'
import { addDays, formatWeekday, localISODate } from '../lib/format'
import { CompetitionRail, type RailItem } from '../features/matches/CompetitionRail'
import { DayStrip, type Day } from '../features/matches/DayStrip'
import { MatchRow } from '../features/matches/MatchRow'

const WINDOW = 7
const longDayFmt = new Intl.DateTimeFormat(undefined, { weekday: 'long', day: 'numeric', month: 'long' })

/** Matches (/): day strip, Competition filter, Matches grouped by Competition. URL: ?day=YYYY-MM-DD&c=CODE */
export function MatchesPage() {
  const [params, setParams] = useSearchParams()
  const now = useNow(60_000)

  const today = useMemo(() => {
    const d = new Date(now)
    d.setHours(0, 0, 0, 0)
    return d
  }, [now])
  const todayKey = localISODate(today)
  const selectedComp = params.get('c')

  // Fetch the whole window once (one day of slack each side for time zones); filter client-side.
  const from = localISODate(addDays(today, -WINDOW - 1))
  const to = localISODate(addDays(today, WINDOW + 1))
  const matchesQ = useMatches(from, to)
  const competitionsQ = useCompetitions()
  const sync = useSyncMatches()

  const byDay = useMemo(() => {
    const map = new Map<string, UpcomingMatch[]>()
    for (const m of matchesQ.data ?? []) {
      const key = localISODate(new Date(m.kickoff))
      const list = map.get(key)
      if (list) list.push(m)
      else map.set(key, [m])
    }
    return map
  }, [matchesQ.data])

  const days: Day[] = useMemo(
    () =>
      Array.from({ length: WINDOW * 2 + 1 }, (_, i) => {
        const date = addDays(today, i - WINDOW)
        const key = localISODate(date)
        return { key, date, count: byDay.get(key)?.length ?? 0 }
      }),
    [today, byDay],
  )

  // No ?day= in the URL: open on today, or on the first upcoming day that has Matches.
  const firstDayWithMatches = days.find((d) => d.key >= todayKey && d.count > 0)?.key
  const selectedDay = params.get('day') ?? (byDay.has(todayKey) ? todayKey : (firstDayWithMatches ?? todayKey))

  const dayMatches = byDay.get(selectedDay) ?? []

  const railItems: RailItem[] = useMemo(() => {
    const names = new Map((competitionsQ.data ?? []).map((c) => [c.code, c.name]))
    const counts = new Map<string, number>()
    for (const m of dayMatches) counts.set(m.competition, (counts.get(m.competition) ?? 0) + 1)
    const codes = new Set([...names.keys(), ...counts.keys()])
    return [...codes]
      .map((code) => ({ code, name: names.get(code), count: counts.get(code) ?? 0 }))
      .sort((a, b) => competitionRank(a.code) - competitionRank(b.code) || a.code.localeCompare(b.code))
  }, [competitionsQ.data, dayMatches])

  const groups = useMemo(() => {
    const filtered = selectedComp ? dayMatches.filter((m) => m.competition === selectedComp) : dayMatches
    const map = new Map<string, UpcomingMatch[]>()
    for (const m of filtered) {
      const list = map.get(m.competition)
      if (list) list.push(m)
      else map.set(m.competition, [m])
    }
    return [...map.entries()]
      .sort(([a], [b]) => competitionRank(a) - competitionRank(b) || a.localeCompare(b))
      .map(([code, list]) => ({
        code,
        name: railItems.find((r) => r.code === code)?.name,
        matches: [...list].sort((a, b) => a.kickoff.localeCompare(b.kickoff)),
      }))
  }, [dayMatches, selectedComp, railItems])

  const nextDayWithMatches = days.find((d) => d.key > selectedDay && d.count > 0)

  const update = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params)
    for (const [k, v] of Object.entries(patch)) {
      if (v === null) next.delete(k)
      else next.set(k, v)
    }
    setParams(next, { replace: true })
  }

  const runSync = () => {
    sync.mutate(undefined, {
      onSuccess: (reports) => {
        const stored = reports.reduce((n, r) => n + r.stored, 0)
        const unmapped = reports.reduce((n, r) => n + r.unmapped.length, 0)
        toast.success(`Synced ${reports.length} ${reports.length === 1 ? 'Competition' : 'Competitions'}`, {
          description: `${stored} Matches stored${unmapped ? ` · ${unmapped} team ${unmapped === 1 ? 'name' : 'names'} not matched` : ''}`,
        })
      },
      onError: (err) => toast.error('Sync failed', { description: err.message }),
    })
  }

  const syncButton = (
    <Button size="sm" onClick={runSync} disabled={sync.isPending} aria-busy={sync.isPending}>
      {sync.isPending ? <Spinner className="size-3.5" /> : <Refresh className="size-3.5" />}
      {sync.isPending ? 'Syncing…' : 'Sync'}
    </Button>
  )

  const selectedDate = days.find((d) => d.key === selectedDay)?.date ?? new Date(`${selectedDay}T00:00:00`)

  return (
    <PageContainer className="pt-0 sm:pt-0">
      {/* sticky day strip */}
      <div className="sticky top-14 z-20 -mx-4 border-b border-line bg-canvas/85 px-4 pt-3 pb-2 backdrop-blur-md sm:-mx-6 sm:px-6">
        <DayStrip days={days} selected={selectedDay} today={todayKey} onSelect={(key) => update({ day: key })} />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-[13rem_minmax(0,1fr)] lg:gap-6">
        <aside className="min-w-0 lg:sticky lg:top-[8.5rem] lg:self-start">
          <CompetitionRail
            items={railItems}
            total={dayMatches.length}
            selected={selectedComp}
            onSelect={(code) => update({ c: code })}
          />
        </aside>

        <section className="min-w-0" aria-labelledby="matches-heading">
          <div className="mb-3 flex items-center justify-between gap-3">
            <h1 id="matches-heading" className="min-w-0 text-title text-pretty font-semibold tracking-tight">
              {selectedDay === todayKey ? 'Today' : longDayFmt.format(selectedDate)}
              {selectedComp && (
                <span className="font-normal text-fg-muted"> · {competitionName(selectedComp, railItems.find((r) => r.code === selectedComp)?.name)}</span>
              )}
            </h1>
            {/* the no-Matches-at-all empty state carries its own Sync */}
            {!(matchesQ.isSuccess && matchesQ.data.length === 0) && syncButton}
          </div>

          {matchesQ.isPending ? (
            <MatchesSkeleton />
          ) : matchesQ.isError ? (
            <Card>
              <EmptyState
                icon={<Alert />}
                title="Couldn’t load Matches"
                action={
                  <Button size="sm" onClick={() => void matchesQ.refetch()}>
                    Try again
                  </Button>
                }
              >
                {matchesQ.error.message}. Is <code className="text-fg">predict serve</code> running?
              </EmptyState>
            </Card>
          ) : (matchesQ.data?.length ?? 0) === 0 ? (
            <Card>
              <EmptyState icon={<Calendar />} title="No upcoming Matches yet" action={syncButton}>
                Sync fetches the fixtures for every Competition.
              </EmptyState>
            </Card>
          ) : groups.length === 0 ? (
            <Card>
              <EmptyState
                icon={<Calendar />}
                title={`No Matches ${selectedComp ? 'in this Competition ' : ''}${selectedDay === todayKey ? 'today' : `on ${formatWeekday(selectedDate)} ${selectedDate.getDate()}`}`}
                action={
                  nextDayWithMatches ? (
                    <Button size="sm" onClick={() => update({ day: nextDayWithMatches.key, c: null })}>
                      Next Matches: {longDayFmt.format(nextDayWithMatches.date)}
                    </Button>
                  ) : undefined
                }
              />
            </Card>
          ) : (
            <div className={`flex flex-col gap-3 transition-opacity duration-150 ${matchesQ.isPlaceholderData ? 'opacity-60' : ''}`}>
              {groups.map((g) => (
                <Card key={g.code}>
                  <h2 className="flex h-11 items-center gap-2 border-b border-line px-3 text-body-sm font-semibold sm:px-4">
                    <CompetitionBadge code={g.code} name={g.name} variant="full" />
                    <span className="ms-auto text-caption font-medium text-fg-subtle tabular-nums">{g.matches.length}</span>
                  </h2>
                  <ul className="divide-y divide-line">
                    {g.matches.map((m) => (
                      <MatchRow key={`${m.competition}-${m.source_match_id}`} match={m} now={now} />
                    ))}
                  </ul>
                </Card>
              ))}
            </div>
          )}
        </section>
      </div>
    </PageContainer>
  )
}

function Card({ children }: { children: ReactNode }) {
  return <div className="rounded-xl bg-surface ring-1 ring-line">{children}</div>
}

function MatchesSkeleton() {
  return (
    <div className="flex flex-col gap-3" aria-busy="true" aria-label="Loading Matches">
      {[4, 3].map((rows, g) => (
        <Card key={g}>
          <div className="flex h-11 items-center gap-2 border-b border-line px-4">
            <Skeleton className="h-5 w-8" />
            <Skeleton className="h-3.5 w-32" />
          </div>
          {Array.from({ length: rows }, (_, i) => (
            <div key={i} className="flex items-center gap-3 border-b border-line px-4 py-3 last:border-0">
              <Skeleton className="h-3.5 w-10" />
              <div className="flex flex-1 flex-col gap-2">
                <Skeleton className="h-3.5 w-36" />
                <Skeleton className="h-3.5 w-28" />
              </div>
              <Skeleton className="h-8 w-24 rounded-lg" />
            </div>
          ))}
        </Card>
      ))}
    </div>
  )
}

/** Current time, refreshed every `interval` ms (drives "Live" labels and the day window). */
function useNow(interval: number) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), interval)
    return () => window.clearInterval(id)
  }, [interval])
  return now
}
