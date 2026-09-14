import { create } from 'zustand';
import { ResearchFinding, EvidenceClaim } from '@/types/api';

export interface FilterState {
  category: string; // 'all' or specific category
  minPrice?: number;
  maxPrice?: number;
  minConfidence: number; // 0 to 1
  authority: string; // 'all' | 'official' | 'partner' | 'community'
  freshness: string; // 'all' | 'FRESH' | 'AGING' | 'STALE'
  minRating: number; // 0 to 5
}

export type SortOption = 'recommended' | 'price_asc' | 'price_desc' | 'confidence' | 'rating' | 'distance';

interface Toast {
  id: string;
  type: 'info' | 'success' | 'warning' | 'error';
  message: string;
}

interface UIStore {
  // Filters & Sorting
  filters: FilterState;
  sortKey: SortOption;
  setCategoryFilter: (category: string) => void;
  setAuthorityFilter: (authority: string) => void;
  setFreshnessFilter: (freshness: string) => void;
  setMinConfidence: (confidence: number) => void;
  setMinRating: (rating: number) => void;
  setPriceRange: (min?: number, max?: number) => void;
  setSortKey: (sort: SortOption) => void;
  resetFilters: () => void;

  // Evidence Drawer state
  isDrawerOpen: boolean;
  selectedFinding: ResearchFinding | null;
  selectedClaim: EvidenceClaim | null;
  openDrawer: (finding: ResearchFinding, claim?: EvidenceClaim) => void;
  closeDrawer: () => void;

  // Toast notifications
  toasts: Toast[];
  addToast: (message: string, type?: 'info' | 'success' | 'warning' | 'error') => void;
  removeToast: (id: string) => void;
}

const defaultFilters: FilterState = {
  category: 'all',
  minConfidence: 0,
  authority: 'all',
  freshness: 'all',
  minRating: 0,
};

export const useUIStore = create<UIStore>((set) => ({
  filters: { ...defaultFilters },
  sortKey: 'recommended',

  setCategoryFilter: (category) =>
    set((state) => ({ filters: { ...state.filters, category } })),

  setAuthorityFilter: (authority) =>
    set((state) => ({ filters: { ...state.filters, authority } })),

  setFreshnessFilter: (freshness) =>
    set((state) => ({ filters: { ...state.filters, freshness } })),

  setMinConfidence: (minConfidence) =>
    set((state) => ({ filters: { ...state.filters, minConfidence } })),

  setMinRating: (minRating) =>
    set((state) => ({ filters: { ...state.filters, minRating } })),

  setPriceRange: (minPrice, maxPrice) =>
    set((state) => ({ filters: { ...state.filters, minPrice, maxPrice } })),

  setSortKey: (sortKey) => set({ sortKey }),

  resetFilters: () => set({ filters: { ...defaultFilters }, sortKey: 'recommended' }),

  // Evidence Drawer
  isDrawerOpen: false,
  selectedFinding: null,
  selectedClaim: null,
  openDrawer: (finding, claim) =>
    set({
      isDrawerOpen: true,
      selectedFinding: finding,
      selectedClaim: claim || finding.verified_claim?.primary_evidence || finding.raw_evidence || null,
    }),
  closeDrawer: () => set({ isDrawerOpen: false, selectedFinding: null, selectedClaim: null }),

  // Toasts
  toasts: [],
  addToast: (message, type = 'info') => {
    const id = Math.random().toString(36).substring(2, 9);
    set((state) => ({ toasts: [...state.toasts, { id, message, type }] }));
    setTimeout(() => {
      set((state) => ({ toasts: state.toasts.filter((t) => t.id !== id) }));
    }, 4000);
  },
  removeToast: (id) =>
    set((state) => ({ toasts: state.toasts.filter((t) => t.id !== id) })),
}));
