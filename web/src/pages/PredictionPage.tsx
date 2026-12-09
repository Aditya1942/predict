import { useEffect } from 'react'
import { Link, useParams } from 'react-router'
import { ApiError } from '../api/client'
import { usePrediction } from '../api/queries'
import { Button, buttonClass } from '../components/Button'
import { EmptyState } from '../components/EmptyState'
import { Alert } from '../components/Icons'
import { PageContainer } from '../components/Page'
import { Skeleton } from '../components/Skeleton'
import { Hero } from '../features/prediction/Hero'
import { KeyStatsCard } from '../features/prediction/KeyStatsCard'
import { MatchResultCard, TotalGoalsCard } from '../features/prediction/MarketsSection'
import { ConclusionCard, DetailsCard } from '../features/prediction/MoreCards'
import { OtherRunsCard } from '../features/prediction/OtherRunsCard'
import '../features/prediction/prediction.css'
import { ProjectedGoalsCard } from '../features/prediction/ProjectedGoalsCard'
import { ScorelineCard } from '../features/prediction/ScorelineCard'
import { TeamNewsCard } from '../features/prediction/TeamNewsCard'
import { paths } from '../lib/paths'

/** Prediction View (/predictions/:id): one saved Prediction, everything it knows, in reading order. */
export function PredictionPage() {
  const { id } = useParams()
  const q = usePrediction(id)
  const doc = q.data

  useEffect(() => {
    if (!doc) return
    const prev = document.title
    document.title = `${doc.match.home} v ${doc.match.away} · Prediction #${doc.id ?? id}`
    return () => {
      document.title = prev
    }
  }, [doc, id])

  if (q.isPending) return <LoadingView />

  if (q.isError || !doc) {
    const notFound = q.error instanceof ApiError && q.error.status === 404
    return (
      <PageContainer>
        <EmptyState
          icon={<Alert />}
          title={notFound ? `Prediction #${id} doesn’t exist` : 'Couldn’t load this Prediction'}
          action={
            notFound ? (
              <Link to={paths.history()} className={buttonClass('secondary', 'sm')}>
                Open Prediction History
              </Link>
            ) : (
              <Button size="sm" onClick={() => void q.refetch()}>
                Try again
              </Button>
            )
          }
        >
          {notFound ? 'Check the link, or find it in Prediction History.' : q.error instanceof Error ? q.error.message : null}
        </EmptyState>
      </PageContainer>
    )
  }

  // key: a different Prediction remounts the view, so its entrance plays once for it.
  return (
    <PageContainer key={doc.id ?? id} className="flex flex-col gap-4 pb-16 sm:gap-5">
      <Hero doc={doc} />
      <div className="grid gap-4 sm:gap-5 lg:grid-cols-12">
        <MatchResultCard className="lg:col-span-7" doc={doc} index={1} />
        <TotalGoalsCard className="lg:col-span-5" doc={doc} index={2} />
        <ScorelineCard className="lg:col-span-7 lg:row-span-2" doc={doc} index={3} />
        <ProjectedGoalsCard className="lg:col-span-5" doc={doc} index={4} />
        <KeyStatsCard className="lg:col-span-5" doc={doc} index={5} />
        <TeamNewsCard className="lg:col-span-12" doc={doc} index={6} />
        <ConclusionCard className="lg:col-span-7 lg:row-span-2" doc={doc} index={7} />
        <OtherRunsCard className="lg:col-span-5" doc={doc} index={7} />
        <DetailsCard className="lg:col-span-5" doc={doc} index={7} />
      </div>
    </PageContainer>
  )
}

function LoadingView() {
  return (
    <PageContainer className="flex flex-col gap-4 sm:gap-5">
      <div aria-busy="true" aria-label="Loading Prediction" className="flex flex-col gap-4 sm:gap-5">
        <Skeleton className="h-64 rounded-2xl" />
        <div className="grid gap-4 sm:gap-5 lg:grid-cols-12">
          <Skeleton className="h-80 rounded-2xl lg:col-span-7" />
          <Skeleton className="h-80 rounded-2xl lg:col-span-5" />
        </div>
      </div>
    </PageContainer>
  )
}
