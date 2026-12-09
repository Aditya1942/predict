import { useEffect, useState } from 'react'
import type { ResultPick, Side } from '../../api/types'

/** Prediction documents store the Competition slug; the rest of the app uses football-data.org codes. */
const SLUG_TO_CODE: Record<string, string> = {
  champions_league: 'CL',
  premier_league: 'PL',
  la_liga: 'PD',
  bundesliga: 'BL1',
  serie_a: 'SA',
  ligue_1: 'FL1',
}
export const competitionCode = (slugOrCode: string) => SLUG_TO_CODE[slugOrCode] ?? slugOrCode

/** Current time, re-read every `intervalMs` (for countdowns). */
export function useNow(intervalMs = 30_000): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), intervalMs)
    return () => window.clearInterval(t)
  }, [intervalMs])
  return now
}

/** 11_520_000 → "3h 12m"; 2 days → "2d 4h"; under a minute → "<1m". */
export function formatSpan(ms: number): string {
  const mins = Math.floor(Math.abs(ms) / 60_000)
  if (mins < 1) return '<1m'
  const d = Math.floor(mins / 1440)
  const h = Math.floor((mins % 1440) / 60)
  const m = mins % 60
  if (d > 0) return h > 0 ? `${d}d ${h}h` : `${d}d`
  if (h > 0) return m > 0 ? `${h}h ${m}m` : `${h}h`
  return `${m}m`
}

/** Difference in percentage points, signed: 0.67 − 0.45 → "+22 pp". Uses a real minus sign. */
export function formatPp(delta: number): string {
  const v = Math.round(delta * 100)
  if (v === 0) return '±0 pp'
  return `${v > 0 ? '+' : '−'}${Math.abs(v)} pp`
}

/** "https://www.sportsmole.co.uk/…" → "sportsmole.co.uk". */
export function domainOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

export const num = (v: number | null | undefined, digits = 2) =>
  v === null || v === undefined || Number.isNaN(v) ? '–' : v.toFixed(digits)

export const resultLabel = (pick: ResultPick, home: string, away: string) =>
  pick === 'home' ? home : pick === 'away' ? away : 'Draw'

export const sideName = (side: Side, home: string, away: string) => (side === 'home' ? home : away)

/** Entrance delays (ms) by card order: shrinking gaps, capped so late cards never wait long. */
const DELAYS = [0, 60, 100, 130, 150, 165, 175, 185]
export const enterDelay = (index: number) => DELAYS[Math.min(index, DELAYS.length - 1)]!
