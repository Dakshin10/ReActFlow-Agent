'use client';

import { useState, useEffect } from 'react';
import { useProfileQuery, usePatchProfileMutation } from '@/hooks/useUserProfile';
import { useUIStore } from '@/stores/useUIStore';
import { User, Wallet, Plane, Utensils, Sun, Hotel, Accessibility, Save, RefreshCw } from 'lucide-react';

export default function ProfilePage() {
  const { data: profile, isLoading } = useProfileQuery();
  const patchProfile = usePatchProfileMutation();
  const addToast = useUIStore((s) => s.addToast);

  const [budgetStyle, setBudgetStyle] = useState('luxury');
  const [preferredTransport, setPreferredTransport] = useState('flight');
  const [climatePreference, setClimatePreference] = useState('tropical');
  const [accommodationStyle, setAccommodationStyle] = useState('resort');
  const [dietaryInput, setDietaryInput] = useState('');
  const [dietaryConstraints, setDietaryConstraints] = useState<string[]>([]);

  useEffect(() => {
    if (profile) {
      setBudgetStyle(profile.budget_style || 'luxury');
      setPreferredTransport(profile.preferred_transport || 'flight');
      setClimatePreference(profile.climate_preference || 'tropical');
      setAccommodationStyle(profile.accommodation_style || 'resort');
      setDietaryConstraints(profile.dietary_constraints || []);
    }
  }, [profile]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await patchProfile.mutateAsync({
        budget_style: budgetStyle,
        preferred_transport: preferredTransport,
        climate_preference: climatePreference,
        accommodation_style: accommodationStyle,
        dietary_constraints: dietaryConstraints,
      });
      addToast('User profile preferences updated successfully!', 'success');
    } catch (err: any) {
      addToast(err.message || 'Failed to update user profile', 'error');
    }
  };

  const handleAddDietary = () => {
    if (!dietaryInput.trim()) return;
    if (!dietaryConstraints.includes(dietaryInput.trim())) {
      setDietaryConstraints([...dietaryConstraints, dietaryInput.trim()]);
    }
    setDietaryInput('');
  };

  const handleRemoveDietary = (item: string) => {
    setDietaryConstraints(dietaryConstraints.filter((d) => d !== item));
  };

  if (isLoading) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[60vh]">
        <RefreshCw className="h-8 w-8 animate-spin text-sky-400 mb-3" />
        <p className="text-sm font-semibold text-slate-300">Loading User Profile...</p>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl px-4 sm:px-6 lg:px-8 py-8 flex flex-col gap-8">
      {/* Header */}
      <div className="border-b border-slate-800 pb-6">
        <div className="flex items-center gap-2">
          <User className="h-6 w-6 text-sky-400" />
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white">User Preferences Profile</h1>
        </div>
        <p className="text-xs text-slate-400 mt-1">
          Explicit travel preferences take precedence over inferred defaults during deterministic rank evaluation.
        </p>
      </div>

      <form onSubmit={handleSaveProfile} className="flex flex-col gap-6 rounded-3xl border border-slate-800 bg-slate-900/80 p-6 sm:p-8 backdrop-blur-md shadow-2xl">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
          {/* Budget Style */}
          <div className="flex flex-col gap-2">
            <label className="text-xs font-bold text-slate-300 flex items-center gap-1.5">
              <Wallet className="h-4 w-4 text-sky-400" /> Budget Style
            </label>
            <select
              value={budgetStyle}
              onChange={(e) => setBudgetStyle(e.target.value)}
              className="rounded-xl border border-slate-800 bg-slate-950 px-4 py-2.5 text-sm text-white focus:border-sky-500 focus:outline-none"
            >
              <option value="budget">Backpacker / Budget</option>
              <option value="moderate">Moderate Comfort</option>
              <option value="luxury">Luxury / Boutique</option>
            </select>
          </div>

          {/* Preferred Transport */}
          <div className="flex flex-col gap-2">
            <label className="text-xs font-bold text-slate-300 flex items-center gap-1.5">
              <Plane className="h-4 w-4 text-sky-400" /> Preferred Transport
            </label>
            <select
              value={preferredTransport}
              onChange={(e) => setPreferredTransport(e.target.value)}
              className="rounded-xl border border-slate-800 bg-slate-950 px-4 py-2.5 text-sm text-white focus:border-sky-500 focus:outline-none"
            >
              <option value="flight">Flight</option>
              <option value="train">High Speed Train</option>
              <option value="car">Private Rental Car</option>
              <option value="transit">Public Transit</option>
            </select>
          </div>

          {/* Climate Preference */}
          <div className="flex flex-col gap-2">
            <label className="text-xs font-bold text-slate-300 flex items-center gap-1.5">
              <Sun className="h-4 w-4 text-amber-400" /> Climate Preference
            </label>
            <select
              value={climatePreference}
              onChange={(e) => setClimatePreference(e.target.value)}
              className="rounded-xl border border-slate-800 bg-slate-950 px-4 py-2.5 text-sm text-white focus:border-sky-500 focus:outline-none"
            >
              <option value="tropical">Warm & Tropical</option>
              <option value="temperate">Mild & Temperate</option>
              <option value="cool">Cool & Mountainous</option>
            </select>
          </div>

          {/* Accommodation Style */}
          <div className="flex flex-col gap-2">
            <label className="text-xs font-bold text-slate-300 flex items-center gap-1.5">
              <Hotel className="h-4 w-4 text-indigo-400" /> Accommodation Style
            </label>
            <select
              value={accommodationStyle}
              onChange={(e) => setAccommodationStyle(e.target.value)}
              className="rounded-xl border border-slate-800 bg-slate-950 px-4 py-2.5 text-sm text-white focus:border-sky-500 focus:outline-none"
            >
              <option value="resort">Beachfront Resort</option>
              <option value="boutique">Boutique City Hotel</option>
              <option value="apartment">Private Villa / Apartment</option>
              <option value="hostel">Hostel / Shared</option>
            </select>
          </div>
        </div>

        {/* Dietary Constraints */}
        <div className="flex flex-col gap-2">
          <label className="text-xs font-bold text-slate-300 flex items-center gap-1.5">
            <Utensils className="h-4 w-4 text-emerald-400" /> Dietary Constraints & Preferences
          </label>
          <div className="flex gap-2">
            <input
              type="text"
              value={dietaryInput}
              onChange={(e) => setDietaryInput(e.target.value)}
              placeholder="e.g. Vegetarian, Gluten-Free, Seafood lover"
              className="flex-1 rounded-xl border border-slate-800 bg-slate-950 px-4 py-2 text-sm text-white focus:border-sky-500 focus:outline-none"
            />
            <button
              type="button"
              onClick={handleAddDietary}
              className="rounded-xl bg-slate-800 px-4 py-2 text-xs font-bold text-slate-200 border border-slate-700 hover:bg-slate-700 transition-colors"
            >
              Add Constraint
            </button>
          </div>
          <div className="flex flex-wrap gap-2 mt-2">
            {dietaryConstraints.map((d) => (
              <span
                key={d}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-950/80 border border-emerald-800/80 px-3 py-1 text-xs text-emerald-300 font-semibold"
              >
                <span>{d}</span>
                <button
                  type="button"
                  onClick={() => handleRemoveDietary(d)}
                  className="text-emerald-400 hover:text-white"
                >
                  &times;
                </button>
              </span>
            ))}
          </div>
        </div>

        {/* Submit */}
        <button
          type="submit"
          disabled={patchProfile.isPending}
          className="inline-flex items-center justify-center gap-2 rounded-2xl bg-sky-600 py-3.5 text-sm font-bold text-white shadow-xl shadow-sky-600/30 hover:bg-sky-500 transition-colors mt-2"
        >
          <Save className="h-4 w-4" />
          <span>{patchProfile.isPending ? 'Saving Preferences...' : 'Save Profile Preferences'}</span>
        </button>
      </form>
    </div>
  );
}
