'use client';

import { UserFacingPhase } from '@/hooks/useResearchSSE';
import { TaskStatus } from '@/types/api';
import { cn } from '@/lib/utils';
import { Loader2, CheckCircle2, AlertCircle, RefreshCw, Sparkles } from 'lucide-react';

interface ResearchProgressProps {
  currentPhase: UserFacingPhase;
  completeness: number; // 0.0 to 1.0
  status: TaskStatus;
  isStreaming: boolean;
  reconnectCount: number;
  className?: string;
}

export function ResearchProgress({
  currentPhase,
  completeness,
  status,
  isStreaming,
  reconnectCount,
  className,
}: ResearchProgressProps) {
  const percentage = Math.round(completeness * 100);

  const phaseSteps: UserFacingPhase[] = [
    'Understanding request',
    'Planning research',
    'Searching flights',
    'Searching hotels',
    'Checking weather',
    'Checking transport',
    'Verifying sources',
    'Resolving conflicts',
    'Optimizing itinerary',
  ];

  return (
    <div className={cn('flex flex-col gap-4 rounded-2xl border border-slate-800 bg-slate-900/80 p-5 backdrop-blur-md shadow-xl', className)}>
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-sky-950 border border-sky-800/80 text-sky-400 shrink-0 shadow-lg shadow-sky-950/50">
            {status === 'COMPLETED' ? (
              <CheckCircle2 className="h-5 w-5 text-emerald-400" />
            ) : status === 'FAILED' ? (
              <AlertCircle className="h-5 w-5 text-rose-400" />
            ) : (
              <Loader2 className="h-5 w-5 animate-spin text-sky-400" />
            )}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs uppercase tracking-wider text-slate-400 font-semibold">Execution Progress</span>
              {reconnectCount > 0 && (
                <span className="inline-flex items-center gap-1 text-[11px] text-amber-400 font-mono">
                  <RefreshCw className="h-3 w-3 animate-spin" /> Reconnecting ({reconnectCount})
                </span>
              )}
            </div>
            <h3 className="text-lg font-bold text-white flex items-center gap-2">
              {currentPhase}
            </h3>
          </div>
        </div>

        <div className="flex items-center gap-3 self-end sm:self-auto">
          <div className="text-right">
            <span className="text-2xl font-extrabold text-white tracking-tight">{percentage}%</span>
            <span className="text-xs text-slate-400 block">Completeness</span>
          </div>
        </div>
      </div>

      {/* Main Progress Bar */}
      <div className="relative h-3 w-full overflow-hidden rounded-full bg-slate-950 border border-slate-800">
        <div
          className={cn(
            'h-full transition-all duration-500 rounded-full',
            status === 'COMPLETED'
              ? 'bg-gradient-to-r from-emerald-500 to-teal-400 shadow-lg shadow-emerald-500/30'
              : status === 'FAILED'
              ? 'bg-rose-500'
              : 'bg-gradient-to-r from-sky-500 via-indigo-500 to-emerald-400 shadow-lg shadow-sky-500/20'
          )}
          style={{ width: `${percentage}%` }}
        />
      </div>

      {/* Phase Pills */}
      <div className="flex flex-wrap gap-1.5 pt-1">
        {phaseSteps.map((step) => {
          const isCurrent = currentPhase === step;
          const isPast = phaseSteps.indexOf(step) < phaseSteps.indexOf(currentPhase) || status === 'COMPLETED';
          return (
            <span
              key={step}
              className={cn(
                'inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11px] font-medium transition-all border',
                isCurrent
                  ? 'bg-sky-950 text-sky-300 border-sky-800 shadow-sm animate-pulse'
                  : isPast
                  ? 'bg-slate-950/80 text-emerald-400 border-emerald-950/80'
                  : 'bg-slate-950/40 text-slate-500 border-slate-900'
              )}
            >
              {isPast ? (
                <CheckCircle2 className="h-3 w-3 text-emerald-400" />
              ) : isCurrent ? (
                <Sparkles className="h-3 w-3 text-sky-400 animate-spin" />
              ) : null}
              {step}
            </span>
          );
        })}
      </div>
    </div>
  );
}
