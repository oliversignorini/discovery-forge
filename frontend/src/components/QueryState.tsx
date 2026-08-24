import type { ReactNode } from 'react'
import { Skeleton } from '@/components/ui/skeleton'

export function QueryLoading({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="flex flex-col gap-2" aria-live="polite">
      <Skeleton className="h-6 w-1/3" />
      <Skeleton className="h-24 w-full" />
      <span className="sr-only">{label}</span>
    </div>
  )
}

export function QueryError({ message }: { message: string }) {
  return (
    <div className="rounded-md border border-destructive/40 bg-destructive/5 p-4 text-sm text-destructive">
      {message}
    </div>
  )
}

interface QueryBoundaryProps {
  isLoading: boolean
  isError: boolean
  error?: unknown
  children: ReactNode
  emptyMessage?: string
}

export function QueryBoundary({ isLoading, isError, error, children }: QueryBoundaryProps) {
  if (isLoading) return <QueryLoading />
  if (isError) {
    const message = error instanceof Error ? error.message : 'Something went wrong.'
    return <QueryError message={message} />
  }
  return <>{children}</>
}
