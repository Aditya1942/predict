import type { Market, MatchResultMarket, ResultPick, TotalGoalsMarket } from '../api/types'

/** 0.4712 → "47%". Use inside a `tabular-nums` element. */
export function pct(p: number | null | undefined, digits = 0): string {
  if (p === null || p === undefined || Number.isNaN(p)) return '–'
  return `${(p * 100).toFixed(digits)}%`
}

/** Local calendar date as YYYY-MM-DD. */
export function localISODate(d: Date): string {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

/** UTC calendar date as YYYY-MM-DD (the API's kickoff `date`). */
export function utcISODate(iso: string): string {
  return new Date(iso).toISOString().slice(0, 10)
}

export function addDays(d: Date, n: number): Date {
  const out = new Date(d)
  out.setDate(out.getDate() + n)
  return out
}

const timeFmt = new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
const dateFmt = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' })
const dateTimeFmt = new Intl.DateTimeFormat(undefined, {
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})
const weekdayFmt = new Intl.DateTimeFormat(undefined, { weekday: 'short' })

/** Kickoff time in local time, e.g. "20:00". */
export const formatTime = (iso: string) => timeFmt.format(new Date(iso))
/** e.g. "10 Dec" */
export const formatDate = (iso: string | Date) => dateFmt.format(typeof iso === 'string' ? new Date(iso) : iso)
/** e.g. "10 Dec, 20:00" — use for kickoff and made-at columns. */
export const formatDateTime = (iso: string) => dateTimeFmt.format(new Date(iso))
export const formatWeekday = (d: Date) => weekdayFmt.format(d)

const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' })
/** "in 3 hours", "2 days ago". */
export function formatRelative(iso: string, now = Date.now()): string {
  const diff = (new Date(iso).getTime() - now) / 1000
  const abs = Math.abs(diff)
  if (abs < 60) return rtf.format(Math.round(diff), 'second')
  if (abs < 3600) return rtf.format(Math.round(diff / 60), 'minute')
  if (abs < 86400) return rtf.format(Math.round(diff / 3600), 'hour')
  return rtf.format(Math.round(diff / 86400), 'day')
}

export const RESULT_LABEL: Record<ResultPick, string> = { home: 'Home', draw: 'Draw', away: 'Away' }
export const RESULT_SHORT: Record<ResultPick, string> = { home: 'H', draw: 'D', away: 'A' }

export const findMatchResult = (markets: Market[]) =>
  markets.find((m): m is MatchResultMarket => m.market === 'match_result')
export const findTotalGoals = (markets: Market[], line: number) =>
  markets.find((m): m is TotalGoalsMarket => m.market === 'total_goals' && m.line === line)

/** Initials for a crest disc: "Real Madrid CF" → "RM", "Arsenal FC" → "AR", "FC Schalke 04" → "SC". */
const CLUB_AFFIXES = new Set(['FC', 'CF', 'AFC', 'SC', 'AC', 'AS', 'SSC', 'SV', 'VFB', 'VFL', 'US', 'UD', 'RC', 'CD', 'AJ', 'OGC', 'RB', 'TSG', 'BSC'])
export function initials(name: string): string {
  const letterWords = name.split(/\s+/).filter((w) => /^\p{L}/u.test(w))
  const words = letterWords.filter((w) => !CLUB_AFFIXES.has(w.toUpperCase()))
  const pick = words.length > 0 ? words : letterWords
  if (pick.length === 0) return name.slice(0, 2).toUpperCase()
  if (pick.length === 1) return pick[0]!.slice(0, 2).toUpperCase()
  return (pick[0]![0]! + pick[pick.length - 1]![0]!).toUpperCase()
}

/** Stable hue (0–360) for a team name, for crest discs. */
export function nameHue(name: string): number {
  let h = 0
  for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) % 360
  return h
}
