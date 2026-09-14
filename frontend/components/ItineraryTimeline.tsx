'use client';

import { useState } from 'react';
import { ConfidenceBadge } from './ConfidenceBadge';
import { Calendar, Clock, MapPin, Navigation, Plus, Trash2, Edit3, AlertTriangle, CheckCircle2, ChevronDown, ChevronUp } from 'lucide-react';
import { formatCurrency } from '@/lib/utils';

export interface ActivityItem {
  id: string;
  title: string;
  description?: string;
  startTime: string;
  endTime: string;
  location?: string;
  cost?: number;
  transitMinutes?: number;
  confidence?: number;
  conflict?: boolean;
}

interface DaySchedule {
  dayIndex: number;
  theme: string;
  activities: ActivityItem[];
}

interface ItineraryTimelineProps {
  days?: DaySchedule[];
  onSelectActivity?: (activity: ActivityItem) => void;
}

export function ItineraryTimeline({ days, onSelectActivity }: ItineraryTimelineProps) {
  const defaultDays: DaySchedule[] = days || [
    {
      dayIndex: 1,
      theme: 'Panaji Heritage & Latin Quarter Walk',
      activities: [
        {
          id: 'ACT-101',
          title: 'Fontainhas Heritage Walk',
          description: 'Guided walking tour through colorful Portuguese villas and cafes.',
          startTime: '09:00',
          endTime: '11:30',
          location: 'Fontainhas, Panaji',
          cost: 1500,
          transitMinutes: 20,
          confidence: 0.95,
        },
        {
          id: 'ACT-102',
          title: 'Reis Magos Fort Sunset View',
          description: 'Explore 16th-century fort overlooking Mandovi River.',
          startTime: '16:00',
          endTime: '18:30',
          location: 'Reis Magos, Bardez',
          cost: 800,
          transitMinutes: 45,
          confidence: 0.92,
        },
      ],
    },
    {
      dayIndex: 2,
      theme: 'South Goa Pristine Beaches & Cape Fort',
      activities: [
        {
          id: 'ACT-201',
          title: 'Palolem Beach Relaxation',
          description: 'Crescent beach stroll & kayaking.',
          startTime: '10:00',
          endTime: '13:00',
          location: 'Palolem Beach, Canacona',
          cost: 2200,
          transitMinutes: 30,
          confidence: 0.88,
          conflict: true, // opening hours conflict alert
        },
      ],
    },
  ];

  const [selectedDay, setSelectedDay] = useState<number>(1);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const currentSchedule = defaultDays.find((d) => d.dayIndex === selectedDay) || defaultDays[0];

  return (
    <div className="flex flex-col gap-6">
      {/* Day Selector Pills */}
      <div className="flex items-center gap-2 overflow-x-auto pb-2 border-b border-slate-800 scrollbar-none">
        {defaultDays.map((day) => (
          <button
            key={day.dayIndex}
            onClick={() => setSelectedDay(day.dayIndex)}
            className={`flex items-center gap-2 px-4 py-2.5 rounded-2xl text-xs font-bold transition-all whitespace-nowrap border ${
              selectedDay === day.dayIndex
                ? 'bg-sky-600 text-white border-sky-500 shadow-lg shadow-sky-600/30'
                : 'bg-slate-900 text-slate-400 border-slate-800 hover:bg-slate-800 hover:text-white'
            }`}
          >
            <Calendar className="h-3.5 w-3.5" />
            <span>Day {day.dayIndex}</span>
          </button>
        ))}
      </div>

      {/* Selected Day Theme Banner */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 flex items-center justify-between">
        <div>
          <span className="text-[11px] font-bold uppercase tracking-wider text-sky-400">Selected Day Schedule</span>
          <h3 className="text-lg font-extrabold text-white mt-0.5">{currentSchedule.theme}</h3>
        </div>
        <span className="text-xs font-mono text-slate-400 bg-slate-950 px-3 py-1 rounded-xl border border-slate-800">
          {currentSchedule.activities.length} Activities
        </span>
      </div>

      {/* Activity Timeline List */}
      <div className="flex flex-col gap-4">
        {currentSchedule.activities.map((act, idx) => {
          const isExpanded = expandedId === act.id;
          return (
            <div key={act.id} className="flex flex-col gap-2">
              {/* Transit segment indicator */}
              {act.transitMinutes && act.transitMinutes > 0 && (
                <div className="flex items-center gap-2 text-[11px] text-slate-400 pl-6 font-mono">
                  <Navigation className="h-3 w-3 text-sky-400" />
                  <span>{act.transitMinutes} min transit window to next venue</span>
                </div>
              )}

              <div
                onClick={() => {
                  setExpandedId(isExpanded ? null : act.id);
                  if (onSelectActivity) onSelectActivity(act);
                }}
                className={`cursor-pointer rounded-2xl border p-4 transition-all ${
                  isExpanded
                    ? 'border-sky-500 bg-slate-900 shadow-xl'
                    : 'border-slate-800 bg-slate-900/60 hover:border-slate-700'
                }`}
              >
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="flex items-start gap-3">
                    <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-sky-950 text-sky-400 font-bold text-xs border border-sky-800 shrink-0">
                      {act.startTime}
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <h4 className="text-sm font-bold text-white">{act.title}</h4>
                        {act.conflict && (
                          <span className="inline-flex items-center gap-1 rounded bg-rose-950/80 px-2 py-0.5 text-[10px] font-bold text-rose-400 border border-rose-800">
                            <AlertTriangle className="h-3 w-3" /> Conflict Detected
                          </span>
                        )}
                      </div>
                      {act.location && (
                        <span className="text-xs text-slate-400 flex items-center gap-1 mt-0.5">
                          <MapPin className="h-3 w-3 text-sky-400" /> {act.location}
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-3 justify-between sm:justify-end">
                    {act.cost !== undefined && (
                      <span className="text-sm font-extrabold text-emerald-400">{formatCurrency(act.cost)}</span>
                    )}
                    <ConfidenceBadge confidence={act.confidence} />
                    {isExpanded ? <ChevronUp className="h-4 w-4 text-slate-400" /> : <ChevronDown className="h-4 w-4 text-slate-400" />}
                  </div>
                </div>

                {/* Expanded Details */}
                {isExpanded && (
                  <div className="mt-3 pt-3 border-t border-slate-800 flex flex-col gap-2 text-xs text-slate-300">
                    <p>{act.description}</p>
                    <div className="flex items-center gap-2 font-mono text-[11px] text-slate-400 mt-1">
                      <Clock className="h-3.5 w-3.5" /> Schedule: {act.startTime} – {act.endTime}
                    </div>
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
