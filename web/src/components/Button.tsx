import type { ComponentProps } from 'react'

type Variant = 'primary' | 'secondary' | 'ghost'
type Size = 'sm' | 'md'

const VARIANT: Record<Variant, string> = {
  primary: 'bg-accent text-on-accent hover:bg-accent-hover font-semibold',
  secondary: 'bg-surface-raised text-fg ring-1 ring-line ring-inset hover:bg-hover font-medium',
  ghost: 'text-fg-muted hover:bg-hover hover:text-fg font-medium',
}
const SIZE: Record<Size, string> = {
  sm: 'h-8 px-3 text-body-sm gap-1.5 rounded-lg',
  md: 'h-9 px-3.5 text-body gap-2 rounded-[10px]',
}

export interface ButtonProps extends ComponentProps<'button'> {
  variant?: Variant
  size?: Size
}

/** Button classes, for a `<Link>` that should look like a Button. */
export const buttonClass = (variant: Variant = 'secondary', size: Size = 'md') =>
  `pressable inline-flex shrink-0 items-center justify-center whitespace-nowrap select-none disabled:cursor-not-allowed disabled:opacity-55 ${VARIANT[variant]} ${SIZE[size]}`

/** Base button. One `primary` per view; `secondary` for peers; `ghost` for toolbar/icon actions. */
export function Button({ variant = 'secondary', size = 'md', className = '', type = 'button', ...props }: ButtonProps) {
  return <button type={type} className={`${buttonClass(variant, size)} ${className}`} {...props} />
}
