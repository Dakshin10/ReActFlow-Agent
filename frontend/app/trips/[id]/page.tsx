'use client';

import { use, useState } from 'react';
import { useTripQuery, usePatchTripMutation } from '@/hooks/useTripWorkspace';
import { useUIStore } from '@/stores/useUIStore';
import { DisruptionRecoveryModal } from '@/components/DisruptionRecoveryModal';
import { ItineraryTimeline } from '@/components/ItineraryTimeline';
import { MapPanel } from '@/components/MapPanel';
import { BudgetOptimizer } from '@/components/BudgetOptimizer';
import { WhyRecommended } from '@/components/WhyRecommended';
import { exportICSFile, exportOfflineBundle } from '@/lib/export-utils';
import {
  Compass,
  Calendar,
  Wallet,
  Users,
  Share2,
  Plus,
  AlertTriangle,
  FileText,
  Bookmark,
  Download,
  CheckCircle2,
  Clock,
  StickyNote,
  RefreshCw,
  ArrowLeft,
  DollarSign,
  ShieldCheck,
  MapPin,
} from 'lucide-react';
import Link from 'next/link';

export type WorkspaceTab =
  | 'overview'
  | 'itinerary'
  | 'budget'
  | 'research'
  | 'notes'
  | 'saved'
  | 'disruptions'
  | 'exports';

