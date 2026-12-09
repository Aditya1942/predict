/** Short labels for Competition codes (football-data.org codes, as used by the Upcoming Matches table). */
const SHORT: Record<string, string> = {
  CL: 'UCL',
  PL: 'PL',
  PD: 'LL',
  BL1: 'BL',
  SA: 'SA',
  FL1: 'L1',
}

const NAMES: Record<string, string> = {
  CL: 'Champions League',
  PL: 'Premier League',
  PD: 'La Liga',
  BL1: 'Bundesliga',
  SA: 'Serie A',
  FL1: 'Ligue 1',
}

/** Display order: the cup first, then the leagues. */
export const COMPETITION_ORDER = ['CL', 'PL', 'PD', 'BL1', 'SA', 'FL1']

export const competitionShort = (code: string) => SHORT[code] ?? code.slice(0, 3).toUpperCase()
export const competitionName = (code: string, fallback?: string) => fallback ?? NAMES[code] ?? code
export const competitionRank = (code: string) => {
  const i = COMPETITION_ORDER.indexOf(code)
  return i < 0 ? COMPETITION_ORDER.length : i
}
