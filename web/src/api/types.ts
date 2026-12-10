/**
 * Types mirroring the backend. The Prediction document mirrors src/predict/schema.py (schema v1);
 * the rest mirror the API table in docs/specs/2026-12-09-web-app.md.
 * Datetimes are ISO 8601 strings (aware, UTC). Probabilities are 0–1.
 */

export type Side = 'home' | 'away'
export type ResultPick = 'home' | 'draw' | 'away'
export type OverUnderPick = 'over' | 'under'
export type ScoreLevel = 'no' | 'small' | 'clear' | 'major'

// --- Prediction document (schema.py) ---

export interface Score {
  home: number
  away: number
}

export interface SourceIds {
  football_data_org: number | null
  api_football: number | null
}

export interface Match {
  competition: string
  competition_name: string
  home: string
  away: string
  kickoff: string
  status: 'scheduled' | 'in_play'
  score: Score | null
  minute: number | null
  source_ids: SourceIds
}

export interface ResultProbabilities {
  home: number
  draw: number
  away: number
}

export interface OverUnderProbabilities {
  over: number
  under: number
}

export interface MatchResultMarket {
  market: 'match_result'
  probabilities: ResultProbabilities
  pick: ResultPick
}

export interface TotalGoalsMarket {
  market: 'total_goals'
  line: number
  probabilities: OverUnderProbabilities
  pick: OverUnderPick
}

export type Market = MatchResultMarket | TotalGoalsMarket

export interface SidePair {
  home: number
  away: number
}

export interface ProjectedGoals {
  stats: SidePair
  final: SidePair
  team_news_multiplier: SidePair
}

export interface SecondOpinionMatchResult {
  market: 'match_result'
  probabilities: ResultProbabilities
}

export interface SecondOpinionTotalGoals {
  market: 'total_goals'
  line: number
  probabilities: null
  pick: OverUnderPick | null
}

export type SecondOpinionMarket = SecondOpinionMatchResult | SecondOpinionTotalGoals

export interface SecondOpinion {
  source: 'api_football'
  status: 'ok' | 'skipped'
  markets: SecondOpinionMarket[]
  advice: string | null
  raw: Record<string, unknown> | null
}

export interface Lineups {
  status: 'not_out' | 'confirmed'
  expected_at: string | null
}

export interface LevelProbabilities {
  no: number
  small: number
  clear: number
  major: number
}

export interface NewsScores {
  attack: LevelProbabilities
  defence: LevelProbabilities
}

export type FactorKind = 'absence' | 'doubtful' | 'return' | 'rotation' | 'hot_streak' | 'cold_streak'

export interface Factor {
  team: Side
  kind: FactorKind
  player: string | null
  summary: string
  misses_match: 'yes' | 'likely' | 'no' | 'n/a'
  matches_missed_of_last_6: number | null
  sources: string[]
  scores: NewsScores | null
  p_start: number | null
  affects: 'attack' | 'defence' | null
  direction: 'up' | 'down' | 'none'
  level: ScoreLevel | null
}

export interface TeamNews {
  lineups: Lineups
  factors: Factor[]
}

export interface KeyStats {
  attack: number
  defence: number
  xg_for_last6: number | null
  xg_against_last6: number | null
  league_strength: number | null
}

export interface SideKeyStats {
  home: KeyStats
  away: KeyStats
}

export interface PredictionWarning {
  source: string
  message: string
}

export interface Versions {
  app: string
  claude_model: string | null
  scorer_model: string | null
  xi: number
  window_seasons: number
  data_as_of: Record<string, string>
}

/**
 * Scoreline Probabilities (spec decision 10). `grid` is 7×7: `grid[h][a]` = P(home scores h, away scores a),
 * indices 0–5, index 6 = "6+". `rho` is the model's Dixon-Coles rho.
 */
export interface Scorelines {
  rho: number
  grid: number[][]
}

export interface Prediction {
  schema_version: 1
  id: number | null
  made_at: string
  match: Match
  markets: Market[]
  projected_goals: ProjectedGoals
  second_opinion: SecondOpinion
  team_news: TeamNews
  key_stats: SideKeyStats
  conclusion: string | null
  warnings: PredictionWarning[]
  versions: Versions
  /** Added by the API (GET /api/predictions/{id}); optional on older documents. */
  scorelines?: Scorelines | null
}

// --- API shapes ---

export interface Competition {
  code: string
  name: string
}

/** The three Markets in flat form, as in PredictionSummary and LatestPrediction. */
export interface FlatMarkets {
  match_result: { home: number; draw: number; away: number; pick: ResultPick }
  total_goals_1_5: { over: number; under: number; pick: OverUnderPick }
  total_goals_2_5: { over: number; under: number; pick: OverUnderPick }
}

export interface Picks {
  match_result: ResultPick
  total_goals_1_5: OverUnderPick
  total_goals_2_5: OverUnderPick
}

