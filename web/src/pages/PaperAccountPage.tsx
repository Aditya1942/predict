import { useEffect, type ReactNode } from 'react'
import { Link, useParams } from 'react-router'
import { ApiError } from '../api/client'
import { usePaperAccount } from '../api/queries'
import type { PaperAccountDetail, PaperBet, PaperLeg } from '../api/types'
import { Button, buttonClass } from '../components/Button'
import { EmptyState } from '../components/EmptyState'
import { Alert, ChevronLeft } from '../components/Icons'
import { PageContainer } from '../components/Page'
import { Skeleton } from '../components/Skeleton'
import { TBody, THead, Table, Td, Th, Tr } from '../components/Table'
import { BankrollChart } from '../features/paper/BankrollChart'
import { PassMark, Signed, StrategyChips } from '../features/paper/bits'
import { DASH, closingLineValue, formatCount, formatInr, formatPrice, formatSignedInr, formatSignedRatio } from '../features/paper/format'
import { answerLabel, formatPriceAge, marketLabel, matchParts, timePointLabel } from '../features/paper/labels'
import { formatDateTime, pct } from '../lib/format'
import { paths } from '../lib/paths'

const AGES = [
  ['<60m', 'Under 60 min'],
  ['60-180m', '60–180 min'],
  ['>180m', 'Over 180 min'],
] as const

const BET_COLUMNS = 11

