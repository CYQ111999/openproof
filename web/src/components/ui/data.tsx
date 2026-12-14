import type { ReactNode, TdHTMLAttributes, ThHTMLAttributes } from 'react'

import { cn } from '@/lib/cn'

/* ---------------------------------------------------------------------------
   Tables and read-only field grids

   A dense table is the right control for most of this product: engineers scan
   columns, they do not browse cards. Rows are 34px, numeric cells are
   monospace and right-aligned, and the header stays put when a list scrolls.
--------------------------------------------------------------------------- */

export function DataTable({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={cn('scroll-area w-full', className)}>
      <table className="w-full min-w-full border-collapse text-left text-xs">{children}</table>
    </div>
  )
}

export function THead({ children }: { children: ReactNode }) {
  return (
    <thead className="sticky top-0 z-10 bg-surface">
      <tr className="border-b border-line">{children}</tr>
    </thead>
  )
}

export function Th({
  children,
  className,
  align = 'left',
  width,
  ...rest
}: ThHTMLAttributes<HTMLTableCellElement> & { align?: 'left' | 'right' | 'center'; width?: number }) {
  return (
    <th
      scope="col"
      style={width ? { width } : undefined}
      className={cn(
        'whitespace-nowrap px-3 py-2 font-mono text-3xs font-normal uppercase tracking-label text-faint',
        align === 'right' && 'text-right',
        align === 'center' && 'text-center',
        className,
      )}
      {...rest}
    >
      {children}
    </th>
  )
}

export function TBody({ children }: { children: ReactNode }) {
  return <tbody className="divide-y divide-line-soft">{children}</tbody>
}

export function Tr({
  children,
  onClick,
  className,
  selected,
}: {
  children: ReactNode
  onClick?: () => void
  className?: string
  selected?: boolean
}) {
  return (
    <tr
      onClick={onClick}
      className={cn(
        'transition-colors duration-120',
        onClick && 'cursor-pointer hover:bg-surface-2',
        selected && 'bg-surface-2',
        className,
      )}
    >
      {children}
    </tr>
  )
}

export function Td({
  children,
  className,
  align = 'left',
  mono,
  muted,
  colSpan,
}: TdHTMLAttributes<HTMLTableCellElement> & {
  align?: 'left' | 'right' | 'center'
  mono?: boolean
  muted?: boolean
}) {
  return (
    <td
      colSpan={colSpan}
      className={cn(
        'px-3 py-2 align-middle',
        align === 'right' && 'text-right',
        align === 'center' && 'text-center',
        mono && 'font-mono text-[11px] tabular-nums',
        muted && 'text-muted',
        className,
      )}
    >
      {children}
    </td>
  )
}

/** Read-only label/value pair. `mono` for ids, numbers and timestamps. */
export function Field({
  label,
  children,
  mono = false,
  className,
}: {
  label: string
  children: ReactNode
  mono?: boolean
  className?: string
}) {
  return (
    <div className={cn('min-w-0', className)}>
      <div className="label mb-1">{label}</div>
      <div className={cn('text-[12.5px] text-ink-2', mono && 'font-mono text-[11.5px]')}>
        {children}
      </div>
    </div>
  )
}

export function FieldGrid({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div
      className={cn(
        'grid gap-x-6 gap-y-4 sm:grid-cols-2 lg:grid-cols-3',
        className,
      )}
    >
      {children}
    </div>
  )
}

export function Code({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <code
      className={cn(
        'inline-block max-w-full overflow-hidden text-ellipsis whitespace-nowrap rounded-xs',
        'border border-line-soft bg-surface-2 px-1.5 py-[1px] font-mono text-[11px] text-ink-2',
        className,
      )}
    >
      {children}
    </code>
  )
}
