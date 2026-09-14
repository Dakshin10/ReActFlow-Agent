'use client';

import { use } from 'react';
import { useResearchSSE } from '@/hooks/useResearchSSE';
import { useResearchRunQuery, useResearchFindingsQuery } from '@/hooks/useResearchRun';
import { useUIStore } from '@/stores/useUIStore';
import { ResearchProgress } from '@/components/ResearchProgress';
import { ResearchTaskList } from '@/components/ResearchTaskList';
import { ResearchStats } from '@/components/ResearchStats';
import { FindingCard } from '@/components/FindingCard';
import { EvidenceDrawer } from '@/components/EvidenceDrawer';
import { FilterSortBar } from '@/components/FilterSortBar';
import { ResearchFinding } from '@/types/api';
import { Loader2, SearchX, RefreshCw, ArrowLeft, ShieldCheck } from 'lucide-react';
import Link from 'next/link';

export default function ResearchPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);

  // TanStack Query for static backend state
  const { data: run, isLoading: isRunLoading, refetch: refetchRun } = useResearchRunQuery(id);
  const { data: findings = [], isLoading: isFindingsLoading } = useResearchFindingsQuery(id);

  // Real-time SSE stream hook
  const { currentPhase, isStreaming, isCompleted, reconnectCount } = useResearchSSE(id);

  // UI state store filters
  const { filters, sortKey } = useUIStore();

  // Combine tasks from SSE and REST API
  const tasks = run?.tasks || [];
  const status = run?.status || (isCompleted ? 'COMPLETED' : 'RUNNING');
  const completeness = run?.overall_completeness ?? (isCompleted ? 1.0 : 0.4);

  // Filter findings
  const filteredFindings = findings.filter((f) => {
    if (filters.category !== 'all' && f.category.toLowerCase() !== filters.category.toLowerCase()) {
      return false;
    }
    const evidence = f.verified_claim?.primary_evidence || f.raw_evidence;
    const conf = f.verified_claim?.confidence ?? evidence?.confidence ?? 0;
    if (conf < filters.minConfidence) return false;

    const auth = f.verified_claim?.authority_tier ?? evidence?.source_authority;
    if (filters.authority !== 'all' && auth !== filters.authority) return false;

    const fresh = f.verified_claim?.freshness_status ?? evidence?.freshness_status;
    if (filters.freshness !== 'all' && fresh !== filters.freshness) return false;

    if (filters.minRating > 0 && (f.rating === undefined || f.rating < filters.minRating)) return false;

    if (filters.minPrice !== undefined && (f.price === undefined || f.price < filters.minPrice)) return false;
    if (filters.maxPrice !== undefined && (f.price === undefined || f.price > filters.maxPrice)) return false;

    return true;
  });

  // Sort findings
  const sortedFindings = [...filteredFindings].sort((a, b) => {
    if (sortKey === 'price_asc') return (a.price ?? Infinity) - (b.price ?? Infinity);
    if (sortKey === 'price_desc') return (b.price ?? -1) - (a.price ?? -1);
    if (sortKey === 'confidence') {
      const confA = a.verified_claim?.confidence ?? 0;
      const confB = b.verified_claim?.confidence ?? 0;
      return confB - confA;
    }
    if (sortKey === 'rating') return (b.rating ?? 0) - (a.rating ?? 0);
    if (sortKey === 'distance') return (a.distance_km ?? Infinity) - (b.distance_km ?? Infinity);
    // Default 'recommended': rank score
    return (b.recommendation_score ?? 0) - (a.recommendation_score ?? 0);
  });

  return (
    <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-8 flex flex-col gap-8">
      {/* Header Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-800 pb-6">
        <div>
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-white transition-colors mb-2"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Planner
          </Link>
          <div className="flex items-center gap-2">
            <span className="text-xs font-mono text-slate-400 bg-slate-900 border border-slate-800 px-2 py-0.5 rounded">
              Run ID: {id}
            </span>
            <span className="text-xs text-sky-400 font-semibold uppercase tracking-wider">Research Dashboard</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white mt-1">
            {run?.user_query || 'Travel Intelligence Research Run'}
          </h1>
        </div>

        <button
          onClick={() => refetchRun()}
          className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-slate-200 border border-slate-800 hover:bg-slate-800 transition-colors self-start sm:self-auto"
        >
          <RefreshCw className="h-4 w-4" />
          <span>Refresh Data</span>
        </button>
      </div>

      {/* Progress & Task Breakdown Section */}
      <ResearchProgress
        currentPhase={currentPhase}
        completeness={completeness}
        status={status}
        isStreaming={isStreaming}
        reconnectCount={reconnectCount}
      />

      {/* Research Stats Overview */}
      <ResearchStats run={run} findings={findings} />

      {/* Tasks Breakdown */}
      <ResearchTaskList tasks={tasks} />

      {/* Filter and Sort Toolbar */}
      <FilterSortBar />

      {/* Evidence Findings Grid */}
      <div className="flex flex-col gap-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold text-white flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-sky-400" />
            Verified Evidence Findings ({sortedFindings.length})
          </h2>
        </div>

        {isFindingsLoading && sortedFindings.length === 0 ? (
          <div className="flex flex-col items-center justify-center p-12 rounded-2xl border border-slate-800 bg-slate-900/40 text-center">
            <Loader2 className="h-8 w-8 animate-spin text-sky-400 mb-3" />
            <p className="text-sm font-semibold text-slate-300">Extracting & Verifying Factual Claims...</p>
            <p className="text-xs text-slate-500 mt-1">Comparing source authority and checking freshness</p>
          </div>
        ) : sortedFindings.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {sortedFindings.map((finding) => (
              <FindingCard key={finding.finding_id} finding={finding} />
            ))}
          </div>
        ) : (
          <div className="flex flex-col items-center justify-center p-12 rounded-2xl border border-slate-800 bg-slate-900/40 text-center">
            <SearchX className="h-10 w-10 text-slate-500 mb-3" />
            <p className="text-sm font-semibold text-slate-300">No findings match selected filters</p>
            <p className="text-xs text-slate-500 mt-1">Try broadening your search criteria or resetting filters.</p>
          </div>
        )}
      </div>

      {/* Evidence Drawer slide-over */}
      <EvidenceDrawer />
    </div>
  );
}
