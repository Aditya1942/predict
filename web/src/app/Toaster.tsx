import { Toaster as SonnerToaster } from 'sonner'
import { useTheme } from '../lib/theme'

/** App-wide toasts. Call `toast(...)` from 'sonner' anywhere. */
export function Toaster() {
  const { theme } = useTheme()
  return (
    <SonnerToaster
      theme={theme}
      position="bottom-right"
      toastOptions={{
        style: {
          background: 'var(--surface-raised)',
          color: 'var(--fg)',
          border: '1px solid var(--line)',
          fontFamily: 'var(--font-sans)',
        },
      }}
    />
  )
}
