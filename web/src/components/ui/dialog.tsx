import type { ReactNode } from 'react'
import { useEffect, useRef } from 'react'
import { X } from 'lucide-react'

import { cn } from '@/lib/cn'

/**
 * Modal built on the native `<dialog>` element.
 *
 * Using the platform's dialog gets us focus trapping, Escape handling and the
 * top layer for free; the only custom work is the styling.
 */
export function Dialog({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  width = 460,
}: {
  open: boolean
  onClose: () => void
  title: string
  description?: string
  children?: ReactNode
  footer?: ReactNode
  width?: number
}) {
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const node = ref.current
    if (!node) return
    if (open && !node.open) node.showModal()
    if (!open && node.open) node.close()
  }, [open])

  useEffect(() => {
    const node = ref.current
    if (!node) return
    const handle = () => onClose()
    node.addEventListener('close', handle)
    return () => node.removeEventListener('close', handle)
  }, [onClose])

  return (
    <dialog
      ref={ref}
      onClick={(event) => {
        if (event.target === ref.current) onClose()
      }}
      style={{ width }}
      className={cn(
        'max-w-[calc(100vw-2rem)] rounded-md border border-line-hard bg-surface p-0 text-ink',
        'backdrop:bg-[rgba(4,6,9,.72)] backdrop:backdrop-blur-[2px]',
      )}
    >
      <div className="flex items-start justify-between gap-4 border-b border-line px-4 py-3">
        <div>
          <h2 className="text-[14px] text-ink">{title}</h2>
          {description ? (
            <p className="mt-1 max-w-[52ch] text-[11.5px] leading-relaxed text-muted">{description}</p>
          ) : null}
        </div>
        <button
          type="button"
          onClick={onClose}
          className="-mr-1 -mt-0.5 rounded-xs p-1 text-faint transition-colors duration-120 hover:bg-surface-3 hover:text-ink"
          aria-label="close"
        >
          <X size={14} />
        </button>
      </div>
      {children ? <div className="px-4 py-4">{children}</div> : null}
      {footer ? (
        <div className="flex items-center justify-end gap-2 border-t border-line px-4 py-3">{footer}</div>
      ) : null}
    </dialog>
  )
}
