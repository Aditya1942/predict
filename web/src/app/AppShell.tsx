import { NavLink, Outlet } from 'react-router'
import { Moon, Sun } from '../components/Icons'
import { useTheme } from '../lib/theme'
import { paths } from '../lib/paths'

const navCls = ({ isActive }: { isActive: boolean }) =>
  `relative inline-flex h-9 shrink-0 items-center rounded-lg px-3 text-body font-medium transition-colors duration-150 ${
    isActive ? 'text-fg after:absolute after:inset-x-3 after:-bottom-[11px] after:h-0.5 after:rounded-full after:bg-accent' : 'text-fg-muted hover:bg-hover hover:text-fg'
  }`

/** Top bar + routed page. Pages render their own content inside a max-width container. */
export function AppShell() {
  const { theme, toggle } = useTheme()
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="sticky top-0 z-30 border-b border-line bg-canvas/85 backdrop-blur-md">
        <div className="mx-auto flex h-14 w-full max-w-6xl items-center gap-2 px-4 sm:gap-6 sm:px-6">
          <NavLink to={paths.matches()} className="flex shrink-0 items-center gap-2 pe-2 text-title font-semibold tracking-tight">
            <Logo />
            <span>predict</span>
          </NavLink>
          <nav className="flex min-w-0 flex-1 items-center gap-1 overflow-x-auto no-scrollbar" aria-label="Main">
            <NavLink to={paths.matches()} end className={navCls}>
              Matches
            </NavLink>
            <NavLink to={paths.history()} className={navCls}>
              History
            </NavLink>
            <NavLink to={paths.paper()} className={navCls}>
              Paper
            </NavLink>
          </nav>
          <button
            type="button"
            onClick={toggle}
            className="pressable ms-auto grid size-9 place-items-center rounded-lg text-fg-muted hover:bg-hover hover:text-fg"
            aria-label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
            title={theme === 'dark' ? 'Light theme' : 'Dark theme'}
          >
            {theme === 'dark' ? <Sun /> : <Moon />}
          </button>
        </div>
      </header>
      <main className="flex-1">
        <Outlet />
      </main>
    </div>
  )
}

function Logo() {
  return (
    <svg viewBox="0 0 24 24" className="size-6 shrink-0 text-accent" aria-hidden="true">
      <circle cx="12" cy="12" r="8.5" fill="none" stroke="currentColor" strokeWidth="2.5" />
      <circle cx="12" cy="12" r="3" fill="currentColor" />
    </svg>
  )
}
