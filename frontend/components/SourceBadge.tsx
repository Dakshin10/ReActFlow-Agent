import { SourceAuthority } from '@/types/api';
import { cn } from '@/lib/utils';
import { ShieldCheck, Handshake, Users, Globe } from 'lucide-react';

interface SourceBadgeProps {
  authority?: SourceAuthority;
  sourceName?: string;
  className?: string;
}

export function SourceBadge({ authority = 'unknown', sourceName, className }: SourceBadgeProps) {
  const config = {
    official: {
      label: sourceName || 'Official Source',
      bg: 'bg-indigo-950/60 text-indigo-300 border-indigo-800/60',
      icon: ShieldCheck,
    },
    partner: {
      label: sourceName || 'Verified Partner',
      bg: 'bg-blue-950/60 text-blue-300 border-blue-800/60',
      icon: Handshake,
    },
    community: {
      label: sourceName || 'Community Evidence',
      bg: 'bg-slate-800/60 text-slate-300 border-slate-700',
      icon: Users,
    },
    unknown: {
      label: sourceName || 'Open Source',
      bg: 'bg-slate-900/60 text-slate-400 border-slate-800',
      icon: Globe,
    },
  };

  const current = config[authority] || config.unknown;
  const Icon = current.icon;

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-md text-xs font-medium border',
        current.bg,
        className
      )}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" />
      <span className="truncate max-w-[140px]">{current.label}</span>
    </span>
  );
}
