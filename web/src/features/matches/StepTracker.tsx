import { AnimatePresence, motion } from 'motion/react'
import { Check, Spinner } from '../../components/Icons'
import { JOB_STEPS, type JobStep } from '../../api/types'
import type { StepStatus } from '../../api/usePredictionJob'

const STEP_LABEL: Record<JobStep, string> = {
  find: 'Find Match',
  team_strength: 'Team Strength',
  team_news: 'Team News',
  second_opinion: 'Second Opinion',
  conclusion: 'Conclusion',
}

const ease = [0.23, 1, 0.32, 1] as const

/** Live progress of a Prediction job: five steps, each pending / active / done / skipped. */
export function StepTracker({ steps, saved }: { steps: Record<JobStep, StepStatus>; saved: boolean }) {
  const current = JOB_STEPS.find((s) => steps[s] === 'active')
  return (
    <div>
      <ol className="grid grid-cols-5 gap-1.5" aria-label="Prediction progress">
        {JOB_STEPS.map((step) => {
          const status = steps[step]
          return (
            <li key={step} className="flex min-w-0 flex-col gap-1.5" aria-current={status === 'active' ? 'step' : undefined}>
              <span
                className={`h-1 rounded-full transition-colors duration-200 ${
                  status === 'done' ? 'bg-accent' : status === 'active' ? 'bg-accent/45' : 'bg-line'
                }`}
              />
              <span
                className={`flex min-w-0 items-center gap-1 text-caption ${
                  status === 'active' ? 'font-medium text-fg' : status === 'done' ? 'text-fg-muted' : 'text-fg-subtle'
                }`}
              >
                <StepIcon status={status} />
                <span className={`truncate ${status === 'skipped' ? 'line-through decoration-fg-subtle/60' : ''}`}>
                  {STEP_LABEL[step]}
                </span>
              </span>
            </li>
          )
        })}
      </ol>
      <p className="sr-only" aria-live="polite">
        {saved ? 'Prediction saved. Opening it.' : current ? `${STEP_LABEL[current]}…` : ''}
      </p>
    </div>
  )
}

function StepIcon({ status }: { status: StepStatus }) {
  return (
    <span className="relative hidden size-3.5 shrink-0 sm:inline-block" aria-hidden="true">
      <AnimatePresence initial={false} mode="popLayout">
        {status === 'active' && (
          <motion.span
            key="active"
            className="absolute inset-0 text-accent-fg"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0, transition: { duration: 0.1 } }}
          >
            <Spinner className="size-3.5" />
          </motion.span>
        )}
        {status === 'done' && (
          <motion.span
            key="done"
            className="absolute inset-0 grid place-items-center rounded-full bg-accent text-on-accent"
            initial={{ opacity: 0, scale: 0.85 }}
            animate={{ opacity: 1, scale: 1, transition: { duration: 0.18, ease } }}
          >
            <Check className="size-2.5" strokeWidth={3} />
          </motion.span>
        )}
        {(status === 'pending' || status === 'skipped') && (
          <motion.span
            key="pending"
            className="absolute inset-[3px] rounded-full border border-line-strong"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0, transition: { duration: 0.1 } }}
          />
        )}
      </AnimatePresence>
    </span>
  )
}
