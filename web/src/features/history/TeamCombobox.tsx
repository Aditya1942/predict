import { useId, useMemo, useRef, useState } from 'react'
import { Crest } from '../../components/TeamName'
import { X } from '../../components/Icons'
import { searchKey } from './perspective'

interface TeamComboboxProps {
  teams: readonly string[]
  /** Selected canonical team name; null = all teams. */
  value: string | null
  onChange: (team: string | null) => void
  loading?: boolean
  className?: string
}

const MAX_OPTIONS = 50

/** Team filter: type to search the teams that have Predictions, pick one exact canonical name. */
export function TeamCombobox({ teams, value, onChange, loading, className = '' }: TeamComboboxProps) {
  const id = useId()
  const listId = `${id}-list`
  const inputRef = useRef<HTMLInputElement>(null)
  const [text, setText] = useState(value ?? '')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [lastValue, setLastValue] = useState(value)

  // Keep the input in step when the selection changes from outside (URL, clear button).
  if (lastValue !== value) {
    setLastValue(value)
    setText(value ?? '')
  }

  const options = useMemo(() => {
    const q = searchKey(text.trim())
    const pool = !q || text === value ? teams : teams.filter((t) => searchKey(t).includes(q))
    return pool.slice(0, MAX_OPTIONS)
  }, [teams, text, value])

  const select = (team: string) => {
    onChange(team)
    setText(team)
    setOpen(false)
  }

  const close = () => {
    setOpen(false)
    setText(value ?? '')
  }

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      if (!open) setOpen(true)
      setActive((i) => Math.min(i + 1, options.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActive((i) => Math.max(i - 1, 0))
    } else if (e.key === 'Enter') {
      if (open && options[active]) {
        e.preventDefault()
        select(options[active])
      }
    } else if (e.key === 'Escape') {
      if (open) {
        e.preventDefault()
        close()
      }
    }
  }

  const activeId = open && options[active] ? `${id}-opt-${active}` : undefined

  return (
    <div className={`relative ${className}`}>
      <label htmlFor={`${id}-input`} className="sr-only">
        Team
      </label>
      <input
        ref={inputRef}
        id={`${id}-input`}
        type="text"
        role="combobox"
        autoComplete="off"
        spellCheck={false}
        aria-expanded={open}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={activeId}
        placeholder={loading ? 'Loading teams…' : 'All teams'}
        value={text}
        onChange={(e) => {
          setText(e.target.value)
          setActive(0)
          setOpen(true)
        }}
        onFocus={(e) => {
          e.currentTarget.select()
          setActive(0)
          setOpen(true)
        }}
        onBlur={close}
        onKeyDown={onKeyDown}
        className={`h-9 w-full rounded-[10px] bg-surface ps-3 text-base text-fg ring-1 ring-line transition-shadow duration-150 ring-inset placeholder:text-fg-subtle hover:ring-line-strong focus:ring-line-strong focus-visible:outline-2 focus-visible:outline-offset-0 sm:text-body ${value ? 'pe-9' : 'pe-3'}`}
      />
      {value && (
        <button
          type="button"
          aria-label={`Clear team filter (${value})`}
          onMouseDown={(e) => e.preventDefault()}
          onClick={() => {
            onChange(null)
            inputRef.current?.focus()
          }}
          className="pressable absolute inset-y-0 end-0 grid w-9 place-items-center rounded-e-[10px] text-fg-subtle hover:text-fg"
        >
          <X className="size-3.5" />
        </button>
      )}
      <ul
        id={listId}
        role="listbox"
        aria-label="Teams"
        hidden={!open}
        className="absolute inset-x-0 top-full z-20 mt-1.5 max-h-72 overflow-y-auto overscroll-contain rounded-xl border border-transparent bg-surface-raised p-1 shadow-pop"
      >
        {options.length === 0 ? (
          <li className="px-2.5 py-2 text-body-sm text-fg-subtle">{loading ? 'Loading teams…' : 'No team with Predictions matches'}</li>
        ) : (
          options.map((team, i) => (
            <li
              key={team}
              id={`${id}-opt-${i}`}
              role="option"
              aria-selected={team === value}
              onMouseDown={(e) => e.preventDefault()}
              onMouseMove={() => setActive(i)}
              onClick={() => select(team)}
              className={`flex h-9 cursor-pointer items-center gap-2 rounded-lg px-2.5 text-body ${i === active ? 'bg-hover text-fg' : 'text-fg-muted'} ${team === value ? 'font-semibold' : ''}`}
            >
              <Crest name={team} />
              <span className="min-w-0 truncate">{team}</span>
            </li>
          ))
        )}
      </ul>
    </div>
  )
}
