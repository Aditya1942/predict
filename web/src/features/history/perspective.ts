import type { PredictionSummary } from '../../api/types'

export type TeamOutcome = 'win' | 'draw' | 'loss'
export const OUTCOME_SHORT: Record<TeamOutcome, string> = { win: 'W', draw: 'D', loss: 'L' }

/** A PredictionSummary seen from one team's side (Team History). */
export interface TeamView {
  isHome: boolean
  opponent: string
  win: number
  draw: number
  loss: number
  /** The Match Result Pick from this team's perspective. */
  pick: TeamOutcome
  goalsFor: number
  goalsAgainst: number
}

export function teamView(s: PredictionSummary, team: string): TeamView {
  const isHome = s.home === team
  const mr = s.match_result
  const pick: TeamOutcome =
    mr.pick === 'draw' ? 'draw' : (mr.pick === 'home') === isHome ? 'win' : 'loss'
  return {
    isHome,
    opponent: isHome ? s.away : s.home,
    win: isHome ? mr.home : mr.away,
    draw: mr.draw,
    loss: isHome ? mr.away : mr.home,
    pick,
    goalsFor: isHome ? s.projected_goals.home : s.projected_goals.away,
    goalsAgainst: isHome ? s.projected_goals.away : s.projected_goals.home,
  }
}

/** Distinct team names across summaries, sorted. */
export function distinctTeams(items: readonly PredictionSummary[]): string[] {
  const set = new Set<string>()
  for (const s of items) {
    set.add(s.home)
    set.add(s.away)
  }
  return [...set].sort((a, b) => a.localeCompare(b))
}

/** Case- and accent-insensitive key for search. */
export const searchKey = (s: string) =>
  s
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase()