export default function TripWorkspacePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data: trip, isLoading } = useTripQuery(id);
  const patchTrip = usePatchTripMutation(id);
  const addToast = useUIStore((s) => s.addToast);

  const [activeTab, setActiveTab] = useState<WorkspaceTab>('overview');
  const [newNote, setNewNote] = useState('');

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newNote.trim()) return;
    try {
      await patchTrip.mutateAsync({ add_note_text: newNote });
      addToast('Workspace note saved!', 'success');
      setNewNote('');
    } catch (err: any) {
      addToast(err.message || 'Failed to add note', 'error');
    }
  };

  if (isLoading) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[60vh]">
        <RefreshCw className="h-8 w-8 animate-spin text-sky-400 mb-3" />
        <p className="text-sm font-semibold text-slate-300">Loading Persistent Workspace...</p>
      </div>
    );
  }

  const itinerary = trip?.itinerary || [];
  const notes = trip?.notes || [];
  const disruptionAlerts = trip?.disruption_alerts || [];
  const hasDisruption = disruptionAlerts.length > 0;

  const totalSpent = itinerary.reduce((acc: number, item: any) => acc + (item.price || 0), 0);

  const tabs: { id: WorkspaceTab; label: string; icon: any; badge?: number }[] = [
    { id: 'overview', label: 'Overview', icon: Compass },
    { id: 'itinerary', label: 'Itinerary & Map', icon: Calendar, badge: itinerary.length },
    { id: 'budget', label: 'Budget Optimizer', icon: Wallet },
    { id: 'research', label: 'Research Claims', icon: ShieldCheck },
    { id: 'notes', label: 'Notes', icon: StickyNote, badge: notes.length },
    { id: 'saved', label: 'Saved Options', icon: Bookmark },
    { id: 'disruptions', label: 'Disruptions', icon: AlertTriangle, badge: disruptionAlerts.length },
    { id: 'exports', label: 'Exports', icon: Download },
  ];

  return (
    <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-8 flex flex-col gap-8">
      {/* Workspace Header */}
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
              Workspace ID: {id}
            </span>
            <span className="inline-flex items-center gap-1 text-xs text-emerald-400 font-semibold uppercase tracking-wider bg-emerald-950/80 border border-emerald-800/80 px-2.5 py-0.5 rounded-full">
              <CheckCircle2 className="h-3 w-3" /> PERSISTENT WORKSPACE
            </span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white mt-1">
            {trip?.user_query || 'Travel Workspace Hub'}
          </h1>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => {
              if (trip?.share_token) {
                navigator.clipboard.writeText(trip.share_token);
                addToast('Workspace share token copied to clipboard!', 'info');
              }
            }}
            className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2.5 text-xs font-bold text-sky-400 border border-sky-800 hover:bg-slate-800 transition-colors shadow-sm"
          >
            <Share2 className="h-4 w-4" />
            <span>Share Workspace</span>
          </button>
        </div>
      </div>

      {/* Disruption Warning Banner */}
      {hasDisruption && (
        <div className="flex items-center justify-between gap-4 rounded-2xl border border-rose-800 bg-rose-950/50 p-4 text-rose-200">
          <div className="flex items-center gap-3">
            <AlertTriangle className="h-6 w-6 text-rose-400 shrink-0" />
            <div>
              <h4 className="text-sm font-bold text-white">⚠ Travel Disruption Detected</h4>
              <p className="text-xs text-rose-300">
                {disruptionAlerts.length} active alert requires review and explicit recovery approval.
              </p>
            </div>
          </div>
          <button
            onClick={() => setActiveTab('disruptions')}
            className="rounded-xl bg-rose-600 px-3.5 py-2 text-xs font-bold text-white hover:bg-rose-500 transition-colors shrink-0"
          >
            View Recovery Options
          </button>
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="flex items-center gap-1 border-b border-slate-800 overflow-x-auto pb-1 scrollbar-none">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center gap-2 px-4 py-3 text-xs font-bold transition-all border-b-2 whitespace-nowrap ${
                isActive
                  ? 'border-sky-500 text-sky-400 bg-slate-900/60 rounded-t-xl'
                  : 'border-transparent text-slate-400 hover:text-slate-200 hover:bg-slate-900/30'
              }`}
            >
              <Icon className="h-4 w-4" />
              <span>{tab.label}</span>
              {tab.badge !== undefined && tab.badge > 0 && (
                <span className="rounded-full bg-slate-800 px-2 py-0.5 text-[10px] font-mono text-slate-300">
                  {tab.badge}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* OVERVIEW TAB */}
      {activeTab === 'overview' && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="md:col-span-2 flex flex-col gap-6">
            <div className="rounded-3xl border border-slate-800 bg-slate-900/60 p-6 flex flex-col gap-4">
              <h3 className="text-lg font-bold text-white">Trip Snapshot</h3>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs">
                <div className="rounded-2xl bg-slate-950 p-3.5 border border-slate-800">
                  <span className="text-slate-400 text-[11px] block">Destination</span>
                  <span className="font-bold text-white text-sm block mt-0.5">Goa, India</span>
                </div>
                <div className="rounded-2xl bg-slate-950 p-3.5 border border-slate-800">
                  <span className="text-slate-400 text-[11px] block">Travelers</span>
                  <span className="font-bold text-white text-sm block mt-0.5">2 Adults</span>
                </div>
                <div className="rounded-2xl bg-slate-950 p-3.5 border border-slate-800">
                  <span className="text-slate-400 text-[11px] block">Est. Budget</span>
                  <span className="font-bold text-emerald-400 text-sm block mt-0.5">₹{totalSpent || 45000}</span>
                </div>
                <div className="rounded-2xl bg-slate-950 p-3.5 border border-slate-800">
                  <span className="text-slate-400 text-[11px] block">Workspace Status</span>
                  <span className="font-bold text-sky-400 text-sm block mt-0.5 uppercase">Active</span>
                </div>
              </div>
            </div>

            <MapPanel />
          </div>

          <div className="flex flex-col gap-6">
            <WhyRecommended
              rankExplanation={{
                budget_fit: 0.95,
                preference_match: 0.90,
                rating_score: 0.92,
                geographic_fit: 0.88,
                authority_score: 0.95,
                confidence_score: 0.94,
                freshness_score: 1.0,
                final_rank_score: 0.93,
                explanation_factors: ['95% Budget Fit', 'Beachfront Resort Match', 'Fresh Verified Facts'],
              }}
            />
          </div>
        </div>
      )}

      {/* ITINERARY TAB */}
      {activeTab === 'itinerary' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          <div className="lg:col-span-2">
            <ItineraryTimeline />
          </div>
          <div>
            <MapPanel />
          </div>
        </div>
      )}

      {/* BUDGET TAB */}
      {activeTab === 'budget' && (
        <BudgetOptimizer targetBudget={50000} />
      )}

      {/* RESEARCH TAB */}
      {activeTab === 'research' && (
        <div className="rounded-3xl border border-slate-800 bg-slate-900/60 p-6 flex flex-col gap-4">
          <h3 className="text-lg font-bold text-white flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-sky-400" /> Linked Research Claims
          </h3>
          <p className="text-xs text-slate-400">
            This workspace is backed by multi-agent factual claim verification and source authority scoring.
          </p>
        </div>
      )}

      {/* NOTES TAB */}
      {activeTab === 'notes' && (
        <div className="flex flex-col gap-4">
          <form onSubmit={handleAddNote} className="flex gap-2">
            <input
              type="text"
              value={newNote}
              onChange={(e) => setNewNote(e.target.value)}
              placeholder="Add workspace note..."
              className="flex-1 rounded-xl border border-slate-800 bg-slate-950 px-4 py-2.5 text-xs text-white focus:border-sky-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={patchTrip.isPending}
              className="rounded-xl bg-sky-600 px-4 py-2.5 text-xs font-bold text-white hover:bg-sky-500 transition-colors"
            >
              Add Note
            </button>
          </form>

          <div className="flex flex-col gap-2">
            {notes.map((note: any, idx: number) => (
              <div key={idx} className="p-4 rounded-2xl border border-slate-800 bg-slate-900/60 text-xs text-slate-200">
                <p>{note.text || note}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* SAVED OPTIONS TAB */}
      {activeTab === 'saved' && (
        <div className="rounded-3xl border border-slate-800 bg-slate-900/60 p-6 text-center text-xs text-slate-400">
          Saved recommendations and hotel bookmarks will appear here.
        </div>
      )}

      {/* DISRUPTIONS TAB */}
      {activeTab === 'disruptions' && (
        <div className="flex flex-col gap-6">
          {disruptionAlerts.length > 0 ? (
            disruptionAlerts.map((alert: any, idx: number) => (
              <DisruptionRecoveryModal key={idx} workspaceId={id} alert={alert} />
            ))
          ) : (
            <div className="rounded-3xl border border-emerald-800/80 bg-emerald-950/40 p-8 text-center text-slate-300 text-sm">
              <CheckCircle2 className="h-8 w-8 text-emerald-400 mx-auto mb-2" />
              <p className="font-bold text-white">No Active Travel Disruptions</p>
              <p className="text-xs text-slate-400 mt-1">All transport schedules and bookings are operating normally.</p>
            </div>
          )}
        </div>
      )}

      {/* EXPORTS TAB */}
      {activeTab === 'exports' && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="rounded-3xl border border-slate-800 bg-slate-900/60 p-6 flex flex-col justify-between gap-4">
            <div>
              <h4 className="text-base font-bold text-white flex items-center gap-2">
                <Calendar className="h-5 w-5 text-sky-400" /> Export iCalendar (.ics)
              </h4>
              <p className="text-xs text-slate-400 mt-1">
                Sync your verified travel itinerary directly with Google Calendar, Apple iCal, or Outlook.
              </p>
            </div>
            <button
              onClick={() => {
                if (trip) {
                  exportICSFile(trip);
                  addToast('Downloaded .ics calendar file!', 'success');
                }
              }}
              className="inline-flex items-center justify-center gap-2 rounded-2xl bg-sky-600 py-3 text-xs font-bold text-white hover:bg-sky-500 transition-colors"
            >
              <Download className="h-4 w-4" /> Download .ics File
            </button>
          </div>

          <div className="rounded-3xl border border-slate-800 bg-slate-900/60 p-6 flex flex-col justify-between gap-4">
            <div>
              <h4 className="text-base font-bold text-white flex items-center gap-2">
                <Download className="h-5 w-5 text-emerald-400" /> Offline Travel Bundle (.json)
              </h4>
              <p className="text-xs text-slate-400 mt-1">
                Download full verified claims, notes, and offline itinerary for offline travel use.
              </p>
            </div>
            <button
              onClick={() => {
                if (trip) {
                  exportOfflineBundle(trip);
                  addToast('Downloaded offline travel bundle!', 'success');
                }
              }}
              className="inline-flex items-center justify-center gap-2 rounded-2xl bg-emerald-600 py-3 text-xs font-bold text-white hover:bg-emerald-500 transition-colors"
            >
              <Download className="h-4 w-4" /> Download Offline Bundle
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
