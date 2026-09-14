'use client';

import { useState } from 'react';
import { useDisruptionRecoverMutation } from '@/hooks/useTripWorkspace';
import { useUIStore } from '@/stores/useUIStore';
import { AlertTriangle, CheckCircle2, Clock, ExternalLink, ShieldCheck, DollarSign, RefreshCw, X } from 'lucide-react';

interface DisruptionAlert {
  alert_id: string;
  type?: string;
  headline?: string;
  affected_activity?: string;
  impact_summary?: string;
  alternative_options?: {
    option_id: string;
    title: string;
    new_timing?: string;
    additional_cost?: number;
    travel_time?: string;
    affected_activities?: string[];
    confidence?: number;
    evidence_source?: string;
    action_link?: string;
  }[];
}

interface DisruptionRecoveryModalProps {
  workspaceId: string;
  alert: DisruptionAlert;
  onClose?: () => void;
  onSuccess?: () => void;
}

export function DisruptionRecoveryModal({
  workspaceId,
  alert,
  onClose,
  onSuccess,
}: DisruptionRecoveryModalProps) {
  const recoverMutation = useDisruptionRecoverMutation(workspaceId);
  const addToast = useUIStore((s) => s.addToast);

  const defaultOptions = alert.alternative_options || [
    {
      option_id: 'REC-OPT-EXPRESS',
      title: 'Private Express Transfer',
      new_timing: 'Departs 15:30 (Shifts itinerary by +45m)',
      additional_cost: 1200,
      travel_time: '1h 15m',
      affected_activities: ['Beach Resort Check-in'],
      confidence: 0.95,
      evidence_source: 'Official Goa Transit Authority',
      action_link: 'https://goa.gov.in/transit-booking',
    },
    {
      option_id: 'REC-OPT-SHUTTLE',
      title: 'Shared Resort Shuttle',
      new_timing: 'Departs 16:45',
      additional_cost: 350,
      travel_time: '2h 00m',
      affected_activities: ['Beach Resort Check-in', 'Sunset Dinner'],
      confidence: 0.88,
      evidence_source: 'Resort Concierge',
    },
  ];

  const [selectedOptionId, setSelectedOptionId] = useState<string>(defaultOptions[0]?.option_id || '');
  const [approvedOption, setApprovedOption] = useState<any | null>(null);

  const selectedOption = defaultOptions.find((o) => o.option_id === selectedOptionId) || defaultOptions[0];

  const handleApproveAndRecover = async () => {
    if (!selectedOption) return;

    try {
      const result = await recoverMutation.mutateAsync({
        alert_id: alert.alert_id,
        replacement_option: selectedOption,
        approved: true,
      });

      setApprovedOption(selectedOption);
      addToast('Disruption recovery approved & itinerary updated!', 'success');

      if (onSuccess) onSuccess();
    } catch (err: any) {
      addToast(err.message || 'Failed to execute disruption recovery', 'error');
    }
  };

  return (
    <div className="flex flex-col gap-5 rounded-3xl border border-rose-800/80 bg-rose-950/40 p-6 text-slate-100 shadow-2xl backdrop-blur-md">
      {/* Warning Header */}
      <div className="flex items-start justify-between border-b border-rose-900/80 pb-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-rose-900/80 border border-rose-700 text-rose-400 shrink-0">
            <AlertTriangle className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-bold uppercase tracking-wider text-rose-400">⚠ Disruption Detected</span>
              <span className="text-[11px] font-mono text-slate-400 bg-slate-900 px-2 py-0.5 rounded">
                ID: {alert.alert_id}
              </span>
            </div>
            <h3 className="text-lg font-bold text-white mt-0.5">
              {alert.headline || 'Transport Schedule Disruption'}
            </h3>
          </div>
        </div>

        {onClose && (
          <button onClick={onClose} className="text-slate-400 hover:text-white transition-colors">
            <X className="h-5 w-5" />
          </button>
        )}
      </div>

      {/* Affected Context */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
        <div className="rounded-xl bg-slate-900/80 p-3 border border-slate-800">
          <span className="text-slate-400 font-semibold block">Affected Activity</span>
          <span className="text-rose-300 font-bold mt-0.5 block">
            {alert.affected_activity || 'Flight Connection / Airport Transfer'}
          </span>
        </div>
        <div className="rounded-xl bg-slate-900/80 p-3 border border-slate-800">
          <span className="text-slate-400 font-semibold block">Impact Summary</span>
          <span className="text-slate-200 mt-0.5 block">
            {alert.impact_summary || 'Connecting transit delayed by 45m due to weather.'}
          </span>
        </div>
      </div>

      {/* Alternative Options Selector */}
      <div className="flex flex-col gap-3">
        <label className="text-xs font-bold uppercase tracking-wider text-slate-300">
          Available Recovery Options (Explicit Approval Required)
        </label>
        <div className="grid grid-cols-1 gap-3">
          {defaultOptions.map((option) => {
            const isSelected = selectedOptionId === option.option_id;
            return (
              <div
                key={option.option_id}
                onClick={() => setSelectedOptionId(option.option_id)}
                className={`cursor-pointer rounded-2xl border p-4 transition-all ${
                  isSelected
                    ? 'border-sky-500 bg-slate-900/90 ring-1 ring-sky-500 shadow-lg'
                    : 'border-slate-800 bg-slate-950/60 hover:border-slate-700'
                }`}
              >
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <input
                      type="radio"
                      checked={isSelected}
                      onChange={() => setSelectedOptionId(option.option_id)}
                      className="accent-sky-500"
                    />
                    <div>
                      <h4 className="text-sm font-bold text-white">{option.title}</h4>
                      <span className="text-xs text-sky-300 flex items-center gap-1 mt-0.5">
                        <Clock className="h-3.5 w-3.5" /> {option.new_timing}
                      </span>
                    </div>
                  </div>

                  <div className="text-left sm:text-right shrink-0">
                    <span className="text-sm font-extrabold text-amber-400 block">
                      +{option.additional_cost ? `₹${option.additional_cost}` : 'No Extra Cost'}
                    </span>
                    <span className="text-[11px] text-slate-400 font-mono block">Duration: {option.travel_time}</span>
                  </div>
                </div>

                {option.affected_activities && (
                  <div className="mt-2 pt-2 border-t border-slate-800 text-[11px] text-slate-400 flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-slate-300">Adjusts:</span>
                    {option.affected_activities.map((act) => (
                      <span key={act} className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                        {act}
                      </span>
                    ))}
                    {option.evidence_source && (
                      <span className="ml-auto text-emerald-400 flex items-center gap-1">
                        <ShieldCheck className="h-3 w-3" /> {option.evidence_source}
                      </span>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Approved State Notice & Provider Action Link */}
      {approvedOption ? (
        <div className="rounded-2xl border border-emerald-800/80 bg-emerald-950/60 p-4 flex flex-col gap-2">
          <div className="flex items-center gap-2 font-bold text-emerald-300 text-sm">
            <CheckCircle2 className="h-5 w-5 text-emerald-400" />
            <span>Recovery Plan Approved & Applied to Workspace Itinerary</span>
          </div>
          <p className="text-xs text-slate-300">
            Audit Event logged: <span className="font-mono text-emerald-200">{approvedOption.title}</span> applied.
          </p>

          <div className="mt-2 rounded-xl bg-slate-900 p-3 border border-slate-800 text-xs text-slate-300 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <span>Direct Provider Link: Confirmation required with provider.</span>
            {approvedOption.action_link ? (
              <a
                href={approvedOption.action_link}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 font-bold text-sky-400 hover:text-sky-300 underline"
              >
                <span>Confirm Booking with Provider</span>
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            ) : (
              <span className="text-slate-500 italic">No live booking API available</span>
            )}
          </div>
        </div>
      ) : (
        /* Explicit Action Approval Button */
        <button
          onClick={handleApproveAndRecover}
          disabled={recoverMutation.isPending}
          className="w-full inline-flex items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-sky-500 to-indigo-600 py-3.5 text-sm font-bold text-white shadow-xl shadow-sky-500/20 hover:opacity-95 transition-all disabled:opacity-50"
        >
          {recoverMutation.isPending ? (
            <span className="flex items-center gap-2">
              <RefreshCw className="h-4 w-4 animate-spin" /> Executing Recovery Option...
            </span>
          ) : (
            <>
              <CheckCircle2 className="h-4 w-4" />
              <span>Approve & Apply Selected Recovery Option</span>
            </>
          )}
        </button>
      )}
    </div>
  );
}