/** One Paper Account (/paper/:id): Bankroll curve, ROI by Price Age, and the Paper Bets. */
export function PaperAccountPage() {
  const { id } = useParams()
  const q = usePaperAccount(id)
  const account = q.data

  useEffect(() => {
    const prev = document.title
    const label = account?.headline ?? (id ? `Account ${id}` : 'Paper')
    document.title = `${label} · Paper`
    return () => {
      document.title = prev
    }
  }, [account?.headline, id])

  if (q.isPending) return <LoadingAccount />

  if (q.isError || !account) {
    const notFound = q.error instanceof ApiError && q.error.status === 404
    return (
      <PageContainer>
        <BackLink />
        <div className="mt-6 rounded-xl bg-surface ring-1 ring-line">
          <EmptyState
            icon={<Alert />}
            title={notFound ? 'This Paper Account doesn’t exist' : 'Couldn’t load this Paper Account'}
            action={
              notFound ? (
                <Link to={paths.paper()} className={buttonClass('secondary', 'sm')}>
                  Back to Paper
                </Link>
              ) : (
                <Button size="sm" onClick={() => void q.refetch()}>
                  Try again
                </Button>
              )
            }
          >
            {notFound ? 'Check the link, or pick an account from the leaderboard.' : q.error instanceof Error ? q.error.message : null}
          </EmptyState>
        </div>
      </PageContainer>
    )
  }

  const counted = account.paper_bets.filter((b) => !b.replay)
  const open = counted.filter((b) => b.status === 'open').length
  const unsettled = account.curve.length <= 1

  return (
    <PageContainer className="flex flex-col gap-8">
      <header className="flex min-w-0 flex-col gap-4">
        <BackLink />
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="min-w-0">
            <p className="mb-1 text-caption font-medium tracking-[0.05em] text-fg-subtle uppercase">
              {account.headline ? `Headline · Account ${formatCount(account.account_id)}` : 'Lead'}
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="text-display font-semibold tracking-tight text-balance">
                {account.headline ?? `Account ${formatCount(account.account_id)}`}
              </h1>
              <span className="inline-flex items-center gap-2 text-body-sm font-medium">
                {account.headline && <PassMark passes={account.passes} headline={account.headline} labelled={false} />}
                <PassWords account={account} />
              </span>
            </div>
            <p className="mt-2 max-w-[65ch] text-body-sm text-pretty text-fg-muted">
              {account.headline
                ? 'Month 1 passes with at least 100 settled Paper Bets, ROI above 0, and mean CLV above 0.'
                : 'Leads are not scored on the pass mark. Only a Headline Strategy’s results count as evidence.'}
            </p>
          </div>
        </div>
        <StrategyChips strategy={account.strategy} />
        {!account.strategy && <p className="text-body-sm break-all text-fg-muted">{account.strategy_id}</p>}
        {account.bust_at && (
          <p className="text-body-sm text-danger">
            Stopped {formatDateTime(account.bust_at)}. The Bankroll could not cover the next Stake.
          </p>
        )}
        <dl className="grid grid-cols-2 gap-x-6 gap-y-4 rounded-xl bg-surface px-4 py-4 ring-1 ring-line sm:grid-cols-4">
          <Stat label="Bankroll" hint={`Started at ${formatInr(account.start)}`}>
            <Signed value={account.bankroll} format={formatInr} tone="bankroll" start={account.start} />
          </Stat>
          <Stat label="Profit" hint={account.staked > 0 ? `On ${formatInr(account.staked)} staked` : 'Nothing settled yet'}>
            <Signed value={account.profit} format={formatSignedInr} />
          </Stat>
          <Stat label="ROI">
            <Signed value={account.roi} format={formatSignedRatio} />
          </Stat>
          <Stat label="Hit rate" hint={account.settled > 0 ? `${formatCount(account.won)} won · ${formatCount(account.lost)} lost` : 'No decided bets'}>
            <span className="tabular-nums">{pct(account.hit_rate, 1)}</span>
          </Stat>
          <Stat label="Mean CLV">
            <Signed value={account.mean_clv} format={formatSignedRatio} />
          </Stat>
          <Stat label="Max drawdown">
            <Signed value={account.max_drawdown} format={formatInr} tone="drawdown" />
          </Stat>
          <Stat label="Bets" hint={open > 0 ? `${formatCount(open)} still open` : counted.length === 0 ? 'Waiting for a Time Point' : undefined}>
            <span className="tabular-nums">{formatCount(counted.length)}</span>
          </Stat>
          <Stat label="Settled" hint={settledHint(account)}>
            <span className="tabular-nums">{formatCount(account.settled)}</span>
          </Stat>
        </dl>
      </header>

      <section aria-labelledby="paper-bankroll" className="min-w-0 rounded-xl bg-surface p-4 ring-1 ring-line sm:p-5">
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <h2 id="paper-bankroll" className="text-body font-semibold tracking-tight">
            Bankroll
          </h2>
          <p className="text-caption text-fg-subtle">After each settled Paper Bet</p>
        </div>
        <BankrollChart points={account.curve} start={account.start} />
        {unsettled && (
          <p className="mt-3 max-w-[65ch] text-body-sm text-pretty text-fg-muted">
            {account.paper_bets.length === 0
              ? `The line stays on the ${formatInr(account.start)} start until a Paper Bet settles.`
              : 'Open Paper Bets are listed below. The line moves when one settles.'}
          </p>
        )}
      </section>

      <section aria-labelledby="paper-price-age" className="min-w-0 rounded-xl bg-surface p-4 ring-1 ring-line sm:p-5">
        <div className="mb-4 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <h2 id="paper-price-age" className="text-body font-semibold tracking-tight">
            ROI by Price Age
          </h2>
          <p className="text-caption text-fg-subtle">How old the Price was when the Paper Bet took it</p>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          {AGES.map(([key, label]) => (
            <div key={key} className="min-w-0 rounded-lg bg-surface-raised px-3 py-3">
              <p className="text-caption font-medium tracking-[0.05em] text-fg-subtle uppercase">{label}</p>
              <p className="mt-1 text-title font-semibold">
                <Signed value={account.roi_by_price_age[key]} format={formatSignedRatio} />
              </p>
            </div>
          ))}
        </div>
      </section>

      <section aria-labelledby="paper-bets" className="flex min-w-0 flex-col gap-3">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <h2 id="paper-bets" className="text-body font-semibold tracking-tight">
            Paper Bets
          </h2>
          {account.paper_bets.length > 0 && (
            <p className="text-caption text-fg-subtle tabular-nums">{formatCount(account.paper_bets.length)} newest first</p>
          )}
        </div>
        {account.paper_bets.length === 0 ? (
          <div className="rounded-xl bg-surface ring-1 ring-line">
            <EmptyState title="No Paper Bets yet">
              This account places one when its Time Point finds a Price that qualifies. Until then the Bankroll stays at{' '}
              {formatInr(account.start)}.
            </EmptyState>
          </div>
        ) : (
          <>
            <div className="hidden md:block">
              <Table>
                <caption className="sr-only">Paper Bets, newest first</caption>
                <THead>
                  <tr>
                    <Th>Placed</Th>
                    <Th>Match</Th>
                    <Th>Time Point</Th>
                    <Th>Answer</Th>
                    <Th numeric>Price</Th>
                    <Th>Bookmaker</Th>
                    <Th numeric>Price Age</Th>
                    <Th numeric>Stake</Th>
                    <Th>Status</Th>
                    <Th numeric>Payout</Th>
                    <Th numeric title="Closing Price and closing line value">
                      Close / CLV
                    </Th>
                  </tr>
                </THead>
                <TBody>
                  {account.paper_bets.map((bet, i) => (
                    <BetRows key={bet.id ?? `${bet.placed_at}-${i}`} bet={bet} />
                  ))}
                </TBody>
              </Table>
            </div>
            <ul className="flex flex-col gap-2 md:hidden">
              {account.paper_bets.map((bet, i) => (
                <BetCard key={bet.id ?? `${bet.placed_at}-${i}`} bet={bet} />
              ))}
            </ul>
          </>
        )}
      </section>
    </PageContainer>
  )
}

