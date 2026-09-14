'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { useInitResearchMutation } from '@/hooks/useResearchRun';
import { useUIStore } from '@/stores/useUIStore';
import { Sparkles, Calendar, Users, Wallet, Upload, ArrowRight, Compass, ShieldCheck, Zap } from 'lucide-react';

export default function HomePage() {
  const router = useRouter();
  const initResearch = useInitResearchMutation();
  const addToast = useUIStore((s) => s.addToast);

  const [query, setQuery] = useState('Plan a 4-day luxury trip to Goa with beachfront resort and seafood dining');
  const [destinations, setDestinations] = useState('Goa');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [travelers, setTravelers] = useState(2);
  const [budgetStyle, setBudgetStyle] = useState('luxury');
  const [moodboardFile, setMoodboardFile] = useState<File | null>(null);

  const handleStartPlanning = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) {
      addToast('Please enter a trip query or destination', 'warning');
      return;
    }

    try {
      const destList = destinations.split(',').map((d) => d.trim()).filter(Boolean);
      const res = await initResearch.mutateAsync({
        user_query: query,
        destinations: destList.length > 0 ? destList : ['Goa'],
        categories: ['accommodation', 'transport', 'weather', 'attractions'],
        constraints: {
          travelers,
          budget_style: budgetStyle,
          start_date: startDate,
          end_date: endDate,
        },
      });

      addToast('Research workflow initialized! Redirecting...', 'success');
      router.push(`/research/${res.research_run_id}`);
    } catch (err: any) {
      addToast(err.message || 'Failed to initialize research', 'error');
    }
  };

  return (
    <div className="relative overflow-hidden pt-8 pb-16">
      {/* Dynamic Gradient Background Accents */}
      <div className="absolute top-1/4 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[600px] h-[600px] bg-gradient-to-tr from-sky-500/20 via-indigo-500/10 to-emerald-500/10 blur-[120px] rounded-full pointer-events-none" />

      <div className="mx-auto max-w-5xl px-4 sm:px-6 lg:px-8 relative z-10">
        {/* Hero Banner */}
        <div className="text-center max-w-3xl mx-auto mb-10">
          <div className="inline-flex items-center gap-2 rounded-full border border-sky-800/80 bg-sky-950/60 px-4 py-1.5 text-xs font-semibold text-sky-300 backdrop-blur-md mb-6 shadow-lg shadow-sky-950/40">
            <Sparkles className="h-3.5 w-3.5 text-sky-400 animate-pulse" />
            <span>Multi-Agent Autonomous Travel Intelligence</span>
          </div>

          <h1 className="text-4xl sm:text-6xl font-black tracking-tight text-white leading-tight">
            Evidence-First Travel Research & <span className="bg-gradient-to-r from-sky-400 via-indigo-300 to-emerald-400 bg-clip-text text-transparent">Itinerary Synthesis</span>
          </h1>

          <p className="mt-4 text-base sm:text-lg text-slate-300 leading-relaxed">
            Deterministic claim verification, real-time supplier freshness checks, and automated disruption recovery without LLM hallucination.
          </p>
        </div>

        {/* Planning Form Card */}
        <form
          onSubmit={handleStartPlanning}
          className="rounded-3xl border border-slate-800 bg-slate-900/80 p-6 sm:p-8 backdrop-blur-xl shadow-2xl shadow-slate-950 flex flex-col gap-6"
        >
          {/* Main Query Input */}
          <div className="flex flex-col gap-2">
            <label className="text-xs font-bold uppercase tracking-wider text-slate-300 flex items-center gap-1.5">
              <Compass className="h-4 w-4 text-sky-400" />
              What travel experience are you looking for?
            </label>
            <textarea
              rows={3}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="e.g. 5-day family trip to Tokyo with Michelin dining, high-speed train tickets, and luxury hotel near Shibuya"
              className="w-full rounded-2xl border border-slate-700 bg-slate-950 p-4 text-sm sm:text-base text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500 transition-all shadow-inner"
            />
          </div>

          {/* Form Grid Parameters */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {/* Destinations */}
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-semibold text-slate-300">Destinations</label>
              <input
                type="text"
                value={destinations}
                onChange={(e) => setDestinations(e.target.value)}
                placeholder="e.g. Goa, Mumbai"
                className="rounded-xl border border-slate-800 bg-slate-950 px-3.5 py-2.5 text-sm text-white focus:border-sky-500 focus:outline-none"
              />
            </div>

            {/* Dates */}
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-semibold text-slate-300 flex items-center gap-1">
                <Calendar className="h-3.5 w-3.5 text-sky-400" /> Dates
              </label>
              <div className="grid grid-cols-2 gap-1">
                <input
                  type="date"
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                  className="rounded-xl border border-slate-800 bg-slate-950 px-2 py-2 text-xs text-slate-200 focus:border-sky-500 focus:outline-none"
                />
                <input
                  type="date"
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                  className="rounded-xl border border-slate-800 bg-slate-950 px-2 py-2 text-xs text-slate-200 focus:border-sky-500 focus:outline-none"
                />
              </div>
            </div>

            {/* Travelers Count */}
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-semibold text-slate-300 flex items-center gap-1">
                <Users className="h-3.5 w-3.5 text-sky-400" /> Travelers
              </label>
              <select
                value={travelers}
                onChange={(e) => setTravelers(parseInt(e.target.value, 10))}
                className="rounded-xl border border-slate-800 bg-slate-950 px-3.5 py-2.5 text-sm text-white focus:border-sky-500 focus:outline-none"
              >
                <option value={1}>1 Solo Traveler</option>
                <option value={2}>2 Adults (Couple)</option>
                <option value={3}>3 Adults / Family</option>
                <option value={4}>4+ Group Trip</option>
              </select>
            </div>

            {/* Budget Style */}
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-semibold text-slate-300 flex items-center gap-1">
                <Wallet className="h-3.5 w-3.5 text-sky-400" /> Budget Style
              </label>
              <select
                value={budgetStyle}
                onChange={(e) => setBudgetStyle(e.target.value)}
                className="rounded-xl border border-slate-800 bg-slate-950 px-3.5 py-2.5 text-sm text-white focus:border-sky-500 focus:outline-none"
              >
                <option value="budget">Backpacker / Budget</option>
                <option value="moderate">Moderate Comfort</option>
                <option value="luxury">Luxury / Boutique</option>
              </select>
            </div>
          </div>

          {/* Optional Moodboard Upload */}
          <div className="rounded-2xl border border-dashed border-slate-800 bg-slate-950/60 p-4 transition-all hover:border-slate-700">
            <div className="flex flex-col sm:flex-row items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-900 border border-slate-800 text-sky-400 shrink-0">
                  <Upload className="h-5 w-5" />
                </div>
                <div>
                  <h4 className="text-xs font-semibold text-white">Optional Moodboard & Vision Board</h4>
                  <p className="text-[11px] text-slate-400">
                    Upload an inspiration image to extract aesthetic and accommodation style preferences.
                  </p>
                </div>
              </div>
              <label className="cursor-pointer rounded-xl bg-slate-800 px-4 py-2 text-xs font-semibold text-slate-200 border border-slate-700 hover:bg-slate-700 transition-colors shrink-0">
                <span>{moodboardFile ? moodboardFile.name : 'Choose File'}</span>
                <input
                  type="file"
                  accept="image/*"
                  onChange={(e) => setMoodboardFile(e.target.files?.[0] || null)}
                  className="hidden"
                />
              </label>
            </div>
          </div>

          {/* Submit Action */}
          <button
            type="submit"
            disabled={initResearch.isPending}
            className="w-full flex items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-sky-500 via-indigo-500 to-emerald-500 py-4 text-base font-bold text-white shadow-xl shadow-sky-500/20 hover:opacity-95 transition-all disabled:opacity-50"
          >
            {initResearch.isPending ? (
              <span>Initializing Multi-Agent Intelligence...</span>
            ) : (
              <>
                <span>Start Autonomous Travel Research</span>
                <ArrowRight className="h-5 w-5" />
              </>
            )}
          </button>
        </form>

        {/* Feature Highlights */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mt-12">
          <div className="flex items-start gap-3 rounded-2xl border border-slate-800 bg-slate-900/40 p-4">
            <ShieldCheck className="h-5 w-5 text-emerald-400 shrink-0 mt-0.5" />
            <div>
              <h4 className="text-xs font-bold text-white">Evidence Traceability</h4>
              <p className="text-[11px] text-slate-400 mt-0.5">
                Every extracted price and opening hour is backed by independent source claims.
              </p>
            </div>
          </div>

          <div className="flex items-start gap-3 rounded-2xl border border-slate-800 bg-slate-900/40 p-4">
            <Zap className="h-5 w-5 text-sky-400 shrink-0 mt-0.5" />
            <div>
              <h4 className="text-xs font-bold text-white">Real-Time Progress SSE</h4>
              <p className="text-[11px] text-slate-400 mt-0.5">
                Stream real-time task updates and source verification events with zero page reloads.
              </p>
            </div>
          </div>

          <div className="flex items-start gap-3 rounded-2xl border border-slate-800 bg-slate-900/40 p-4">
            <Compass className="h-5 w-5 text-indigo-400 shrink-0 mt-0.5" />
            <div>
              <h4 className="text-xs font-bold text-white">Deterministic Ranking</h4>
              <p className="text-[11px] text-slate-400 mt-0.5">
                Multi-signal mathematical scoring ensures rankings reflect verified data, not arbitrary LLM choices.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
