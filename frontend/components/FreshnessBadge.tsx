import { FreshnessStatus } from '@/types/api';
import { cn } from '@/lib/utils';
import { Sparkles, Clock, AlertTriangle, HelpCircle } from 'lucide-react';

interface FreshnessBadgeProps {
  status?: FreshnessStatus;
  className?: string;
}

export function FreshnessBadge({ status = 'UNKNOWN', className }: FreshnessBadgeProps) {
  const config = {
    FRESH: {
      label: 'Fresh Fact',
      bg: 'bg-teal-950/60 text-teal-300 border-teal-800/60',
      icon: Sparkles,
    },
    AGING: {
      label: 'Aging Fact',
      bg: 'bg-amber-950/60 text-amber-300 border-amber-800/60',
      icon: Clock,
    },
    STALE: {
      label: 'Stale Fact',
      bg: 'bg-rose-950/60 text-rose-300 border-rose-800/60',
      icon: AlertTriangle,
    },
    UNKNOWN: {
      label: 'Unknown Freshness',
      bg: 'bg-slate-900/60 text-slate-400 border-slate-800',
      icon: HelpCircle,
    },
  };

  const current = config[status] || config.UNKNOWN;
  const Icon = current.icon;

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium border',
        current.bg,
        className
      )}
    >
      <Icon className="h-3 w-3 shrink-0" />
      {current.label}
    </span>
  );
}
