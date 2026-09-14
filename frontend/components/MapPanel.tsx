'use client';

import { useState } from 'react';
import { MapPin, Navigation, Compass, Layers, Info } from 'lucide-react';

interface MapMarker {
  id: string;
  title: string;
  category: 'hotel' | 'attraction' | 'transit';
  lat: number;
  lng: number;
  location: string;
}

interface MapPanelProps {
  markers?: MapMarker[];
  selectedId?: string;
  onMarkerClick?: (marker: MapMarker) => void;
}

export function MapPanel({ markers, selectedId, onMarkerClick }: MapPanelProps) {
  const defaultMarkers: MapMarker[] = markers || [
    { id: 'ACT-101', title: 'Fontainhas Heritage Walk', category: 'attraction', lat: 15.4989, lng: 73.8278, location: 'Panaji' },
    { id: 'ACT-102', title: 'Reis Magos Fort', category: 'attraction', lat: 15.5012, lng: 73.8054, location: 'Reis Magos' },
    { id: 'ACT-201', title: 'Taj Fort Aguada Resort', category: 'hotel', lat: 15.4912, lng: 73.7742, location: 'Candolim Beach' },
  ];

  const [activeMarker, setActiveMarker] = useState<MapMarker | null>(defaultMarkers[0] || null);

  return (
    <div className="flex flex-col gap-4 rounded-3xl border border-slate-800 bg-slate-900/80 p-5 backdrop-blur-md shadow-xl">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 font-bold text-white text-sm">
          <Compass className="h-4 w-4 text-sky-400" />
          <span>Interactive Map Navigation</span>
        </div>
        <span className="text-[11px] font-mono text-slate-400 bg-slate-950 px-2.5 py-0.5 rounded border border-slate-800">
          MapLibre Canvas
        </span>
      </div>

      {/* Styled Map Container */}
      <div className="relative h-64 w-full overflow-hidden rounded-2xl border border-slate-800 bg-slate-950 p-4 flex flex-col justify-between">
        {/* Background Grid Pattern */}
        <div className="absolute inset-0 bg-[radial-gradient(#1e293b_1px,transparent_1px)] [background-size:16px_16px] opacity-40" />

        {/* Floating Controls */}
        <div className="relative z-10 flex items-center justify-between text-xs">
          <span className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900/90 px-3 py-1.5 font-mono text-sky-300 border border-slate-800 backdrop-blur-sm">
            <Navigation className="h-3.5 w-3.5 text-sky-400 animate-pulse" />
            Goa Coastal Circuit (15.49° N, 73.82° E)
          </span>
        </div>

        {/* Map Markers Overlay */}
        <div className="relative z-10 grid grid-cols-1 sm:grid-cols-3 gap-2">
          {defaultMarkers.map((m) => {
            const isSelected = selectedId === m.id || activeMarker?.id === m.id;
            return (
              <div
                key={m.id}
                onClick={() => {
                  setActiveMarker(m);
                  if (onMarkerClick) onMarkerClick(m);
                }}
                className={`cursor-pointer rounded-xl border p-2.5 transition-all ${
                  isSelected
                    ? 'border-sky-500 bg-sky-950/80 ring-1 ring-sky-500 text-white shadow-lg'
                    : 'border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-700'
                }`}
              >
                <div className="flex items-center gap-2">
                  <MapPin className={`h-4 w-4 ${m.category === 'hotel' ? 'text-indigo-400' : 'text-sky-400'} shrink-0`} />
                  <div className="truncate">
                    <h5 className="text-xs font-bold truncate">{m.title}</h5>
                    <span className="text-[10px] text-slate-400 font-mono block">{m.location}</span>
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        {/* Marker Detail Footer */}
        {activeMarker && (
          <div className="relative z-10 mt-2 rounded-xl bg-slate-900/90 p-2.5 border border-slate-800 text-xs text-slate-300 flex items-center justify-between">
            <span className="flex items-center gap-1.5">
              <Info className="h-3.5 w-3.5 text-sky-400" />
              Selected Venue: <strong className="text-white">{activeMarker.title}</strong>
            </span>
            <span className="font-mono text-[11px] text-slate-400">
              {activeMarker.lat.toFixed(4)}, {activeMarker.lng.toFixed(4)}
            </span>
          </div>
        )}
      </div>
    </div>
  );
}
