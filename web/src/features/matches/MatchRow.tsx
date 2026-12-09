import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import type { UpcomingMatch } from '../../api/types'
import { usePredictionJob } from '../../api/usePredictionJob'
import { Alert } from '../../components/Icons'
import { SummaryPickChips } from '../../components/PickChip'
import { TeamName } from '../../components/TeamName'
import { formatTime, utcISODate } from '../../lib/format'
import { paths } from '../../lib/paths'
import { PredictButton, type RunOptions } from './PredictButton'
import { StepTracker } from './StepTracker'

const IN_PLAY_WINDOW_MS = 2.25 * 60 * 60 * 1000
const ease = [0.23, 1, 0.32, 1] as const

/** One Match: kickoff, teams, latest Picks + runs, Predict. Runs the job inline and opens the result. */
export function MatchRow({ match, now }: { match: UpcomingMatch; now: number }) {
  const navigate = useNavigate()
  const reduce = useReducedMotion()
  const [options, setOptions] = useState<RunOptions>({ no_news: false, fresh: false })
  const job = usePredictionJob({
    onSaved: (id) => window.setTimeout(() => navigate(paths.prediction(id)), 450),
  })

  const canPredict = match.home !== null && match.away !== null
  const kickoffMs = new Date(match.kickoff).getTime()
  const inPlay = kickoffMs <= now && now - kickoffMs < IN_PLAY_WINDOW_MS
  const latest = match.latest_prediction
  const showPanel = job.status !== 'idle'

  const run = () => {
    if (!match.home || !match.away) return
    void job.start({ home: match.home, away: match.away, date: utcISODate(match.kickoff), ...options })
  }

  return (
    <li className="group/row">
      <div className="grid grid-cols-[3.25rem_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-2 px-3 py-2.5 sm:grid-cols-[3.5rem_minmax(0,1fr)_auto_auto] sm:px-4">
        {/* kickoff */}
        <div className="text-body-sm tabular-nums">
          {inPlay ? (
            <span className="inline-flex items-center gap-1 font-semibold text-live">
              <span className="size-1.5 rounded-full bg-live" aria-hidden="true" />
              Live
            </span>
          ) : match.kickoff_provisional ? (
            <span className="text-fg-subtle" title="Kickoff time not confirmed yet">
              TBC
            </span>
          ) : (
            <span className="font-medium text-fg-muted">{formatTime(match.kickoff)}</span>
          )}
        </div>

        {/* teams */}
        <div className="flex min-w-0 flex-col gap-1 text-body font-medium">
          <TeamName name={match.home} fallback={match.home_source} crest />
          <TeamName name={match.away} fallback={match.away_source} crest />
        </div>

        {/* latest picks: below the teams on phones, inline on wider screens */}
        <div className="col-start-2 row-start-2 flex min-w-0 items-center gap-2 empty:hidden sm:col-start-3 sm:row-start-1 sm:justify-end">
          {latest && (
            <Link
              to={paths.prediction(latest.id)}
              className="pressable -m-1 flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 rounded-2xl p-1 hover:bg-hover"
              title="Open the latest Prediction"
            >
              <SummaryPickChips summary={latest.markets} className="flex-wrap" />
              {match.runs > 0 && (
                <span className="shrink-0 text-caption font-medium whitespace-nowrap text-fg-subtle tabular-nums">
                  {match.runs} {match.runs === 1 ? 'run' : 'runs'}
                </span>
              )}
            </Link>
          )}
        </div>

        {/* action */}
        <div className="col-start-3 row-start-1 flex justify-end sm:col-start-4">
          {canPredict ? (
            <PredictButton busy={job.isBusy} options={options} onOptionsChange={setOptions} onPredict={run} />
          ) : (
            <span className="text-caption text-fg-subtle" title="A team is not known yet">
              Teams TBD
            </span>
          )}
        </div>
      </div>

      <AnimatePresence initial={false}>
        {showPanel && (
          <motion.div
            key="panel"
            initial={reduce ? { opacity: 0 } : { height: 0, opacity: 0 }}
            animate={reduce ? { opacity: 1 } : { height: 'auto', opacity: 1, transition: { duration: 0.24, ease } }}
            exit={reduce ? { opacity: 0 } : { height: 0, opacity: 0, transition: { duration: 0.18, ease } }}
            className="overflow-hidden"
          >
            <div className="px-3 pb-3 sm:ps-[5.25rem] sm:pe-4">
              {job.status === 'error' && job.error ? (
                <JobErrorPanel
                  message={job.error.message}
                  candidates={job.error.candidates}
                  onRetry={run}
                  onDismiss={job.reset}
                />
              ) : (
                <StepTracker steps={job.steps} saved={job.status === 'saved'} />
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </li>
  )
}

function JobErrorPanel({
  message,
  candidates,
  onRetry,
  onDismiss,
}: {
  message: string
  candidates: string[]
  onRetry: () => void
  onDismiss: () => void
}) {
  return (
    <div role="alert" className="flex flex-col gap-2 rounded-lg bg-danger-soft px-3 py-2.5 text-body-sm">
      <div className="flex items-start gap-2 text-fg">
        <Alert className="mt-0.5 size-4 text-danger" />
        <p className="min-w-0 flex-1 text-pretty">{message}</p>
      </div>
      {candidates.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 ps-6">
          <span className="text-caption text-fg-muted">Did you mean</span>
          {candidates.map((c) => (
            <TeamName
              key={c}
              name={c}
              className="h-6 rounded-full bg-surface px-2 text-caption font-medium ring-1 ring-line ring-inset"
            />
          ))}
        </div>
      )}
      <div className="flex gap-1 ps-4">
        <button
          type="button"
          onClick={onRetry}
          className="pressable h-7 rounded-md px-2 text-caption font-semibold text-fg hover:bg-hover"
        >
          Try again
        </button>
        <button
          type="button"
          onClick={onDismiss}
          className="pressable h-7 rounded-md px-2 text-caption font-medium text-fg-muted hover:bg-hover hover:text-fg"
        >
          Dismiss
        </button>
      </div>
    </div>
  )
}
