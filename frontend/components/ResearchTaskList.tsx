import { ResearchTask } from '@/types/api';
import { ResearchStatusBadge } from './ResearchStatusBadge';
import { Hotel, Plane, CloudSun, Bus, FileText, CheckCircle, AlertTriangle } from 'lucide-react';

interface ResearchTaskListProps {
  tasks: ResearchTask[];
}

export function ResearchTaskList({ tasks }: ResearchTaskListProps) {
  if (!tasks || tasks.length === 0) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-6 text-center text-sm text-slate-400">
        No active research tasks initialized.
      </div>
    );
  }

  const categoryIcons: Record<string, any> = {
    hotels: Hotel,
    accommodation: Hotel,
    transport: Bus,
    flights: Plane,
    weather: CloudSun,
    climate: CloudSun,
    attractions: FileText,
    visa: FileText,
  };

  return (
    <div className="flex flex-col gap-3">
      <h4 className="text-sm font-semibold text-slate-300 uppercase tracking-wider">Research Breakdown</h4>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        {tasks.map((task) => {
          const Icon = categoryIcons[task.category.toLowerCase()] || FileText;
          return (
            <div
              key={task.task_id}
              className="flex flex-col justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 transition-all hover:border-slate-700 hover:bg-slate-900/90"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-800 text-sky-400 border border-slate-700 shrink-0">
                    <Icon className="h-4 w-4" />
                  </div>
                  <div>
                    <h5 className="text-sm font-semibold text-white leading-snug">{task.task_name}</h5>
                    <span className="text-[11px] font-mono text-slate-400 capitalize">{task.category}</span>
                  </div>
                </div>
                <ResearchStatusBadge status={task.status} />
              </div>

              {task.result_summary && (
                <div className="rounded-lg bg-slate-950/70 p-2.5 border border-slate-850 text-xs text-slate-300">
                  <p className="line-clamp-2">{task.result_summary}</p>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
