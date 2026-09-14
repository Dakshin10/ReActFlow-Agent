'use client';

import { useUIStore } from '@/stores/useUIStore';
import { SourceBadge } from './SourceBadge';
import { ConfidenceBadge } from './ConfidenceBadge';
import { FreshnessBadge } from './FreshnessBadge';
import { ConflictAlert } from './ConflictAlert';
import { formatTimestamp } from '@/lib/utils';
import { X, ShieldCheck, Clock, FileText, Globe, Database, Hash, AlertTriangle } from 'lucide-react';

export function EvidenceDrawer() {
  const { isDrawerOpen, selectedFinding, selectedClaim, closeDrawer } = useUIStore();

  if (!isDrawerOpen || !selectedFinding) return null;

  const claim = selectedClaim || selectedFinding.verified_claim?.primary_evidence || selectedFinding.raw_evidence;

  return (
    <div className="fixed inset-0 z-50 overflow-hidden bg-slate-950/70 backdrop-blur-sm transition-opacity">
      <div className="fixed inset-y-0 right-0 flex max-w-full pl-10">
        <div className="w-screen max-w-md bg-slate-900 border-l border-slate-800 p-6 shadow-2xl overflow-y-auto flex flex-col justify-between">
          <div className="flex flex-col gap-6">
            {/* Drawer Header */}
            <div className="flex items-start justify-between border-b border-slate-800 pb-4">
              <div>
                <span className="text-xs uppercase font-semibold text-sky-400 tracking-wider">
                  Evidence Traceability Audit
                </span>
                <h2 className="text-xl font-bold text-white mt-0.5">{selectedFinding.title}</h2>
                <span className="text-xs text-slate-400 font-mono">Entity ID: {selectedFinding.entity_id}</span>
              </div>
              <button
                onClick={closeDrawer}
                className="rounded-lg bg-slate-800 p-2 text-slate-400 hover:text-white transition-colors border border-slate-700"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {claim ? (
              <div className="flex flex-col gap-5">
                {/* Claim Badges */}
                <div className="flex flex-wrap items-center gap-2">
                  <SourceBadge authority={claim.source_authority} sourceName={claim.source} />
                  <ConfidenceBadge confidence={claim.confidence} />
                  <FreshnessBadge status={claim.freshness_status} />
                </div>

                {/* Claim Statement */}
                <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-4">
                  <span className="text-xs font-medium text-slate-400 flex items-center gap-1.5 mb-1.5">
                    <FileText className="h-4 w-4 text-sky-400" />
                    Extracted Fact Claim
                  </span>
                  <p className="text-sm font-semibold text-white leading-relaxed">{claim.claim_text}</p>
                </div>

                {/* Evidence Excerpt */}
                <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-4">
                  <span className="text-xs font-medium text-slate-400 flex items-center gap-1.5 mb-1.5">
                    <Database className="h-4 w-4 text-emerald-400" />
                    Source Excerpt / Context
                  </span>
                  <blockquote className="border-l-2 border-emerald-500 pl-3 text-xs italic text-slate-300">
                    "{claim.evidence_excerpt || 'No raw text excerpt available.'}"
                  </blockquote>
                </div>

                {/* Structured Value JSON */}
                {claim.structured_value && Object.keys(claim.structured_value).length > 0 && (
                  <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-4">
                    <span className="text-xs font-medium text-slate-400 flex items-center gap-1.5 mb-2">
                      <Hash className="h-4 w-4 text-indigo-400" />
                      Structured Normalization
                    </span>
                    <pre className="rounded-lg bg-slate-900 p-3 text-[11px] font-mono text-sky-300 overflow-x-auto border border-slate-800">
                      {JSON.stringify(claim.structured_value, null, 2)}
                    </pre>
                  </div>
                )}

                {/* Provenance & Timestamps */}
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                    <span className="text-slate-400 text-[11px] block">Source</span>
                    <span className="font-semibold text-slate-200 truncate block mt-0.5">{claim.source}</span>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                    <span className="text-slate-400 text-[11px] block">Retrieved At</span>
                    <span className="font-semibold text-slate-200 block mt-0.5">{formatTimestamp(claim.retrieved_at)}</span>
                  </div>
                </div>

                {/* Conflicts if present */}
                {selectedFinding.conflicts && selectedFinding.conflicts.length > 0 && (
                  <ConflictAlert conflicts={selectedFinding.conflicts} />
                )}
              </div>
            ) : (
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-6 text-center text-sm text-slate-400">
                <AlertTriangle className="h-8 w-8 text-amber-400 mx-auto mb-2" />
                <p className="font-semibold text-slate-300">Evidence Unavailable</p>
                <p className="text-xs text-slate-500 mt-1">
                  This finding does not contain direct source evidence provenance.
                </p>
              </div>
            )}
          </div>

          <div className="pt-6 border-t border-slate-800 mt-6">
            <button
              onClick={closeDrawer}
              className="w-full rounded-xl bg-slate-800 py-2.5 text-xs font-semibold text-white hover:bg-slate-700 transition-colors border border-slate-700"
            >
              Close Evidence Audit
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
