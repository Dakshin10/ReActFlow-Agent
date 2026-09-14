'use client';

import { useUIStore } from '@/stores/useUIStore';
import { X, CheckCircle2, AlertTriangle, Info, XCircle } from 'lucide-react';
import { cn } from '@/lib/utils';

export function ToastContainer() {
  const { toasts, removeToast } = useUIStore();

  if (toasts.length === 0) return null;

  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-sm w-full">
      {toasts.map((toast) => {
        const iconMap = {
          success: <CheckCircle2 className="h-5 w-5 text-emerald-400 shrink-0" />,
          warning: <AlertTriangle className="h-5 w-5 text-amber-400 shrink-0" />,
          error: <XCircle className="h-5 w-5 text-rose-400 shrink-0" />,
          info: <Info className="h-5 w-5 text-sky-400 shrink-0" />,
        };

        return (
          <div
            key={toast.id}
            className={cn(
              'flex items-center justify-between gap-3 p-3.5 rounded-xl border bg-slate-900/90 backdrop-blur-md shadow-lg text-sm text-slate-200 transition-all',
              toast.type === 'success' && 'border-emerald-800/60 shadow-emerald-950/30',
              toast.type === 'warning' && 'border-amber-800/60 shadow-amber-950/30',
              toast.type === 'error' && 'border-rose-800/60 shadow-rose-950/30',
              toast.type === 'info' && 'border-sky-800/60 shadow-sky-950/30'
            )}
          >
            <div className="flex items-center gap-2.5">
              {iconMap[toast.type]}
              <span>{toast.message}</span>
            </div>
            <button
              onClick={() => removeToast(toast.id)}
              className="text-slate-400 hover:text-white transition-colors"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
