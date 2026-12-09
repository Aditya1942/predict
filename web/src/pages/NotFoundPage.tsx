import { Link } from 'react-router'
import { buttonClass } from '../components/Button'
import { EmptyState } from '../components/EmptyState'
import { PageContainer } from '../components/Page'

export function NotFoundPage() {
  return (
    <PageContainer>
      <EmptyState
        title="Page not found"
        action={
          <Link to="/" className={buttonClass('secondary', 'sm')}>
            Back to Matches
          </Link>
        }
      />
    </PageContainer>
  )
}
