import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatCurrency(amount?: number, currency: string = 'INR'): string {
  if (amount === undefined || amount === null) return 'N/A';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: currency,
    maximumFractionDigits: 0,
  }).format(amount);
}

export function formatTimestamp(isoString?: string): string {
  if (!isoString) return 'Unknown';
  try {
    const date = new Date(isoString);
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  } catch {
    return isoString;
  }
}

export function getConfidenceLabel(confidence?: number): { label: string; color: string; bg: string } {
  if (confidence === undefined || confidence === null) return { label: 'Unverified', color: 'text-gray-400', bg: 'bg-gray-800/50' };
  if (confidence >= 0.85) return { label: `${Math.round(confidence * 100)}% High`, color: 'text-emerald-400', bg: 'bg-emerald-950/60 border-emerald-800/50' };
  if (confidence >= 0.6) return { label: `${Math.round(confidence * 100)}% Moderate`, color: 'text-amber-400', bg: 'bg-amber-950/60 border-amber-800/50' };
  return { label: `${Math.round(confidence * 100)}% Low`, color: 'text-rose-400', bg: 'bg-rose-950/60 border-rose-800/50' };
}
