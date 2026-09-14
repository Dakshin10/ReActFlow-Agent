import { TaskStatus } from '@/types/api';
import { cn } from '@/lib/utils';
import { Loader2, CheckCircle2, AlertCircle, Clock } from 'lucide-react';

interface ResearchStatusBadgeProps {
  status: TaskStatus;
  className?: string;
}

export function ResearchStatusBadge({ status, className }: ResearchStatusBadgeProps) {
  const config = {
    PENDING: {
      label: 'Pending',
      bg: 'bg-slate-800/60 text-slate-400 border-slate-700',
      icon: Clock,
    },
    RUNNING: {
      label: 'Researching',
      bg: 'bg-sky-950/60 text-sky-400 border-sky-800/80 animate-pulse',
      icon: Loader2,
    },
    COMPLETED: {
      label: 'Completed',
      bg: 'bg-emerald-950/60 text-emerald-400 border-emerald-800/80',
      icon: CheckCircle2,
    },
    FAILED: {
      label: 'Failed',
      bg: 'bg-rose-950/60 text-rose-400 border-rose-800/80',
      icon: AlertCircle,
    },
  };

  const current = config[status] || config.PENDING;
  const Icon = current.icon;

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border',
        current.bg,
        className
      )}
    >
      <Icon className={cn('h-3.5 w-3.5', status === 'RUNNING' && 'animate-spin')} />
      {current.label}
    </span>
  );
}
