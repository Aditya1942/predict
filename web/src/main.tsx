import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MotionConfig } from 'motion/react'
import { lazy, StrictMode, Suspense, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, RouterProvider } from 'react-router'
import { AppShell } from './app/AppShell'
import { PageFallback } from './app/PageFallback'
import { Toaster } from './app/Toaster'
import './index.css'
import { MatchesPage } from './pages/MatchesPage'
import { NotFoundPage } from './pages/NotFoundPage'

// Matches is the landing page and stays in the main chunk; the rest load on demand.
const HistoryPage = lazy(() => import('./pages/HistoryPage').then((m) => ({ default: m.HistoryPage })))
const TeamPage = lazy(() => import('./pages/TeamPage').then((m) => ({ default: m.TeamPage })))
const PredictionPage = lazy(() => import('./pages/PredictionPage').then((m) => ({ default: m.PredictionPage })))
const PaperPage = lazy(() => import('./pages/PaperPage').then((m) => ({ default: m.PaperPage })))
const PaperAccountPage = lazy(() => import('./pages/PaperAccountPage').then((m) => ({ default: m.PaperAccountPage })))

const page = (node: ReactNode) => <Suspense fallback={<PageFallback />}>{node}</Suspense>

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 30_000, retry: 1, refetchOnWindowFocus: false } },
})

const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: <MatchesPage /> },
      { path: 'history', element: page(<HistoryPage />) },
      { path: 'teams/:name', element: page(<TeamPage />) },
      { path: 'predictions/:id', element: page(<PredictionPage />) },
      { path: 'paper', element: page(<PaperPage />) },
      { path: 'paper/:id', element: page(<PaperAccountPage />) },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
])

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <MotionConfig reducedMotion="user">
        <RouterProvider router={router} />
        <Toaster />
      </MotionConfig>
    </QueryClientProvider>
  </StrictMode>,
)
