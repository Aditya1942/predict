import type { PaperStrategy } from '../../api/types'
import { formatDate, formatDateTime, formatWeekday, pct } from '../../lib/format'
import { formatSpan } from '../prediction/util'
import { formatInr } from './format'

export const TIME_POINTS = ['T24H', 'T3H', 'T60M', 'HT', 'M60', 'M75'] as const
export type TimePointId = (typeof TIME_POINTS)[number]

export const TIME_POINT_LABEL: Record<string, string> = {
  T24H: 'T−24h',
  T3H: 'T−3h',
  T60M: 'T−60m',
  HT: 'Half-time',
  M60: '60 min',
  M75: '75 min',
}

export const PAPER_MARKETS = [
  ['match_result', 'Match Result'],
  ['total_goals_1_5', 'Total Goals 1.5'],
  ['total_goals_2_5', 'Total Goals 2.5'],
] as const

export type PaperMarketId = (typeof PAPER_MARKETS)[number][0]

const MARKET_LABEL: Record<string, string> = {
  match_result: 'Match Result',
  total_goals_1_5: 'Total Goals 1.5',
  total_goals_2_5: 'Total Goals 2.5',
  accumulator: 'Accumulator',
}

const SIDE: Record<string, string> = {
  home: 'Home',
  draw: 'Draw',
  away: 'Away',
  over: 'Over',
  under: 'Under',
}

export interface Chip {
  label: string
  title: string
}

export function timePointLabel(value: string): string {
  return TIME_POINT_LABEL[value] ?? value
}

export function marketLabel(market: string): string {
  return MARKET_LABEL[market] ?? market
}

export function answerLabel(market: string, answer: string): string {
  if (market === 'accumulator') return 'Accumulator'
  const side = SIDE[answer] ?? answer
  if (market === 'total_goals_1_5') return `${side} 1.5`
  if (market === 'total_goals_2_5') return `${side} 2.5`
  return side
}

/** `competition|home|away|kickoff`, as `match_key` stores it. Anything else is shown whole. */
export function matchParts(key: string): { primary: string; secondary: string } {
  const parts = key.split('|')
  if (parts.length < 4) return { primary: key, secondary: '' }
  const comp = parts[0] ?? ''
  const home = parts[1] ?? ''
  const away = parts[2] ?? ''
  const kick = parts.slice(3).join('|')
  const when = Number.isNaN(Date.parse(kick)) ? kick : formatDateTime(kick)
  return { primary: `${home} v ${away}`, secondary: comp ? `${comp} · ${when}` : when }
}

/** Price Age is seconds since the Bookmaker last refreshed the Price. */
export function formatPriceAge(seconds: number | null): string {
  if (seconds === null || Number.isNaN(seconds)) return '–'
  return formatSpan(seconds * 1000)
}

function ratioPct(raw: string): string {
  const n = Number(raw)
  return Number.isNaN(n) ? raw : pct(n)
}

export function strategyChips(strategy: PaperStrategy, compact: boolean): Chip[] {
  const chips: Chip[] = [
    marketsChip(strategy.markets),
    selectionChip(strategy.selection),
    { label: timePointLabel(strategy.time_point), title: `Time Point: ${timePointLabel(strategy.time_point)}` },
    stakeChip(strategy.stake_rule),
  ]
  if (!compact) {
    chips.push(bandChip(strategy.odds_band), limitChip(strategy.bet_limit), bustChip(strategy.bust_rule))
  }
  return chips
}

function marketsChip(markets: readonly string[]): Chip {
  const all = ['match_result', 'total_goals_1_5', 'total_goals_2_5']
  const title = `Markets: ${markets.map(marketLabel).join(', ')}`
  if (all.every((m) => markets.includes(m)) && markets.length === all.length) {
    return { label: 'All markets', title }
  }
  const short: Record<string, string> = { match_result: 'MR', total_goals_1_5: '1.5', total_goals_2_5: '2.5' }
  return { label: markets.map((m) => short[m] ?? marketLabel(m)).join(' · '), title }
}

