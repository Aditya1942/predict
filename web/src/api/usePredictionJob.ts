import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, api } from './client'
import { JOB_STEPS, type JobEvent, type JobStep, type PredictRequest } from './types'

/** `skipped` is reserved; the current backend always reports every step. */
export type StepStatus = 'pending' | 'active' | 'done' | 'skipped'

export interface JobError {
  message: string
  /** Team-name candidates when a team was ambiguous. */
  candidates: string[]
}

export interface PredictionJobState {
  status: 'idle' | 'starting' | 'running' | 'saved' | 'error'
  steps: Record<JobStep, StepStatus>
  /** The step currently running, if any. */
  current: JobStep | null
  predictionId: number | null
  error: JobError | null
}

const idleSteps = (): Record<JobStep, StepStatus> =>
  Object.fromEntries(JOB_STEPS.map((s) => [s, 'pending'])) as Record<JobStep, StepStatus>

const IDLE: PredictionJobState = { status: 'idle', steps: idleSteps(), current: null, predictionId: null, error: null }

/**
 * Starts a Prediction job (POST /api/predictions) and follows its SSE stream.
 *
 * The server sends each step event when that step FINISHES. So: the first step is active as soon as the
 * job starts; on event X, X (and anything before it) is done and the next step becomes active.
 * `saved` completes every step.
 * `onSaved` fires once with the new Prediction id; matches/predictions queries are invalidated.
 */
export function usePredictionJob(options: { onSaved?: (predictionId: number) => void } = {}) {
  const [state, setState] = useState<PredictionJobState>(IDLE)
  const sourceRef = useRef<EventSource | null>(null)
  const onSavedRef = useRef(options.onSaved)
  onSavedRef.current = options.onSaved
  const qc = useQueryClient()

  const close = useCallback(() => {
    sourceRef.current?.close()
    sourceRef.current = null
  }, [])

  useEffect(() => close, [close])

  const handle = useCallback(
    (event: JobEvent) => {
      if (event.step === 'error') {
        close()
        setState((s) => ({
          ...s,
          status: 'error',
          current: null,
          error: { message: event.message || 'The Prediction failed.', candidates: event.candidates ?? [] },
        }))
        return
      }
      if (event.step === 'saved') {
        close()
        setState((s) => ({
          ...s,
          status: 'saved',
          current: null,
          predictionId: event.prediction_id,
          steps: Object.fromEntries(JOB_STEPS.map((k) => [k, 'done'])) as Record<JobStep, StepStatus>,
        }))
        void qc.invalidateQueries({ queryKey: ['matches'] })
        void qc.invalidateQueries({ queryKey: ['predictions'] })
        onSavedRef.current?.(event.prediction_id)
        return
      }
      const index = JOB_STEPS.indexOf(event.step)
      if (index < 0) return // unknown step: ignore, stay forward-compatible
      setState((s) => {
        const steps = { ...s.steps }
        JOB_STEPS.forEach((k, i) => {
          if (i <= index) steps[k] = 'done'
          else if (i === index + 1) steps[k] = 'active'
        })
        return { ...s, status: 'running', current: JOB_STEPS[index + 1] ?? null, steps }
      })
    },
    [close, qc],
  )

  const start = useCallback(
    async (body: PredictRequest) => {
      close()
      setState({ ...IDLE, status: 'starting', steps: idleSteps() })
      let jobId: string
      try {
        jobId = (await api.startPrediction(body)).job_id
      } catch (err) {
        setState({
          ...IDLE,
          status: 'error',
          error: { message: err instanceof ApiError ? err.message : 'Could not reach the server.', candidates: [] },
        })
        return
      }
      setState((s) => ({ ...s, status: 'running', current: JOB_STEPS[0], steps: { ...s.steps, [JOB_STEPS[0]]: 'active' } }))
      const source = new EventSource(api.jobEventsUrl(jobId))
      sourceRef.current = source
      const onMessage = (msg: MessageEvent<string>) => {
        try {
          handle(JSON.parse(msg.data) as JobEvent)
        } catch {
          /* ignore malformed frames */
        }
      }
      // Accept both unnamed `data:` frames and named `event: <step>` frames.
      source.onmessage = onMessage
      for (const name of [...JOB_STEPS, 'saved', 'error']) source.addEventListener(name, onMessage)
      source.onerror = () => {
        if (sourceRef.current !== source) return
        close()
        setState((s) =>
          s.status === 'running' || s.status === 'starting'
            ? { ...s, status: 'error', current: null, error: { message: 'Lost the connection to the job.', candidates: [] } }
            : s,
        )
      }
    },
    [close, handle],
  )

  const reset = useCallback(() => {
    close()
    setState(IDLE)
  }, [close])

  return { ...state, start, reset, isBusy: state.status === 'starting' || state.status === 'running' }
}
