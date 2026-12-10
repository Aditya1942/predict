import type { CSSProperties, ReactNode } from 'react'
import type { Prediction } from '../../api/types'
import { Alert, ChevronDown } from '../../components/Icons'
import { Card } from './Card'
import { enterDelay } from './util'

/** The Conclusion prose (paragraphs split on blank lines). */
export function ConclusionCard({ doc, index, className }: { doc: Prediction; index: number; className?: string }) {
  const paragraphs = (doc.conclusion ?? '').split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean)
  return (
    <Card className={className} title="Conclusion" index={index}>
      {paragraphs.length === 0 ? (
        <p className="text-body-sm text-fg-muted">No Conclusion was written for this Prediction.</p>
      ) : (
        <div className="flex max-w-[68ch] flex-col gap-3 text-[0.9375rem] leading-[1.6] text-pretty text-fg">
          {paragraphs.map((p, i) => (
            <p key={i} className={i > 0 ? 'text-fg-muted' : undefined}>
              {p}
            </p>
          ))}
        </div>
      )}
    </Card>
  )
}

/** Warnings and versions, each collapsed by default. */
export function DetailsCard({ doc, index, className }: { doc: Prediction; index: number; className?: string }) {
  const v = doc.versions
  const rows: [string, ReactNode][] = [
    ['App', v.app],
    ['Conclusion model', v.claude_model ?? '–'],
    ['News Scorer', v.scorer_model ?? '–'],
    ['Decay ξ', v.xi],
    ['Window', `${v.window_seasons} seasons`],
    ...(doc.scorelines ? ([['Dixon-Coles ρ', doc.scorelines.rho.toFixed(3)]] as [string, ReactNode][]) : []),
    ...Object.entries(v.data_as_of).map(([k, d]): [string, ReactNode] => [`Data as of · ${k}`, d]),
  ]
  return (
    <div
      className={`pv-enter min-w-0 self-start divide-y divide-line overflow-hidden rounded-2xl bg-surface ring-1 ring-line ${className ?? ''}`}
      style={{ '--pv-delay': `${enterDelay(index)}ms` } as CSSProperties}
    >
      <Disclosure
        title={
          <>
            Warnings{' '}
            <span className="ms-1 inline-grid h-5 min-w-5 place-items-center rounded-full bg-surface-raised px-1.5 text-caption font-medium text-fg-muted tabular-nums ring-1 ring-line ring-inset">
              {doc.warnings.length}
            </span>
          </>
        }
      >
        {doc.warnings.length === 0 ? (
          <p className="text-body-sm text-fg-muted">No warnings.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {doc.warnings.map((w, i) => (
              <li key={i} className="flex gap-2 text-body-sm">
                <Alert className="mt-0.5 size-4 text-fg-subtle" />
                <span className="min-w-0 text-pretty">
                  <span className="font-medium text-fg">{w.source}</span>{' '}
                  <span className="text-fg-muted">{w.message}</span>
                </span>
              </li>
            ))}
          </ul>
        )}
      </Disclosure>
      <Disclosure title="Versions">
        <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1.5 text-body-sm">
          {rows.map(([k, val]) => (
            <div key={k} className="contents">
              <dt className="text-fg-subtle">{k}</dt>
              <dd className="truncate text-end text-fg-muted tabular-nums">{val}</dd>
            </div>
          ))}
        </dl>
      </Disclosure>
    </div>
  )
}

function Disclosure({ title, children }: { title: ReactNode; children: ReactNode }) {
  return (
    <details className="pv-details group">
      <summary className="flex h-12 cursor-pointer items-center justify-between gap-3 px-4 text-body font-semibold tracking-tight transition-colors duration-150 select-none hover:bg-hover focus-visible:-outline-offset-2 sm:px-5">
        <span className="flex items-center">{title}</span>
        <ChevronDown className="pv-chevron size-4 text-fg-subtle" />
      </summary>
      <div className="px-4 pt-1 pb-4 sm:px-5">{children}</div>
    </details>
  )
}
