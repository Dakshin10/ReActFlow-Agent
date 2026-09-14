'use client';

import { RecommendationExplanation } from '@/types/api';
import { HelpCircle, CheckCircle2, Award, Zap, ShieldCheck } from 'lucide-react';

interface WhyRecommendedProps {
  rankExplanation?: RecommendationExplanation;
  compact?: boolean;
}

export function WhyRecommended({ rankExplanation, compact = false }: WhyRecommendedProps) {
  if (!rankExplanation) return null;

  const scorePct = Math.round(rankExplanation.final_rank_score * 100);

  if (compact) {
    return (
      <div className="inline-flex items-center gap-1.5 rounded-lg bg-sky-950/80 px-2.5 py-1 text-[11px] font-semibold text-sky-300 border border-sky-800/80">
        <Award className="h-3.5 w-3.5 text-sky-400" />
        <span>Match Score: {scorePct}%</span>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-2 rounded-xl border border-sky-900/60 bg-sky-950/30 p-3 text-xs text-sky-100">
      <div className="flex items-center justify-between font-semibold text-sky-300">
        <span className="flex items-center gap-1.5">
          <HelpCircle className="h-4 w-4 text-sky-400" />
          Why This Recommendation?
        </span>
        <span className="font-mono font-bold text-sky-400">{scorePct}% Match Score</span>
      </div>

      <div className="grid grid-cols-2 gap-2 pt-1 text-[11px]">
        <div className="flex items-center justify-between rounded bg-slate-950/60 px-2 py-1">
          <span className="text-slate-400">Budget Fit:</span>
          <span className="font-mono font-bold text-emerald-400">{Math.round(rankExplanation.budget_fit * 100)}%</span>
        </div>
        <div className="flex items-center justify-between rounded bg-slate-950/60 px-2 py-1">
          <span className="text-slate-400">Preference Match:</span>
          <span className="font-mono font-bold text-indigo-300">{Math.round(rankExplanation.preference_match * 100)}%</span>
        </div>
        <div className="flex items-center justify-between rounded bg-slate-950/60 px-2 py-1">
          <span className="text-slate-400">Source Authority:</span>
          <span className="font-mono font-bold text-sky-300">{Math.round(rankExplanation.authority_score * 100)}%</span>
        </div>
        <div className="flex items-center justify-between rounded bg-slate-950/60 px-2 py-1">
          <span className="text-slate-400">Fact Freshness:</span>
          <span className="font-mono font-bold text-teal-300">{Math.round(rankExplanation.freshness_score * 100)}%</span>
        </div>
      </div>

      {rankExplanation.explanation_factors && rankExplanation.explanation_factors.length > 0 && (
        <div className="flex flex-wrap gap-1 pt-1">
          {rankExplanation.explanation_factors.map((factor, idx) => (
            <span key={idx} className="inline-flex items-center gap-1 rounded bg-slate-900 px-2 py-0.5 text-[10px] text-slate-300 border border-slate-800">
              <CheckCircle2 className="h-3 w-3 text-emerald-400" />
              {factor}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
