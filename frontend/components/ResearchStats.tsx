import { ResearchRun, ResearchFinding } from '@/types/api';
import { Target, CheckCircle2, ShieldCheck, AlertTriangle } from 'lucide-react';

interface ResearchStatsProps {
  run?: ResearchRun | null;
  findings?: ResearchFinding[];
}

export function ResearchStats({ run, findings = [] }: ResearchStatsProps) {
  const completenessPct = run ? Math.round(run.overall_completeness * 100) : 0;
  const verifiedCount = findings.filter((f) => f.verified_claim).length;
  const totalFindings = findings.length;
  const conflictsCount = findings.reduce((acc, f) => acc + (f.conflicts?.length || 0), 0);

  const stats = [
    {
      label: 'Completeness',
      value: `${completenessPct}%`,
      sub: `${run?.tasks.filter((t) => t.status === 'COMPLETED').length || 0}/${run?.tasks.length || 0} tasks`,
      icon: Target,
      color: 'text-sky-400',
    },
    {
      label: 'Findings Found',
      value: totalFindings,
      sub: `${verifiedCount} verified`,
      icon: CheckCircle2,
      color: 'text-emerald-400',
    },
    {
      label: 'Source Authority',
      value: `${verifiedCount > 0 ? Math.round((verifiedCount / (totalFindings || 1)) * 100) : 100}%`,
      sub: 'Verified claims',
      icon: ShieldCheck,
      color: 'text-indigo-400',
    },
    {
      label: 'Source Discrepancies',
      value: conflictsCount,
      sub: conflictsCount > 0 ? 'Resolved algorithmically' : 'No conflicts',
      icon: AlertTriangle,
      color: conflictsCount > 0 ? 'text-amber-400' : 'text-slate-400',
    },
  ];

  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
      {stats.map((s) => {
        const Icon = s.icon;
        return (
          <div
            key={s.label}
            className="flex items-center gap-3.5 rounded-xl border border-slate-800 bg-slate-900/60 p-4 transition-all hover:bg-slate-900/90"
          >
            <div className={`flex h-10 w-10 items-center justify-center rounded-xl bg-slate-950 border border-slate-800 ${s.color} shrink-0`}>
              <Icon className="h-5 w-5" />
            </div>
            <div>
              <span className="text-xs font-medium text-slate-400">{s.label}</span>
              <div className="text-xl font-extrabold text-white tracking-tight">{s.value}</div>
              <span className="text-[11px] text-slate-500">{s.sub}</span>
            </div>
          </div>
        );
      })}
    </div>
  );
}
