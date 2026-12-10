import { useEffect, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { usePaperAccounts, usePaperMissed } from '../api/queries'
import type { PaperAccountSummary, PaperSort } from '../api/types'
import { Button } from '../components/Button'
import { EmptyState } from '../components/EmptyState'
import { Alert, ArrowDown, Check, ChevronDown, ChevronUpDown } from '../components/Icons'
import { PageContainer } from '../components/Page'
import { Skeleton } from '../components/Skeleton'
import { TBody, THead, Table, Td, Th, Tr } from '../components/Table'
import { Pagination } from '../features/history/parts'
import { HeadlineBadge, PassMark, Signed, StrategyChips } from '../features/paper/bits'
import { formatCount, formatInr, formatSignedInr, formatSignedRatio } from '../features/paper/format'
import { PAPER_MARKETS, TIME_POINTS, timePointLabel } from '../features/paper/labels'
import { MissedPanel } from '../features/paper/MissedPanel'
import { pct } from '../lib/format'
import { paths } from '../lib/paths'

const PAGE_SIZE = 50
const SORTS = ['roi', 'profit', 'bets', 'clv', 'bankroll'] as const
const SORT_LABEL: Record<PaperSort, string> = {
  roi: 'ROI',
  profit: 'profit',
  bets: 'bets',
  clv: 'mean CLV',
  bankroll: 'Bankroll',
}

/** Paper leaderboard (/paper). Headline only by default. URL: ?h=0&tp=T60M&m=match_result&min=10&sort=profit&page=N */
export function PaperPage() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const headlineOnly = params.get('h') !== '0'
  const timePoint = known(TIME_POINTS, params.get('tp'))
  const market = known(PAPER_MARKETS.map(([id]) => id), params.get('m'))
  const sort = known(SORTS, params.get('sort')) ?? 'roi'
  const minBets = positiveInt(params.get('min'))
  const page = Math.max(1, Number.parseInt(params.get('page') ?? '1', 10) || 1)

  const update = (patch: Record<string, string | null>) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        for (const [k, v] of Object.entries(patch)) {
          if (v === null) next.delete(k)
          else next.set(k, v)
        }
        if (!('page' in patch)) next.delete('page')
        return next
      },
      { replace: true },
    )

  const listQ = usePaperAccounts({
    headline: headlineOnly,
    time_point: timePoint ?? undefined,
    market: market ?? undefined,
    min_bets: minBets ?? undefined,
    sort,
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  })
  const missedQ = usePaperMissed(7)

  const total = listQ.data?.total ?? 0
  const items = listQ.data?.items ?? []
  const narrowed = timePoint !== null || market !== null || minBets !== null

  useEffect(() => {
    const prev = document.title
    document.title = 'Paper · predict'
    return () => {
      document.title = prev
    }
  }, [])

  useEffect(() => {
    if (listQ.data && items.length === 0 && total > 0 && page > 1) {
      update({ page: String(Math.ceil(total / PAGE_SIZE)) })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [listQ.data, page])

  const clear = () => update({ h: null, tp: null, m: null, min: null, sort: null, page: null })
  const showClear = narrowed || !headlineOnly || sort !== 'roi'
  const setSort = (key: PaperSort) => {
    if (key !== sort) update({ sort: key === 'roi' ? null : key })
  }

  return (
    <PageContainer>
      <header className="mb-5">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h1 className="text-display font-semibold tracking-tight text-balance">Paper</h1>
          {listQ.data && total > 0 && (
            <p className="text-body-sm text-fg-muted tabular-nums">
              <span className="font-medium text-fg">{formatCount(total)}</span>{' '}
              {total === 1 ? 'Paper Account' : 'Paper Accounts'}
            </p>
          )}
        </div>
        <p className="mt-2 max-w-[65ch] text-body-sm text-pretty text-fg-muted">
          Pretend Paper Bets on Paper Accounts, each starting at {formatInr(10_000)}. No real money. A dash means that
          number doesn’t exist yet.
        </p>
      </header>

      <div className="mb-4">
        <MissedPanel
          data={missedQ.data}
          isPending={missedQ.isPending}
          isError={missedQ.isError}
          onRetry={() => void missedQ.refetch()}
        />
      </div>

      <div role="search" aria-label="Filter Paper Accounts" className="mb-4 flex flex-wrap items-center gap-2">
        <button
          type="button"
          aria-pressed={headlineOnly}
          onClick={() => update({ h: headlineOnly ? '0' : null })}
          className={`pressable inline-flex h-9 shrink-0 items-center gap-2 rounded-[10px] bg-surface px-3 text-body-sm ring-1 ring-inset ${
            headlineOnly ? 'font-semibold text-fg ring-line-strong' : 'font-medium text-fg-muted ring-line hover:text-fg'
          }`}
        >
          <span className="grid size-4 shrink-0 place-items-center" aria-hidden="true">
            {headlineOnly ? (
              <Check className="size-3.5 text-accent-fg" />
            ) : (
              <span className="size-3.5 rounded-[4px] ring-1 ring-line-strong ring-inset" />
            )}
          </span>
          Headline only
        </button>
        <FilterSelect
          id="paper-time-point"
          label="Time Point"
          value={timePoint ?? ''}
          onChange={(v) => update({ tp: v || null })}
          className="w-full min-[480px]:w-44"
        >
          <option value="">Any Time Point</option>
          {TIME_POINTS.map((tp) => (
            <option key={tp} value={tp}>
              {timePointLabel(tp)}
            </option>
          ))}
        </FilterSelect>
        <FilterSelect
          id="paper-market"
          label="Market"
          value={market ?? ''}
          onChange={(v) => update({ m: v || null })}
          className="w-full min-[480px]:w-52"
        >
          <option value="">Any Market</option>
          {PAPER_MARKETS.map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </FilterSelect>
        <label
          htmlFor="paper-min-bets"
          className="flex h-9 w-full items-center gap-2 rounded-[10px] bg-surface px-3 ring-1 ring-line ring-inset min-[480px]:w-auto"
        >
          <span className="text-body-sm whitespace-nowrap text-fg-muted">Min bets</span>
          <input
            id="paper-min-bets"
            inputMode="numeric"
            autoComplete="off"
            value={minBets ?? ''}
            placeholder="0"
            onChange={(e) => {
              const raw = e.target.value.trim()
              if (raw === '') {
                update({ min: null })
                return
              }
              if (!/^\d+$/.test(raw)) return
              const n = Number.parseInt(raw, 10)
              update({ min: n === 0 ? null : String(n) })
            }}
            className="w-14 bg-transparent text-end text-base text-fg tabular-nums outline-none placeholder:text-fg-subtle sm:text-body"
          />
        </label>
        <FilterSelect
          id="paper-sort"
          label="Sort"
          value={sort}
          onChange={(v) => update({ sort: v === 'roi' ? null : v })}
          className="w-full min-[480px]:w-44"
        >
          <option value="roi">Sort by ROI</option>
          <option value="profit">Sort by profit</option>
          <option value="bets">Sort by bets</option>
          <option value="clv">Sort by mean CLV</option>
          <option value="bankroll">Sort by Bankroll</option>
        </FilterSelect>
        {showClear && !(listQ.data && items.length === 0) && (
          <Button variant="ghost" size="sm" onClick={clear} className="ms-auto">
            Clear filters
          </Button>
        )}
      </div>

      {listQ.isPending ? (
        <LoadingList />
      ) : listQ.isError ? (
        <div className="rounded-xl bg-surface ring-1 ring-line">
          <EmptyState
            icon={<Alert />}
            title="Couldn’t load Paper Accounts"
            action={
              <Button size="sm" onClick={() => void listQ.refetch()}>
                Try again
              </Button>
            }
          >
            {listQ.error.message}
          </EmptyState>
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl bg-surface ring-1 ring-line">
          {narrowed ? (
            <EmptyState
              title="No Paper Accounts match these filters"
              action={
                <Button size="sm" onClick={clear}>
                  Clear filters
                </Button>
              }
            >
              {headlineOnly ? 'No Headline account is in this slice.' : 'Nothing in this slice of the grid.'}
            </EmptyState>
          ) : headlineOnly ? (
            <EmptyState
              title="No Headline accounts yet"
              action={
                <Button size="sm" onClick={() => update({ h: '0' })}>
                  Show every account
                </Button>
              }
            >
              Headline Strategies are named before the experiment starts. If nothing is seeded yet, the grid is empty and every
              account would still be at {formatInr(10_000)}.
            </EmptyState>
          ) : (
            <EmptyState title="No Paper Accounts yet">
              They show up here once the experiment is seeded. Each one starts at {formatInr(10_000)}, with no Paper Bets.
            </EmptyState>
          )}
        </div>
      ) : (
        <div
          className={`min-w-0 transition-opacity duration-150 ${listQ.isPlaceholderData ? 'opacity-60' : ''}`}
          aria-busy={listQ.isPlaceholderData}
        >
          <div className="hidden md:block">
            <Table>
              <caption className="sr-only">Paper Accounts, highest {SORT_LABEL[sort]} first</caption>
              <THead>
                <tr>
                  <Th>Headline</Th>
                  <Th>Strategy</Th>
                  <PaperSortTh sortKey="bets" label="bets" current={sort} onSort={setSort} numeric>
                    Bets
                  </PaperSortTh>
                  <Th numeric>Settled</Th>
                  <Th numeric title="Won divided by won and lost">
                    Hit rate
                  </Th>
                  <PaperSortTh sortKey="roi" label="ROI" current={sort} onSort={setSort} numeric>
                    ROI
                  </PaperSortTh>
                  <PaperSortTh sortKey="profit" label="profit" current={sort} onSort={setSort} numeric>
                    Profit ₹
                  </PaperSortTh>
                  <PaperSortTh sortKey="bankroll" label="Bankroll" current={sort} onSort={setSort} numeric>
                    Bankroll ₹
                  </PaperSortTh>
                  <PaperSortTh sortKey="clv" label="mean CLV" current={sort} onSort={setSort} numeric>
                    Mean CLV
                  </PaperSortTh>
                  <Th numeric title="Largest fall from a peak Bankroll">
                    Max drawdown
                  </Th>
                  <Th align="center" title="Month-1 pass mark, Headline Strategies only">
                    Pass
                  </Th>
                </tr>
              </THead>
              <TBody>
                {items.map((a) => (
                  <AccountRow key={a.account_id} account={a} onOpen={(id) => navigate(paths.paperAccount(id))} />
                ))}
              </TBody>
            </Table>
          </div>

          <ul className="flex flex-col gap-2 md:hidden">
            {items.map((a) => (
              <AccountCard key={a.account_id} account={a} />
            ))}
          </ul>

          <Pagination page={page} pageSize={PAGE_SIZE} total={total} onPage={(p) => update({ page: String(p) })} />
        </div>
      )}
    </PageContainer>
  )
}

function AccountRow({ account, onOpen }: { account: PaperAccountSummary; onOpen: (id: number) => void }) {
  const name = account.headline ?? `Account ${formatCount(account.account_id)}`
  return (
    <Tr interactive onClick={() => onOpen(account.account_id)}>
      <Td className="whitespace-nowrap">
        <Link
          to={paths.paperAccount(account.account_id)}
          onClick={(e) => e.stopPropagation()}
          aria-label={name}
          className="inline-flex items-center gap-2"
        >
          <HeadlineBadge name={account.headline} />
          {!account.headline && (
            <span className="text-caption text-fg-muted tabular-nums">#{formatCount(account.account_id)}</span>
          )}
        </Link>
      </Td>
      <Td className="max-w-80 py-2">
        <StrategyChips strategy={account.strategy} compact />
      </Td>
      <Td numeric>{formatCount(account.bets)}</Td>
      <Td numeric className="text-fg-muted">
        {formatCount(account.settled)}
      </Td>
      <Td numeric>{pct(account.hit_rate, 1)}</Td>
      <Td numeric>
        <Signed value={account.roi} format={formatSignedRatio} />
      </Td>
      <Td numeric className="whitespace-nowrap">
        <Signed value={account.profit} format={formatSignedInr} />
      </Td>
      <Td numeric className="whitespace-nowrap">
        <Signed value={account.bankroll} format={formatInr} tone="bankroll" start={account.start} />
      </Td>
      <Td numeric>
        <Signed value={account.mean_clv} format={formatSignedRatio} />
      </Td>
      <Td numeric className="whitespace-nowrap">
        <Signed value={account.max_drawdown} format={formatInr} tone="drawdown" />
      </Td>
      <Td align="center">
        <PassMark passes={account.passes} headline={account.headline} />
      </Td>
    </Tr>
  )
}

function AccountCard({ account }: { account: PaperAccountSummary }) {
  return (
    <li>
      <Link
        to={paths.paperAccount(account.account_id)}
        className="flex flex-col gap-3 rounded-xl bg-surface p-3 ring-1 ring-line transition-colors duration-150 hover:bg-hover"
      >
        <div className="flex items-center justify-between gap-3">
          <span className="inline-flex min-w-0 items-center gap-2">
            <HeadlineBadge name={account.headline} />
            {!account.headline && (
              <span className="text-caption text-fg-muted tabular-nums">#{formatCount(account.account_id)}</span>
            )}
          </span>
          <PassMark passes={account.passes} headline={account.headline} />
        </div>
        <StrategyChips strategy={account.strategy} compact />
        <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-body-sm">
          <CardStat label="ROI">
            <Signed value={account.roi} format={formatSignedRatio} />
          </CardStat>
          <CardStat label="Profit">
            <Signed value={account.profit} format={formatSignedInr} />
          </CardStat>
          <CardStat label="Hit rate">
            <span className="tabular-nums">{pct(account.hit_rate, 1)}</span>
          </CardStat>
          <CardStat label="Mean CLV">
            <Signed value={account.mean_clv} format={formatSignedRatio} />
          </CardStat>
          <CardStat label="Bets">
            <span className="tabular-nums">{formatCount(account.bets)}</span>
          </CardStat>
          <CardStat label="Settled">
            <span className="tabular-nums">{formatCount(account.settled)}</span>
          </CardStat>
          <CardStat label="Bankroll">
            <Signed value={account.bankroll} format={formatInr} tone="bankroll" start={account.start} />
          </CardStat>
          <CardStat label="Max drawdown">
            <Signed value={account.max_drawdown} format={formatInr} tone="drawdown" />
          </CardStat>
        </dl>
      </Link>
    </li>
  )
}

function CardStat({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-caption text-fg-subtle">{label}</dt>
      <dd className="font-medium">{children}</dd>
    </div>
  )
}

function PaperSortTh({
  sortKey,
  label,
  current,
  onSort,
  numeric,
  children,
}: {
  sortKey: PaperSort
  label: string
  current: PaperSort
  onSort: (key: PaperSort) => void
  numeric?: boolean
  children: ReactNode
}) {
  const active = current === sortKey
  const Icon = active ? ArrowDown : ChevronUpDown
  return (
    <th
      scope="col"
      aria-sort={active ? 'descending' : 'none'}
      className={`h-9 px-1.5 font-medium whitespace-nowrap ${numeric ? 'text-end' : 'text-start'}`}
    >
      <button
        type="button"
        onClick={() => onSort(sortKey)}
        title={active ? `Sorted by ${label}, highest first` : `Sort by ${label}, highest first`}
        className={`inline-flex h-7 items-center gap-1 rounded-md px-1.5 transition-colors duration-150 hover:bg-hover hover:text-fg ${numeric ? 'flex-row-reverse' : ''} ${active ? 'text-fg' : ''}`}
      >
        {children}
        <Icon className={`size-3.5 ${active ? '' : 'opacity-50'}`} />
      </button>
    </th>
  )
}

function FilterSelect({
  id,
  label,
  value,
  onChange,
  className = '',
  children,
}: {
  id: string
  label: string
  value: string
  onChange: (value: string) => void
  className?: string
  children: ReactNode
}) {
  return (
    <div className={`relative ${className}`}>
      <label htmlFor={id} className="sr-only">
        {label}
      </label>
      <select
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-9 w-full cursor-pointer appearance-none rounded-[10px] bg-surface ps-3 pe-9 text-base text-fg ring-1 ring-line ring-inset transition-shadow duration-150 hover:ring-line-strong focus-visible:outline-2 focus-visible:outline-offset-0 sm:text-body"
      >
        {children}
      </select>
      <ChevronDown className="pointer-events-none absolute end-3 top-1/2 size-3.5 -translate-y-1/2 text-fg-subtle" />
    </div>
  )
}

function LoadingList() {
  return (
    <div aria-busy="true" aria-label="Loading Paper Accounts">
      <div className="hidden overflow-hidden rounded-xl bg-surface ring-1 ring-line md:block">
        <div className="h-9 border-b border-line" />
        {Array.from({ length: 8 }, (_, i) => (
          <div key={i} className="flex h-12 items-center gap-4 border-b border-line px-3 last:border-b-0">
            <Skeleton className="h-6 w-8 rounded-md" />
            <Skeleton className="h-6 w-56 rounded-full" />
            <Skeleton className="ms-auto h-3.5 w-48" />
          </div>
        ))}
      </div>
      <div className="flex flex-col gap-2 md:hidden">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-48 rounded-xl" />
        ))}
      </div>
    </div>
  )
}

function known<T extends string>(options: readonly T[], value: string | null): T | null {
  if (value === null) return null
  return options.includes(value as T) ? (value as T) : null
}

function positiveInt(value: string | null): number | null {
  if (!value) return null
  const n = Number.parseInt(value, 10)
  return Number.isFinite(n) && n > 0 ? n : null
}
