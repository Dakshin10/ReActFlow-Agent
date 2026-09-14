import { RecommendationExplanation as RecExplanationType } from '@/types/api';
import { Award, CheckCircle2, ChevronRight } from 'lucide-react';

interface RecommendationExplanationProps {
  rankExplanation?: RecExplanationType;
}

export function RecommendationExplanation({ rankExplanation }: RecommendationExplanationProps) {
  if (!rankExplanation) return null;

  const scorePct = Math.round(rankExplanation.final_rank_score * 100);

  const metrics = [
    { label: 'Budget Fit', value: rankExplanation.budget_fit },
    { label: 'Preference Match', value: rankExplanation.preference_match },
    { label: 'Rating', value: rankExplanation.rating_score },
    { label: 'Location', value: rankExplanation.geographic_fit },
    { label: 'Authority', value: rankExplanation.authority_score },
    { label: 'Confidence', value: rankExplanation.confidence_score },
    { label: 'Freshness', value: rankExplanation.freshness_score },
  ];

  return (
    <div className="flex flex-col gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-slate-200">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 font-semibold text-sm text-sky-400">
          <Award className="h-4 w-4 shrink-0 text-sky-400" />
          <span>Deterministic Recommendation Score</span>
        </div>
        <div className="flex items-center gap-1.5 rounded-full bg-sky-950/80 px-3 py-1 text-xs font-bold text-sky-300 border border-sky-800/80">
          <span>Score:</span>
          <span className="text-sm font-extrabold text-sky-400">{scorePct} / 100</span>
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
        {metrics.map((m) => (
          <div key={m.label} className="flex flex-col gap-1 rounded-lg bg-slate-950/60 p-2 border border-slate-800">
            <div className="flex justify-between text-[11px] text-slate-400">
              <span>{m.label}</span>
              <span className="font-mono text-slate-200">{Math.round(m.value * 100)}%</span>
            </div>
            <div className="h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-sky-500 to-emerald-400 transition-all"
                style={{ width: `${Math.round(m.value * 100)}%` }}
              />
            </div>
          </div>
        ))}
      </div>

      {rankExplanation.explanation_factors && rankExplanation.explanation_factors.length > 0 && (
        <div className="flex flex-col gap-1.5 pt-1 text-xs text-slate-300">
          <span className="font-semibold text-slate-400">Why Recommended:</span>
          <div className="flex flex-wrap gap-2">
            {rankExplanation.explanation_factors.map((factor, idx) => (
              <span
                key={idx}
                className="inline-flex items-center gap-1.5 rounded-md bg-slate-800/80 px-2.5 py-1 text-xs text-slate-200 border border-slate-700/60"
              >
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
                {factor}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
