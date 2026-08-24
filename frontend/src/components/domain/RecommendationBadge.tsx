import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { recommendationClasses } from '@/lib/recommendations'

/**
 * Renders a `primary_recommendation` value using the API-supplied label
 * (`primary_recommendation_display`) and the semantic colour system (design
 * §9 / TASK.md §5). Never pass a raw enum value as `label` — always the
 * `*_display` field from the serializer.
 */
export function RecommendationBadge({
  value,
  label,
  className,
}: {
  value: string | null | undefined
  label?: string | null
  className?: string
}) {
  if (!value) {
    return (
      <Badge variant="outline" className={cn(recommendationClasses(null).badge, className)}>
        No score yet
      </Badge>
    )
  }
  const styles = recommendationClasses(value)
  return (
    <Badge variant="outline" className={cn(styles.badge, className)}>
      {label ?? value}
    </Badge>
  )
}
