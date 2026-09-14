'use client';

import { useState } from 'react';
import { Wallet, AlertTriangle, TrendingDown, CheckCircle2, Building2, Plane, Bus, Utensils, Sparkles } from 'lucide-react';
import { formatCurrency } from '@/lib/utils';

interface BudgetCategory {
  name: string;
  spent: number;
  allocated: number;
  icon: any;
  color: string;
}

interface BudgetOptimizerProps {
  targetBudget?: number;
  onOptimize?: () => void;
}

export function BudgetOptimizer({ targetBudget = 50000, onOptimize }: BudgetOptimizerProps) {
  const [isOptimizing, setIsOptimizing] = useState(false);
  const [optimizedResult, setOptimizedResult] = useState<any | null>(null);

  const categories: BudgetCategory[] = [
    { name: 'Hotels & Stay', spent: 18500, allocated: 20000, icon: Building2, color: 'from-sky-500 to-indigo-500' },
    { name: 'Flights', spent: 14000, allocated: 15000, icon: Plane, color: 'from-indigo-500 to-purple-500' },
    { name: 'Transit', spent: 4500, allocated: 5000, icon: Bus, color: 'from-emerald-500 to-teal-500' },
    { name: 'Dining & Food', spent: 8000, allocated: 7500, icon: Utensils, color: 'from-amber-500 to-orange-500' },
  ];

  const totalSpent = categories.reduce((sum, c) => sum + c.spent, 0);
  const isOverBudget = totalSpent > targetBudget;
  const percentage = Math.min(Math.round((totalSpent / targetBudget) * 100), 100);

  const handleOptimize = () => {
    setIsOptimizing(true);
    setTimeout(() => {
      setOptimizedResult({
        currentTotal: totalSpent,
        optimizedTotal: 38500,
        savings: totalSpent - 38500,
        recommendations: [
          'Switched resort booking to verified partner rate (-₹4,500)',
          'Substituted private cab with high-speed express transit (-₹2,000)',
        ],
      });
      setIsOptimizing(false);
      if (onOptimize) onOptimize();
    }, 1200);
  };

  return (
    <div className="flex flex-col gap-5 rounded-3xl border border-slate-800 bg-slate-900/80 p-6 backdrop-blur-md shadow-xl">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-800 pb-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-emerald-950 border border-emerald-800 text-emerald-400 shrink-0">
            <Wallet className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-lg font-bold text-white">Trip Budget Optimizer</h3>
            <span className="text-xs text-slate-400">Deterministic cost tracking & savings recommendations</span>
          </div>
        </div>

        <div className="text-left sm:text-right">
          <span className="text-2xl font-black text-white">{formatCurrency(totalSpent)}</span>
          <span className="text-xs text-slate-400 block">Target: {formatCurrency(targetBudget)}</span>
        </div>
      </div>

      {/* Progress Bar */}
      <div className="flex flex-col gap-1.5">
        <div className="flex justify-between text-xs font-semibold">
          <span className={isOverBudget ? 'text-rose-400 flex items-center gap-1' : 'text-emerald-400 flex items-center gap-1'}>
            {isOverBudget ? <AlertTriangle className="h-3.5 w-3.5" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
            {isOverBudget ? 'Budget Exceeded' : 'On Track'}
          </span>
          <span className="font-mono text-slate-300">{percentage}% Spent</span>
        </div>
        <div className="h-3 w-full rounded-full bg-slate-950 border border-slate-800 overflow-hidden">
          <div
            className={`h-full transition-all rounded-full ${
              isOverBudget ? 'bg-rose-500' : 'bg-gradient-to-r from-emerald-500 to-teal-400'
            }`}
            style={{ width: `${percentage}%` }}
          />
        </div>
      </div>

      {/* Categories Breakdown Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
        {categories.map((cat) => {
          const Icon = cat.icon;
          const catPct = Math.min(Math.round((cat.spent / cat.allocated) * 100), 100);
          return (
            <div key={cat.name} className="flex flex-col gap-1.5 rounded-xl border border-slate-800 bg-slate-950 p-3.5">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 font-bold text-white">
                  <Icon className="h-4 w-4 text-sky-400" /> {cat.name}
                </span>
                <span className="font-mono text-emerald-400 font-bold">{formatCurrency(cat.spent)}</span>
              </div>
              <div className="h-1.5 w-full rounded-full bg-slate-900 overflow-hidden">
                <div className={`h-full bg-gradient-to-r ${cat.color}`} style={{ width: `${catPct}%` }} />
              </div>
            </div>
          );
        })}
      </div>

      {/* Optimization Action & Result */}
      {optimizedResult ? (
        <div className="rounded-2xl border border-emerald-800 bg-emerald-950/60 p-4 flex flex-col gap-2 text-xs text-emerald-200">
          <div className="flex items-center justify-between font-bold text-sm text-emerald-300">
            <span className="flex items-center gap-1.5">
              <TrendingDown className="h-5 w-5 text-emerald-400" />
              Budget Optimized! Total Savings: {formatCurrency(optimizedResult.savings)}
            </span>
          </div>
          <p className="text-slate-300">New Estimated Total: <span className="font-bold text-white">{formatCurrency(optimizedResult.optimizedTotal)}</span></p>
          <div className="flex flex-col gap-1 pt-1">
            {optimizedResult.recommendations.map((rec: string, idx: number) => (
              <span key={idx} className="flex items-center gap-1.5 text-slate-200">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
                {rec}
              </span>
            ))}
          </div>
        </div>
      ) : (
        <button
          onClick={handleOptimize}
          disabled={isOptimizing}
          className="w-full inline-flex items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-emerald-500 to-teal-600 py-3 text-xs font-bold text-white shadow-lg shadow-emerald-950/50 hover:opacity-95 transition-all disabled:opacity-50"
        >
          <Sparkles className="h-4 w-4 text-amber-300" />
          <span>{isOptimizing ? 'Running Deterministic Budget Optimization...' : 'Optimize Trip Budget'}</span>
        </button>
      )}
    </div>
  );
}