export interface LatestPrediction {
  id: number
  made_at: string
  picks: Picks
  markets: FlatMarkets
}

/** One row of the Upcoming Matches table (src/predict/upcoming.py UpcomingMatch) plus prediction info. */
export interface UpcomingMatch {
  id?: number
  source_match_id: string
  competition: string
  season: string
  round: number | null
  stage: string | null
  kickoff: string
  /** true: the time is a feed placeholder; only the date is reliable */
  kickoff_provisional: boolean
  /** canonical name; null = placeholder/unmapped team (no Predict button) */
  home: string | null
  away: string | null
  home_source: string
  away_source: string
  venue: string | null
  latest_prediction: LatestPrediction | null
  runs: number
}

export interface SyncReport {
  competition: string
  stored: number
  provisional: number
  unmapped: string[]
}

export interface PredictionSummary extends FlatMarkets {
  id: number
  made_at: string
  /** Competition code, e.g. "PL" */
  competition: string
  competition_name: string
  home: string
  away: string
  kickoff: string
  projected_goals: SidePair
  warnings_count: number
}

export interface PredictionPage {
  items: PredictionSummary[]
  total: number
}

export interface PredictionsParams {
  team?: string
  /** Competition code */
  competition?: string
  limit?: number
  offset?: number
  sort?: 'made_at' | 'kickoff'
}

export interface PredictRequest {
  home: string
  away: string
  /** kickoff date, UTC, YYYY-MM-DD */
  date: string
  no_news: boolean
  fresh: boolean
}

// --- Paper betting (src/predict/web/paper_api.py) ---

export type PaperSort = 'roi' | 'profit' | 'bets' | 'clv' | 'bankroll'

/** Mirrors `Strategy` in `_summary`: slugs, not the Python class names. */
export interface PaperStrategy {
  markets: string[]
  selection: string
  time_point: string
  odds_band: [number, number] | null
  bet_limit: string
  stake_rule: string
  bust_rule: string
}

/** Keys are the report's Price Age buckets. */
export interface RoiByPriceAge {
  '<60m': number | null
  '60-180m': number | null
  '>180m': number | null
}

/** One row of `GET /api/paper/accounts`. `passes` is the month-1 mark for Headline Strategies. */
export interface PaperAccountSummary {
  account_id: number
  strategy_id: string
  headline: string | null
  start: number
  bets: number
  settled: number
  won: number
  lost: number
  void: number
  staked: number
  profit: number
  roi: number | null
  hit_rate: number | null
  bankroll: number
  max_drawdown: number
  mean_clv: number | null
  roi_by_price_age: RoiByPriceAge
  bust_at: string | null
  passes: boolean
  strategy: PaperStrategy | null
}

export interface PaperAccountPage {
  items: PaperAccountSummary[]
  total: number
}

export interface PaperAccountsParams {
  headline?: boolean
  time_point?: string
  market?: string
  min_bets?: number
  sort?: PaperSort
  limit?: number
  offset?: number
}

export interface PaperCurvePoint {
  at: string
  bankroll: number
}

/** One leg of an Accumulator. `status` is null until that leg settles. */
export interface PaperLeg {
  match_key: string
  fixture_id: number | null
  market: string
  answer: string
  price: number
  status: string | null
}

export interface PaperBet {
  id: number | null
  account_id: number
  match_key: string
  fixture_id: number | null
  time_point: string
  /** `"accumulator"` when the Paper Bet is an Accumulator; the answers are `legs`. */
  market: string
  answer: string
  price: number
  bookmaker: string
  price_age_s: number | null
  prob: number | null
  edge: number | null
  stake: number
  placed_at: string
  model_snapshot_id: number | null
  odds_snapshot_id: number | null
  replay: boolean
  legs: PaperLeg[]
  status: string
  payout: number | null
  closing_price: number | null
  settled_at: string | null
}

/**
 * `GET /api/paper/accounts/{id}`. The list is also named `bets`, so it replaces the summary count.
 * The count is `bets` on the leaderboard; here it is the non-replay length of this list.
 */
export interface PaperAccountDetail extends Omit<PaperAccountSummary, 'bets'> {
  curve: PaperCurvePoint[]
  bets: PaperBet[]
}

/** `GET /api/paper/missed`: UTC day → reason → count. Days with nothing are absent. */
export type MissedByDay = Record<string, Record<string, number>>

// --- job events (SSE) ---

/** Each step event is sent when that step FINISHES; `saved` follows the last. */
export const JOB_STEPS = ['find', 'team_strength', 'team_news', 'second_opinion', 'conclusion'] as const
export type JobStep = (typeof JOB_STEPS)[number]

export type JobEvent =
  | { step: JobStep }
  | { step: 'saved'; prediction_id: number }
  | { step: 'error'; message: string; candidates?: string[] }
