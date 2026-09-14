'use client';

import { useUIStore, SortOption } from '@/stores/useUIStore';
import { useRouter, usePathname, useSearchParams } from 'next/navigation';
import { useEffect } from 'react';
import { Filter, ArrowUpDown, RefreshCw, SlidersHorizontal } from 'lucide-react';

export function FilterSortBar() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const {
    filters,
    sortKey,
    setCategoryFilter,
    setAuthorityFilter,
    setFreshnessFilter,
    setMinConfidence,
    setMinRating,
    setSortKey,
    resetFilters,
  } = useUIStore();

  // Sync state with URL params on mount
  useEffect(() => {
    const cat = searchParams.get('category');
    if (cat) setCategoryFilter(cat);

    const auth = searchParams.get('authority');
    if (auth) setAuthorityFilter(auth);

    const fresh = searchParams.get('freshness');
    if (fresh) setFreshnessFilter(fresh);

    const conf = searchParams.get('confidence');
    if (conf) setMinConfidence(parseFloat(conf));

    const sort = searchParams.get('sort');
    if (sort) setSortKey(sort as SortOption);
  }, [searchParams, setCategoryFilter, setAuthorityFilter, setFreshnessFilter, setMinConfidence, setSortKey]);

  // Update URL params when state changes
  const updateURL = (key: string, value: string) => {
    const params = new URLSearchParams(searchParams.toString());
    if (value && value !== 'all' && value !== '0') {
      params.set(key, value);
    } else {
      params.delete(key);
    }
    router.replace(`${pathname}?${params.toString()}`, { scroll: false });
  };

  return (
    <div className="flex flex-col gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4 backdrop-blur-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <SlidersHorizontal className="h-4 w-4 text-sky-400" />
          <span>Research Findings Filters</span>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => {
              resetFilters();
              router.replace(pathname, { scroll: false });
            }}
            className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-white transition-colors"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Reset Filters</span>
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 text-xs">
        {/* Category */}
        <div className="flex flex-col gap-1">
          <label className="text-[11px] font-medium text-slate-400">Category</label>
          <select
            value={filters.category}
            onChange={(e) => {
              setCategoryFilter(e.target.value);
              updateURL('category', e.target.value);
            }}
            className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-slate-200 focus:border-sky-500 focus:outline-none"
          >
            <option value="all">All Categories</option>
            <option value="accommodation">Hotels & Stay</option>
            <option value="transport">Transport</option>
            <option value="flights">Flights</option>
            <option value="weather">Weather</option>
            <option value="attractions">Attractions</option>
            <option value="visa">Visa & Entry</option>
          </select>
        </div>

        {/* Source Authority */}
        <div className="flex flex-col gap-1">
          <label className="text-[11px] font-medium text-slate-400">Source Tier</label>
          <select
            value={filters.authority}
            onChange={(e) => {
              setAuthorityFilter(e.target.value);
              updateURL('authority', e.target.value);
            }}
            className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-slate-200 focus:border-sky-500 focus:outline-none"
          >
            <option value="all">All Sources</option>
            <option value="official">Official Sources</option>
            <option value="partner">Verified Partners</option>
            <option value="community">Community</option>
          </select>
        </div>

        {/* Freshness */}
        <div className="flex flex-col gap-1">
          <label className="text-[11px] font-medium text-slate-400">Freshness</label>
          <select
            value={filters.freshness}
            onChange={(e) => {
              setFreshnessFilter(e.target.value);
              updateURL('freshness', e.target.value);
            }}
            className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-slate-200 focus:border-sky-500 focus:outline-none"
          >
            <option value="all">Any Freshness</option>
            <option value="FRESH">Fresh Fact Only</option>
            <option value="AGING">Aging Fact</option>
            <option value="STALE">Stale Fact</option>
          </select>
        </div>

        {/* Min Confidence */}
        <div className="flex flex-col gap-1">
          <label className="text-[11px] font-medium text-slate-400">Min Confidence</label>
          <select
            value={filters.minConfidence}
            onChange={(e) => {
              const val = parseFloat(e.target.value);
              setMinConfidence(val);
              updateURL('confidence', e.target.value);
            }}
            className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-slate-200 focus:border-sky-500 focus:outline-none"
          >
            <option value="0">Any Confidence</option>
            <option value="0.85">&ge; 85% High</option>
            <option value="0.6">&ge; 60% Moderate</option>
          </select>
        </div>

        {/* Min Rating */}
        <div className="flex flex-col gap-1">
          <label className="text-[11px] font-medium text-slate-400">Min Rating</label>
          <select
            value={filters.minRating}
            onChange={(e) => {
              const val = parseFloat(e.target.value);
              setMinRating(val);
              updateURL('rating', e.target.value);
            }}
            className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-slate-200 focus:border-sky-500 focus:outline-none"
          >
            <option value="0">Any Rating</option>
            <option value="4.5">4.5+ Stars</option>
            <option value="4.0">4.0+ Stars</option>
            <option value="3.5">3.5+ Stars</option>
          </select>
        </div>

        {/* Sort Order */}
        <div className="flex flex-col gap-1">
          <label className="text-[11px] font-medium text-slate-400 flex items-center gap-1">
            <ArrowUpDown className="h-3 w-3 text-sky-400" /> Sort By
          </label>
          <select
            value={sortKey}
            onChange={(e) => {
              const val = e.target.value as SortOption;
              setSortKey(val);
              updateURL('sort', val);
            }}
            className="rounded-xl border border-sky-800/80 bg-slate-950 px-3 py-2 text-sky-300 font-semibold focus:border-sky-500 focus:outline-none"
          >
            <option value="recommended">Recommended</option>
            <option value="price_asc">Price: Low to High</option>
            <option value="price_desc">Price: High to Low</option>
            <option value="confidence">Highest Confidence</option>
            <option value="rating">Highest Rating</option>
            <option value="distance">Nearest Distance</option>
          </select>
        </div>
      </div>
    </div>
  );
}
