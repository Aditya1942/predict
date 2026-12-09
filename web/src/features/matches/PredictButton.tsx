import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useId, useRef, useState } from 'react'
import { ChevronDown, Sparkle, Spinner } from '../../components/Icons'

export interface RunOptions {
  no_news: boolean
  fresh: boolean
}

interface PredictButtonProps {
  busy: boolean
  options: RunOptions
  onOptionsChange: (next: RunOptions) => void
  onPredict: () => void
}

const OPTIONS: { key: keyof RunOptions; label: string; hint: string }[] = [
  { key: 'no_news', label: 'No news', hint: 'Skip Team News; stats only' },
  { key: 'fresh', label: 'Fresh', hint: 'Ignore cached data and refetch' },
]

/** Split button: main part runs a Prediction; the caret opens a menu with No news / Fresh toggles. */
export function PredictButton({ busy, options, onOptionsChange, onPredict }: PredictButtonProps) {
  const [open, setOpen] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)
  const caretRef = useRef<HTMLButtonElement>(null)
  const menuId = useId()
  const anyOption = options.no_news || options.fresh

  useEffect(() => {
    if (!open) return
    const onDown = (e: PointerEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpen(false)
        caretRef.current?.focus()
      }
    }
    document.addEventListener('pointerdown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('pointerdown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const label = busy ? 'Predicting' : options.no_news ? 'Predict · No news' : options.fresh ? 'Predict · Fresh' : 'Predict'
  const labelShort = busy ? 'Running' : 'Predict'

  return (
    <div ref={rootRef} className="relative flex shrink-0">
      <button
        type="button"
        onClick={() => {
          setOpen(false)
          onPredict()
        }}
        disabled={busy}
        aria-label={busy ? 'Prediction running' : label}
        className="pressable inline-flex h-8 items-center gap-1.5 rounded-s-lg bg-surface-raised ps-2.5 pe-2.5 text-body-sm font-semibold text-fg ring-1 ring-line ring-inset hover:bg-hover disabled:cursor-progress disabled:opacity-80"
      >
        {busy ? <Spinner className="size-3.5 text-accent-fg" /> : <Sparkle className="size-3.5 text-accent-fg" />}
        <span className="hidden sm:inline">{label}</span>
        <span className="sm:hidden">{labelShort}</span>
      </button>
      <button
        ref={caretRef}
        type="button"
        disabled={busy}
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="true"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        aria-label="Prediction options"
        className="pressable relative -ms-px inline-grid h-8 w-7 place-items-center rounded-e-lg bg-surface-raised text-fg-muted ring-1 ring-line ring-inset hover:bg-hover hover:text-fg disabled:opacity-60"
      >
        <ChevronDown className={`size-3.5 transition-transform duration-200 ease-(--ease-out) ${open ? 'rotate-180' : ''}`} />
        {anyOption && <span className="absolute end-1 top-1 size-1.5 rounded-full bg-accent" aria-hidden="true" />}
      </button>

      <AnimatePresence>
        {open && (
          <motion.div
            id={menuId}
            role="group"
            aria-label="Prediction options"
            initial={{ opacity: 0, scale: 0.96, y: -4 }}
            animate={{ opacity: 1, scale: 1, y: 0, transition: { duration: 0.16, ease: [0.23, 1, 0.32, 1] } }}
            exit={{ opacity: 0, scale: 0.97, transition: { duration: 0.12, ease: [0.23, 1, 0.32, 1] } }}
            style={{ transformOrigin: 'top right' }}
            className="absolute end-0 top-full z-20 mt-1.5 w-60 rounded-xl border border-transparent bg-surface-raised p-1 shadow-pop"
          >
            {OPTIONS.map((o) => (
              <label
                key={o.key}
                className="flex cursor-pointer items-center gap-3 rounded-lg px-2.5 py-2 transition-colors duration-150 hover:bg-hover"
              >
                <span className="min-w-0 flex-1">
                  <span className="block text-body-sm font-medium text-fg">{o.label}</span>
                  <span className="block text-caption text-fg-subtle">{o.hint}</span>
                </span>
                <Switch
                  checked={options[o.key]}
                  onChange={(checked) => onOptionsChange({ ...options, [o.key]: checked })}
                />
              </label>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

function Switch({ checked, onChange }: { checked: boolean; onChange: (checked: boolean) => void }) {
  return (
    <span className="relative inline-flex shrink-0">
      <input
        type="checkbox"
        role="switch"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="peer absolute inset-0 cursor-pointer opacity-0"
      />
      <span
        aria-hidden="true"
        className={`flex h-5 w-8 items-center rounded-full p-0.5 transition-colors duration-150 peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-accent ${
          checked ? 'bg-accent' : 'bg-line-strong'
        }`}
      >
        <span
          className={`size-4 rounded-full bg-white shadow-sm transition-transform duration-200 ease-(--ease-out) ${checked ? 'translate-x-3 rtl:-translate-x-3' : ''}`}
        />
      </span>
    </span>
  )
}
