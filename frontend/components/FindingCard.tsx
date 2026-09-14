'use client';

import { ResearchFinding } from '@/types/api';
import { useUIStore } from '@/stores/useUIStore';
import { SourceBadge } from './SourceBadge';
import { ConfidenceBadge } from './ConfidenceBadge';
import { FreshnessBadge } from './FreshnessBadge';
import { ConflictAlert } from './ConflictAlert';
import { RecommendationExplanation } from './RecommendationExplanation';
import { formatCurrency, cn } from '@/lib/utils';
import { MapPin, Star, Eye, ShieldAlert, Navigation } from 'lucide-react';

interface FindingCardProps {
  finding: ResearchFinding;
}

export function FindingCard({ finding }: FindingCardProps) {
  const openDrawer = useUIStore((s) => s.openDrawer);

  const primaryEvidence = finding.verified_claim?.primary_evidence || finding.raw_evidence;
  const confidence = finding.verified_claim?.confidence ?? primaryEvidence?.confidence;
  const authority = finding.verified_claim?.authority_tier ?? primaryEvidence?.source_authority;
  const freshness = finding.verified_claim?.freshness_status ?? primaryEvidence?.freshness_status;
  const sourceName = primaryEvidence?.source;

  return (
    <div className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/70 p-5 backdrop-blur-sm transition-all hover:border-slate-700 hover:shadow-xl hover:shadow-sky-950/20">
      <div className="flex flex-col gap-3">
        {/* Header & Badges */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-md bg-sky-950 px-2.5 py-0.5 text-xs font-semibold text-sky-400 border border-sky-800/60 uppercase tracking-wider">
              {finding.category}
            </span>
            <SourceBadge authority={authority} sourceName={sourceName} />
            <FreshnessBadge status={freshness} />
          </div>
          <ConfidenceBadge confidence={confidence} />
        </div>

        {/* Title & Key Specs */}
        <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-2">
          <div>
            <h3 className="text-lg font-bold text-white tracking-tight leading-snug">{finding.title}</h3>
            {finding.location && (
              <div className="flex items-center gap-1.5 text-xs text-slate-400 mt-1">
                <MapPin className="h-3.5 w-3.5 text-sky-400 shrink-0" />
                <span>{finding.location}</span>
                {finding.distance_km !== undefined && (
                  <span className="flex items-center gap-1 text-slate-500 ml-2 font-mono">
                    <Navigation className="h-3 w-3" /> {finding.distance_km} km away
                  </span>
                )}
              </div>
            )}
          </div>

          <div className="text-left sm:text-right shrink-0">
            {finding.price !== undefined && (
              <div className="text-xl font-black text-emerald-400 tracking-tight">
                {formatCurrency(finding.price)}
              </div>
            )}
            {finding.rating !== undefined && (
              <div className="flex items-center gap-1 text-xs font-semibold text-amber-400 justify-start sm:justify-end mt-0.5">
                <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
                <span>{finding.rating} / 5.0</span>
              </div>
            )}
          </div>
        </div>

        {/* Conflict Warning if present */}
        {finding.conflicts && finding.conflicts.length > 0 && (
          <ConflictAlert conflicts={finding.conflicts} />
        )}

        {/* Deterministic Rank Score & Factors */}
        {finding.rank_explanation && (
          <RecommendationExplanation rankExplanation={finding.rank_explanation} />
        )}
      </div>

      {/* Footer Action & Traceability Notice */}
      <div className="flex items-center justify-between gap-2 border-t border-slate-800/80 pt-3">
        {primaryEvidence ? (
          <span className="text-[11px] text-slate-400 flex items-center gap-1">
            Traceable to source <span className="font-mono text-slate-300">({sourceName || 'Verified Evidence'})</span>
          </span>
        ) : (
          <span className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500">
            <ShieldAlert className="h-3.5 w-3.5 text-slate-500" />
            Evidence unavailable
          </span>
        )}

        <button
          onClick={() => openDrawer(finding, primaryEvidence)}
          className="inline-flex items-center gap-2 rounded-xl bg-slate-800 px-3.5 py-2 text-xs font-semibold text-slate-200 border border-slate-700 transition-all hover:bg-sky-600 hover:text-white hover:border-sky-500 shadow-sm"
        >
          <Eye className="h-4 w-4" />
          <span>View Evidence</span>
        </button>
      </div>
    </div>
  );
}
