import type { SVGProps } from 'react'
import type { FactorKind } from '../../api/types'
import { Refresh } from '../../components/Icons'

type IconProps = SVGProps<SVGSVGElement>

function Icon({ children, className = 'size-4', ...props }: IconProps) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={`shrink-0 ${className}`}
      {...props}
    >
      {children}
    </svg>
  )
}

const UserX = (p: IconProps) => (
  <Icon {...p}>
    <circle cx="9" cy="8" r="4" />
    <path d="M2 21a7 7 0 0 1 14 0M17 8l5 5M22 8l-5 5" />
  </Icon>
)
const UserCheck = (p: IconProps) => (
  <Icon {...p}>
    <circle cx="9" cy="8" r="4" />
    <path d="M2 21a7 7 0 0 1 14 0M16 11l2 2 4-4" />
  </Icon>
)
const Question = (p: IconProps) => (
  <Icon {...p}>
    <circle cx="12" cy="12" r="9" />
    <path d="M9.2 9a3 3 0 0 1 5.8 1c0 2-3 2.6-3 4M12 17.5h.01" />
  </Icon>
)
const Flame = (p: IconProps) => (
  <Icon {...p}>
    <path d="M12 3c.8 3.2 5 5.2 5 10.2a5 5 0 0 1-10 0c0-2.1 1-3.6 2.1-4.6.1 1.9 1 3 2.1 3.1 0-3.1-.8-5.4.8-8.7Z" />
  </Icon>
)
const Snowflake = (p: IconProps) => (
  <Icon {...p}>
    <path d="M12 2v20M3.3 7l17.4 10M3.3 17 20.7 7M9.5 4 12 6.5 14.5 4M9.5 20 12 17.5 14.5 20" />
  </Icon>
)
export const ExternalLink = (p: IconProps) => (
  <Icon {...p}>
    <path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" />
  </Icon>
)

export const KIND: Record<FactorKind, { label: string; Icon: (p: IconProps) => React.JSX.Element }> = {
  absence: { label: 'Absence', Icon: UserX },
  doubtful: { label: 'Doubtful', Icon: Question },
  return: { label: 'Return', Icon: UserCheck },
  rotation: { label: 'Rotation', Icon: Refresh },
  hot_streak: { label: 'Hot streak', Icon: Flame },
  cold_streak: { label: 'Cold streak', Icon: Snowflake },
}
