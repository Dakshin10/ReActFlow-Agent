import { ConflictObject } from '@/types/api';
import { AlertTriangle, Info } from 'lucide-react';

interface ConflictAlertProps {
  conflicts: ConflictObject[];
}

export function ConflictAlert({ conflicts }: ConflictAlertProps) {
  if (!conflicts || conflicts.length === 0) return null;

  return (
    <div className="flex flex-col gap-2 rounded-xl border border-amber-800/60 bg-amber-950/40 p-3.5 text-xs text-amber-200">
      <div className="flex items-center gap-2 font-semibold text-amber-300">
        <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
        <span>Source Discrepancies Detected</span>
      </div>
      {conflicts.map((conflict, idx) => (
        <div key={conflict.conflict_id || idx} className="pl-6 flex flex-col gap-1 border-l border-amber-700/50">
          <p className="font-medium text-amber-200">
            Field <span className="font-mono text-amber-100">{conflict.field_name}</span> has conflicting values across sources ({conflict.sources.join(', ')}).
          </p>
          <div className="flex flex-wrap items-center gap-2 text-slate-300">
            <span className="text-amber-400 font-semibold">Recommended Value:</span>
            <span className="rounded bg-amber-900/60 px-1.5 py-0.5 font-mono text-amber-100">
              {JSON.stringify(conflict.recommended_value)}
            </span>
          </div>
          <p className="text-slate-400 text-[11px] flex items-center gap-1">
            <Info className="h-3 w-3 shrink-0" />
            Reason: {conflict.reason}
          </p>
        </div>
      ))}
    </div>
  );
}
