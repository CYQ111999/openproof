import { cn } from '@/lib/cn'

/**
 * The mark: a hexagonal containment ring with a core.
 *
 * Hexagon because the product is a container for evidence, not a checkmark --
 * a tick would claim "everything is fine", which is exactly what OpenProof
 * refuses to claim on its own.
 */
export function BrandMark({ size = 20, className }: { size?: number; className?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden
      className={cn('shrink-0', className)}
    >
      <path
        d="M12 2.4 20.4 7.1v9.8L12 21.6 3.6 16.9V7.1z"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
      <path
        d="M12 6.6 16.9 9.4v5.2L12 17.4 7.1 14.6V9.4z"
        stroke="currentColor"
        strokeWidth="1"
        strokeLinejoin="round"
        opacity="0.4"
      />
      <circle cx="12" cy="12" r="1.7" fill="currentColor" />
    </svg>
  )
}