function PassWords({ account }: { account: PaperAccountDetail }) {
  if (!account.headline) return <span className="text-fg-muted">Not scored</span>
  return <span className={account.passes ? 'text-accent-fg' : 'text-fg-muted'}>{account.passes ? 'Passes' : 'Not yet'}</span>
}

function settledHint(account: PaperAccountDetail): string {
  if (account.settled === 0) return 'Nothing settled yet'
  const parts = [`${formatCount(account.won)} won`, `${formatCount(account.lost)} lost`]
  if (account.void > 0) parts.push(`${formatCount(account.void)} void`)
  return parts.join(' · ')
}

function Stat({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-caption font-medium tracking-[0.05em] text-fg-subtle uppercase">{label}</dt>
      <dd className="mt-1 text-title font-semibold">{children}</dd>
      {hint && <p className="mt-0.5 text-caption text-pretty text-fg-subtle">{hint}</p>}
    </div>
  )
}

function BackLink() {
  return (
    <Link
      to={paths.paper()}
      className="pressable inline-flex h-8 w-fit items-center gap-1 rounded-lg pe-2 ps-1 text-body-sm font-medium text-fg-muted hover:bg-hover hover:text-fg"
    >
      <ChevronLeft className="size-3.5" />
      Paper
    </Link>
  )
}

function Status({ status }: { status: string }) {
  const label = status === 'won' ? 'Won' : status === 'lost' ? 'Lost' : status === 'void' ? 'Void' : status === 'open' ? 'Open' : status
  const cls = status === 'won' ? 'text-accent-fg' : status === 'lost' ? 'text-danger' : 'text-fg-muted'
  return <span className={`font-medium ${cls}`}>{label}</span>
}

function ReplayTag() {
  return (
    <span title="Replayed Paper Bets are not Headline evidence" className="text-caption font-medium text-fg-subtle">
      Replay
    </span>
  )
}

function CloseCell({ bet }: { bet: PaperBet }) {
  const clv = closingLineValue(bet.price, bet.closing_price)
  if (bet.closing_price === null && clv === null) return <span className="text-fg-subtle">{DASH}</span>
  return (
    <span className="inline-flex flex-col items-end gap-0.5">
      <span className="tabular-nums">{formatPrice(bet.closing_price)}</span>
      <Signed value={clv} format={formatSignedRatio} />
    </span>
  )
}

function BetRows({ bet }: { bet: PaperBet }) {
  const match = matchParts(bet.match_key)
  return (
    <>
      <Tr>
        <Td className="whitespace-nowrap tabular-nums">{formatDateTime(bet.placed_at)}</Td>
        <Td>
          <div className="max-w-64 min-w-0">
            <p className={`font-medium ${match.secondary ? '' : 'break-all'}`} title={bet.match_key}>
              {match.primary}
            </p>
            {match.secondary && <p className="text-caption text-fg-subtle">{match.secondary}</p>}
          </div>
        </Td>
        <Td className="whitespace-nowrap">{timePointLabel(bet.time_point)}</Td>
        <Td className="whitespace-nowrap">{answerLabel(bet.market, bet.answer)}</Td>
        <Td numeric>{formatPrice(bet.price)}</Td>
        <Td className="max-w-36 whitespace-nowrap">{bet.bookmaker}</Td>
        <Td numeric>{formatPriceAge(bet.price_age_s)}</Td>
        <Td numeric className="whitespace-nowrap">
          {formatInr(bet.stake)}
        </Td>
        <Td className="whitespace-nowrap">
          <span className="inline-flex items-center gap-2">
            <Status status={bet.status} />
            {bet.replay && <ReplayTag />}
          </span>
        </Td>
        <Td numeric className="whitespace-nowrap">
          {bet.payout === null ? <span className="text-fg-subtle">{DASH}</span> : formatInr(bet.payout)}
        </Td>
        <Td numeric>
          <CloseCell bet={bet} />
        </Td>
      </Tr>
      {bet.market === 'accumulator' && (
        <tr>
          <Td colSpan={BET_COLUMNS} className="bg-surface-raised py-3">
            <p className="mb-2 text-caption font-medium tracking-[0.05em] text-fg-subtle uppercase">Legs</p>
            <Legs legs={bet.legs} />
          </Td>
        </tr>
      )}
    </>
  )
}

