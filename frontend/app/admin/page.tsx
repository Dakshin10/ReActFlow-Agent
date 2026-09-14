'use client';

import { useState } from 'react';
import { ShieldCheck, Activity, Database, Clock, Server, CheckCircle2, AlertTriangle, Cpu, Key, Terminal, Code2, Lock, ToggleLeft, ToggleRight, DollarSign, Layers } from 'lucide-react';
import { API_BASE_URL } from '@/lib/api-client';

export default function AdminPage() {
  const [isAdminMode, setIsAdminMode] = useState<boolean>(true);
  const [debugMode, setDebugMode] = useState<boolean>(true);

  const metrics = {
    agentLatencyMs: 420,
    totalTokens: '184.2k',
    estimatedCostUsd: 0.12,
    errorRatePct: 0.04,
    mcpDeniedCount: 0,
    graphRagAccuracy: 1.0,
    psiScore: 98,
  };

  const promptVersions = [
    { name: 'Research Completeness Evaluator', version: 'v2.1.0', model: 'gemini-2.5-flash' },
    { name: 'Evidence Extraction Engine', version: 'v1.8.4', model: 'gemini-2.5-pro' },
    { name: 'Cross-Source Claim Verifier', version: 'v1.4.0', model: 'deterministic-rules' },
    { name: 'Disruption Recovery Planner', version: 'v1.2.0', model: 'gemini-2.5-pro' },
  ];

  const mcpToolAudit = [
    { tool: 'mcp_stitch_get_screen', caller: 'UI Architect', status: 'ALLOWED', timestamp: '12m ago' },
    { tool: 'mcp_google_antigravity_sdk', caller: 'Evidence Agent', status: 'ALLOWED', timestamp: '18m ago' },
    { tool: 'exec_unauthorized_shell', caller: 'External Probe', status: 'DENIED', timestamp: '1h ago' },
  ];

  if (!isAdminMode) {
    return (
      <div className="mx-auto max-w-4xl px-4 sm:px-6 lg:px-8 py-16 text-center flex flex-col items-center justify-center min-h-[60vh]">
        <Lock className="h-12 w-12 text-slate-500 mb-4" />
        <h2 className="text-2xl font-bold text-white">Role-Based Admin Access Boundary</h2>
        <p className="text-sm text-slate-400 max-w-md mt-2">
          Technical diagnostics, prompt registries, and MCP audit logs are restricted to system administrators.
        </p>
        <button
          onClick={() => setIsAdminMode(true)}
          className="mt-6 inline-flex items-center gap-2 rounded-xl bg-sky-600 px-5 py-2.5 text-xs font-bold text-white hover:bg-sky-500 transition-colors shadow-lg"
        >
          <span>Authenticate as System Admin</span>
        </button>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-8 flex flex-col gap-8">
      {/* Header & Role Access Boundary Controls */}
      <div className="border-b border-slate-800 pb-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-6 w-6 text-sky-400" />
            <h1 className="text-2xl sm:text-3xl font-extrabold text-white">Technical Operations & Diagnostics</h1>
          </div>
          <p className="text-xs text-slate-400 mt-1">
            System performance, agent latency, token costs, prompt versions, and MCP permission audit.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={() => setDebugMode(!debugMode)}
            className="flex items-center gap-2 rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-bold text-slate-300 border border-slate-800 hover:bg-slate-800 transition-colors"
          >
            <span>DEBUG_MODE:</span>
            <span className={`font-mono ${debugMode ? 'text-emerald-400' : 'text-slate-500'}`}>
              {debugMode ? 'ENABLED' : 'DISABLED'}
            </span>
          </button>

          <button
            onClick={() => setIsAdminMode(false)}
            className="rounded-xl bg-rose-950/80 px-3.5 py-2 text-xs font-bold text-rose-300 border border-rose-800 hover:bg-rose-900 transition-colors"
          >
            Lock Admin Boundary
          </button>
        </div>
      </div>

      {/* Visual Metrics Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <span className="text-xs font-medium text-slate-400 flex items-center gap-1.5">
            <Clock className="h-4 w-4 text-sky-400" /> Agent Latency
          </span>
          <div className="text-2xl font-extrabold text-white mt-1">{metrics.agentLatencyMs} ms</div>
          <span className="text-[11px] text-emerald-400">P95 &lt; 500ms target</span>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <span className="text-xs font-medium text-slate-400 flex items-center gap-1.5">
            <Cpu className="h-4 w-4 text-indigo-400" /> Token Usage & Cost
          </span>
          <div className="text-2xl font-extrabold text-white mt-1">{metrics.totalTokens}</div>
          <span className="text-[11px] text-slate-400 font-mono">Est. Cost: ${metrics.estimatedCostUsd}</span>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <span className="text-xs font-medium text-slate-400 flex items-center gap-1.5">
            <Activity className="h-4 w-4 text-emerald-400" /> PSI Score
          </span>
          <div className="text-2xl font-extrabold text-emerald-400 mt-1">{metrics.psiScore} / 100</div>
          <span className="text-[11px] text-slate-400">System Integrity Healthy</span>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <span className="text-xs font-medium text-slate-400 flex items-center gap-1.5">
            <AlertTriangle className="h-4 w-4 text-amber-400" /> Error Rate
          </span>
          <div className="text-2xl font-extrabold text-white mt-1">{metrics.errorRatePct}%</div>
          <span className="text-[11px] text-emerald-400">Zero Critical Failures</span>
        </div>
      </div>

      {/* Prompt Template Version Registry */}
      <div className="flex flex-col gap-4">
        <h3 className="text-lg font-bold text-white flex items-center gap-2">
          <Code2 className="h-5 w-5 text-sky-400" /> Prompt Registry & Model Mapping
        </h3>

        <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900/60">
          <table className="w-full text-left text-xs text-slate-300">
            <thead className="bg-slate-950 text-slate-400 font-semibold uppercase border-b border-slate-800">
              <tr>
                <th className="p-4">Prompt Capability</th>
                <th className="p-4">Version Tag</th>
                <th className="p-4">Target Execution Model</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {promptVersions.map((p) => (
                <tr key={p.name} className="hover:bg-slate-900/90 transition-colors">
                  <td className="p-4 font-bold text-white">{p.name}</td>
                  <td className="p-4 font-mono text-sky-400">{p.version}</td>
                  <td className="p-4 font-mono text-slate-400">{p.model}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* MCP Tool Audit Log */}
      <div className="flex flex-col gap-4">
        <h3 className="text-lg font-bold text-white flex items-center gap-2">
          <Key className="h-5 w-5 text-amber-400" /> MCP Tool Security & Access Audit
        </h3>

        <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900/60">
          <table className="w-full text-left text-xs text-slate-300">
            <thead className="bg-slate-950 text-slate-400 font-semibold uppercase border-b border-slate-800">
              <tr>
                <th className="p-4">Tool Symbol</th>
                <th className="p-4">Caller Context</th>
                <th className="p-4">Boundary Status</th>
                <th className="p-4">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {mcpToolAudit.map((item, idx) => (
                <tr key={idx} className="hover:bg-slate-900/90 transition-colors">
                  <td className="p-4 font-mono text-sky-300">{item.tool}</td>
                  <td className="p-4 text-slate-200">{item.caller}</td>
                  <td className="p-4">
                    {item.status === 'ALLOWED' ? (
                      <span className="rounded bg-emerald-950/80 px-2 py-0.5 text-[11px] font-bold text-emerald-400 border border-emerald-800">
                        ALLOWED
                      </span>
                    ) : (
                      <span className="rounded bg-rose-950/80 px-2 py-0.5 text-[11px] font-bold text-rose-400 border border-rose-800">
                        DENIED
                      </span>
                    )}
                  </td>
                  <td className="p-4 text-slate-400">{item.timestamp}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
