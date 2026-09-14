import { getConfidenceLabel, cn } from '@/lib/utils';

interface ConfidenceBadgeProps {
  confidence?: number;
  className?: string;
}

export function ConfidenceBadge({ confidence, className }: ConfidenceBadgeProps) {
  const { label, color, bg } = getConfidenceLabel(confidence);

  return (
    <span
      className={cn(
        'inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border',
        bg,
        color,
        className
      )}
    >
      {label}
    </span>
  );
}