function BetCard({ bet }: { bet: PaperBet }) {
  const match = matchParts(bet.match_key)
  const clv = closingLineValue(bet.price, bet.closing_price)
  return (
    <li className="rounded-xl bg-surface p-3 ring-1 ring-line">
      <div className="flex items-baseline justify-between gap-3">
        <p className="text-caption text-fg-subtle tabular-nums">{formatDateTime(bet.placed_at)}</p>
        <span className="inline-flex items-center gap-2">
          <Status status={bet.status} />
          {bet.replay && <ReplayTag />}
        </span>
      </div>
      <p className={`mt-1 font-medium ${match.secondary ? '' : 'break-all'}`} title={bet.match_key}>
        {match.primary}
      </p>
      {match.secondary && <p className="text-caption text-fg-subtle">{match.secondary}</p>}
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-body-sm">
        <Field label="Time Point">{timePointLabel(bet.time_point)}</Field>
        <Field label="Answer">{answerLabel(bet.market, bet.answer)}</Field>
        <Field label="Price">
          <span className="tabular-nums">{formatPrice(bet.price)}</span>
        </Field>
        <Field label="Bookmaker">{bet.bookmaker}</Field>
        <Field label="Price Age">{formatPriceAge(bet.price_age_s)}</Field>
        <Field label="Stake">
          <span className="tabular-nums">{formatInr(bet.stake)}</span>
        </Field>
        <Field label="Payout">
          {bet.payout === null ? <span className="text-fg-subtle">{DASH}</span> : <span className="tabular-nums">{formatInr(bet.payout)}</span>}
        </Field>
        <Field label="Closing Price">
          <span className="tabular-nums">{formatPrice(bet.closing_price)}</span>
        </Field>
        <Field label="CLV">
          <Signed value={clv} format={formatSignedRatio} />
        </Field>
      </dl>
      {bet.market === 'accumulator' && (
        <div className="mt-3 border-t border-line pt-3">
          <p className="mb-2 text-caption font-medium tracking-[0.05em] text-fg-subtle uppercase">Legs</p>
          <Legs legs={bet.legs} />
        </div>
      )}
    </li>
  )
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-caption text-fg-subtle">{label}</dt>
      <dd className="break-words">{children}</dd>
    </div>
  )
}

function Legs({ legs }: { legs: PaperLeg[] }) {
  if (legs.length === 0) return <p className="text-body-sm text-fg-muted">No legs recorded.</p>
  return (
    <ol className="flex flex-col gap-1.5">
      {legs.map((leg, i) => {
        const match = matchParts(leg.match_key)
        return (
          <li key={`${leg.match_key}-${leg.market}-${leg.answer}-${i}`} className="flex min-w-0 flex-wrap items-baseline gap-x-2 gap-y-0.5 text-body-sm">
            <span className="text-caption text-fg-subtle tabular-nums">{i + 1}</span>
            <span className="min-w-0 font-medium break-words" title={leg.match_key}>
              {match.primary}
            </span>
            <span className="text-fg-muted">{marketLabel(leg.market)}</span>
            <span>{answerLabel(leg.market, leg.answer)}</span>
            <span className="tabular-nums">{formatPrice(leg.price)}</span>
            {leg.status ? <Status status={leg.status} /> : <span className="text-fg-subtle">{DASH}</span>}
          </li>
        )
      })}
    </ol>
  )
}

function LoadingAccount() {
  return (
    <PageContainer className="flex flex-col gap-6">
      <div aria-busy="true" aria-label="Loading Paper Account" className="flex flex-col gap-6">
        <Skeleton className="h-8 w-24" />
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-6 w-full max-w-lg rounded-full" />
        <Skeleton className="h-36 rounded-xl" />
        <Skeleton className="h-52 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
      </div>
    </PageContainer>
  )
}
