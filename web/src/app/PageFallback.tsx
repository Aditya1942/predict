import { PageContainer } from '../components/Page'
import { Skeleton, SkeletonRows } from '../components/Skeleton'

/** Shown while a lazily loaded page chunk downloads. */
export function PageFallback() {
  return (
    <PageContainer>
      <Skeleton className="mb-6 h-7 w-56" />
      <SkeletonRows count={6} />
    </PageContainer>
  )
}