function selectionChip(slug: string): Chip {
  const thr = /^thr(.+)$/.exec(slug)
  if (thr?.[1]) {
    const p = ratioPct(thr[1])
    return { label: `≥${p}`, title: `Selection Rule: probability at least ${p}` }
  }
  const edge = /^edge(.+)$/.exec(slug)
  if (edge?.[1]) {
    const p = ratioPct(edge[1])
    return { label: `Edge ≥${p}`, title: `Selection Rule: Edge at least ${p}` }
  }
  const agree = /^agree(.+)$/.exec(slug)
  if (agree?.[1]) {
    const p = ratioPct(agree[1])
    return { label: `Agree ≥${p}`, title: `Selection Rule: agrees with the Second Opinion, Edge at least ${p}` }
  }
  const news = /^news(.+)-(.+)$/.exec(slug)
  if (news?.[1]) {
    const nudge = ratioPct(news[1])
    return { label: `News ≥${nudge}`, title: `Selection Rule: Team News moved Projected Goals by at least ${nudge}` }
  }
  const draw = /^draw(.+)$/.exec(slug)
  if (draw?.[1]) {
    const p = ratioPct(draw[1])
    return { label: `Draw ≥${p}`, title: `Selection Rule: Draw specialist, gap at least ${p}` }
  }
  if (/^lateunder/.test(slug)) return { label: 'Late Under 2.5', title: 'Selection Rule: Under 2.5 in play' }
  if (/^lateover15/.test(slug)) return { label: 'Late Over 1.5', title: 'Selection Rule: Over 1.5 in play' }
  const steam = /^steam(.+)$/.exec(slug)
  if (steam?.[1]) {
    const p = ratioPct(steam[1])
    return { label: `Steam ≥${p}`, title: `Selection Rule: Pinnacle’s Price dropped at least ${p} since T−24h` }
  }
  const acca = /^acca(\d+)x/.exec(slug)
  if (acca?.[1]) return { label: `Acca ${acca[1]}×`, title: `Selection Rule: Accumulator of ${acca[1]} legs` }
  return { label: slug, title: `Selection Rule: ${slug}` }
}

function stakeChip(slug: string): Chip {
  const flat = /^flat(.+)$/.exec(slug)
  if (flat?.[1]) {
    const p = ratioPct(flat[1])
    return { label: `Flat ${p}`, title: `Stake Rule: flat ${p} of the starting Bankroll` }
  }
  const roll = /^roll(.+)$/.exec(slug)
  if (roll?.[1]) {
    const p = ratioPct(roll[1])
    return { label: `${p} of Bankroll`, title: `Stake Rule: ${p} of the current Bankroll` }
  }
  const kelly = /^kelly(.+)$/.exec(slug)
  if (kelly?.[1]) {
    const f = Number(kelly[1])
    const label = f === 0.25 ? '¼ Kelly' : f === 0.5 ? '½ Kelly' : `${ratioPct(kelly[1])} Kelly`
    return { label, title: `Stake Rule: ${label}` }
  }
  const inr = /^inr(\d+)$/.exec(slug)
  if (inr?.[1]) {
    const label = formatInr(Number(inr[1]))
    return { label, title: `Stake Rule: flat ${label}` }
  }
  return { label: slug, title: `Stake Rule: ${slug}` }
}

function bandChip(band: [number, number] | null): Chip {
  if (!band) return { label: 'Any price', title: 'Odds Band: any Price' }
  const fmt = (n: number) => n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  const label = `${fmt(band[0])}–${fmt(band[1])}`
  return { label, title: `Odds Band: ${label}` }
}

function limitChip(limit: string): Chip {
  if (limit === 'best') return { label: 'Best only', title: 'Bet Limit: the best qualifying answer' }
  if (limit === 'all') return { label: 'Every qualifier', title: 'Bet Limit: every qualifying answer' }
  return { label: limit, title: `Bet Limit: ${limit}` }
}

function bustChip(rule: string): Chip {
  if (rule === 'stop') return { label: 'Stop', title: 'Bust Rule: stop when the Bankroll can’t cover the Stake' }
  if (rule === 'negative') return { label: 'Can go negative', title: 'Bust Rule: keep betting if the Bankroll goes negative' }
  return { label: rule, title: `Bust Rule: ${rule}` }
}

const REASON_LABEL: Record<string, string> = {
  quota: 'Quota',
  no_price: 'No Price',
  no_odds: 'No Price',
  no_prediction: 'No Prediction',
  asleep: 'Machine off',
  machine_off: 'Machine off',
  api_error: 'API error',
  error: 'API error',
  late: 'Late',
  suspended: 'Suspended',
  red_card: 'Red card',
}

const REASON_ORDER = Object.keys(REASON_LABEL)

export function reasonLabel(reason: string): string {
  return REASON_LABEL[reason] ?? reason.replaceAll('_', ' ').replace(/^\p{L}/u, (c) => c.toUpperCase())
}

export function orderedReasons(reasons: Iterable<string>): string[] {
  const set = new Set(reasons)
  const known = REASON_ORDER.filter((r) => set.has(r))
  const rest = [...set].filter((r) => !REASON_ORDER.includes(r)).sort()
  return [...known, ...rest]
}

/** UTC calendar days, oldest first, matching `missed_by_day` which groups on the UTC date. */
export function recentUtcDays(n: number, now = new Date()): string[] {
  const out: string[] = []
  for (let i = n - 1; i >= 0; i--) {
    const t = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() - i)
    out.push(new Date(t).toISOString().slice(0, 10))
  }
  return out
}

/** Label a `YYYY-MM-DD` as that calendar day, not shifted into the local timezone. */
export function utcDayParts(isoDay: string): { weekday: string; date: string } {
  const [y, m, d] = isoDay.split('-').map(Number)
  if (!y || !m || !d) return { weekday: '', date: isoDay }
  const date = new Date(y, m - 1, d)
  return { weekday: formatWeekday(date), date: formatDate(date) }
}
