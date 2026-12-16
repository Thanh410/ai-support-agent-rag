"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Headphones,
  RefreshCw,
  ShieldCheck,
  Terminal,
  XCircle,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  EvalReportResponse,
  RequestLogEntry,
  SessionSummary,
} from "@/types/api";

export function LogsAndEvalTab() {
  const [evalReport, setEvalReport] = useState<EvalReportResponse | null>(null);
  const [evalError, setEvalError] = useState<string | null>(null);

  const [logs, setLogs] = useState<RequestLogEntry[]>([]);
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [selectedSession, setSelectedSession] = useState<string>("");
  const [loading, setLoading] = useState(true);

  const loadAll = useCallback(async (sessionFilter: string) => {
    setLoading(true);
    try {
      const [sessionsRes, logsRes] = await Promise.all([
        api.listSessions(),
        api.getLogs(sessionFilter || null, 100),
      ]);
      setSessions(sessionsRes.sessions);
      setLogs(logsRes.logs);
    } catch {
      // Keep previous logs on transient error
    }

    try {
      const report = await api.getEvalReport();
      setEvalReport(report);
      setEvalError(null);
    } catch (err) {
      setEvalError(
        err instanceof Error ? err.message : "Evaluation report unavailable"
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll(selectedSession);
  }, [loadAll, selectedSession]);

  return (
    <div className="space-y-6">
      {/* Section 1: RAG Evaluation Dashboard */}
      <section className="rounded-xl border border-[#E2E8F0] bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[#2563EB]" />
              <h2 className="text-sm font-semibold text-[#0F172A]">
                RAG Evaluation Dashboard
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[#64748B]">
              Measured against <span className="font-mono">backend/eval/eval_dataset.json</span>{" "}
              served from <span className="font-mono">GET /api/eval/report</span>
            </p>
          </div>
          {evalReport && (
            <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] text-[#475569]">
              {evalReport.overall_status && (
                <span
                  className={`rounded border px-2 py-1 font-semibold ${
                    evalReport.overall_status === "PASS"
                      ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                      : "border-red-200 bg-red-50 text-red-700"
                  }`}
                >
                  gate: {evalReport.overall_status}
                </span>
              )}
              <span className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-1">
                provider: {evalReport.llm_provider}
              </span>
              <span className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-1">
                threshold: {evalReport.threshold}
              </span>
              <span className="inline-flex items-center gap-1 rounded border border-[#BFDBFE] bg-[#EFF6FF] px-2 py-1 text-[#1D4ED8]">
                <Terminal className="h-3 w-3" />
                {evalReport.rerun_command}
              </span>
            </div>
          )}
        </div>

        {evalError ? (
          <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
            {evalError}
          </div>
        ) : evalReport ? (
          <>
            {/* KPI Metric Cards */}
            <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
                <div className="text-[11px] font-medium uppercase tracking-wider text-[#64748B]">
                  Recall@3
                </div>
                <div className="mt-1 font-mono text-2xl font-bold text-[#2563EB]">
                  {(evalReport.metrics.recall_at_3 * 100).toFixed(1)}%
                </div>
                <div className="mt-0.5 text-[11px] text-[#64748B]">
                  {evalReport.metrics.in_scope_cases} in-scope questions
                </div>
              </div>

              <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
                <div className="text-[11px] font-medium uppercase tracking-wider text-[#64748B]">
                  Citation Accuracy
                </div>
                <div className="mt-1 font-mono text-2xl font-bold text-emerald-700">
                  {(evalReport.metrics.citation_accuracy * 100).toFixed(1)}%
                </div>
                <div className="mt-0.5 text-[11px] text-[#64748B]">
                  Exact source + cited chunk keywords
                </div>
              </div>

              <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
                <div className="text-[11px] font-medium uppercase tracking-wider text-[#64748B]">
                  Out-of-Scope Refusal
                </div>
                <div className="mt-1 font-mono text-2xl font-bold text-[#0F172A]">
                  {(evalReport.metrics.out_of_scope_refusal_rate * 100).toFixed(1)}%
                </div>
                <div className="mt-0.5 text-[11px] text-[#64748B]">
                  {evalReport.metrics.out_of_scope_cases} out-of-scope cases
                </div>
              </div>

              <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
                <div className="text-[11px] font-medium uppercase tracking-wider text-[#64748B]">
                  Avg Top Score (In / OOS)
                </div>
                <div className="mt-1 font-mono text-xl font-bold text-[#0F172A]">
                  {evalReport.metrics.avg_top_score_in_scope.toFixed(3)}{" "}
                  <span className="text-sm font-normal text-[#94A3B8]">/</span>{" "}
                  <span className="text-[#64748B]">
                    {evalReport.metrics.avg_top_score_out_of_scope.toFixed(3)}
                  </span>
                </div>
                <div className="mt-0.5 text-[11px] text-[#64748B]">
                  Threshold separator: {evalReport.threshold}
                </div>
              </div>
            </div>

            {/* Per-case Eval Table */}
            <div className="mt-4 overflow-x-auto rounded-lg border border-[#E2E8F0]">
              <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                <thead className="bg-[#F8FAFC] font-mono text-[11px] uppercase text-[#64748B]">
                  <tr>
                    <th className="px-3 py-2.5">ID</th>
                    <th className="px-3 py-2.5">Question</th>
                    <th className="px-3 py-2.5">Expected</th>
                    <th className="px-3 py-2.5">Top Retrieved</th>
                    <th className="px-3 py-2.5">Score</th>
                    <th className="px-3 py-2.5">Result</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0] bg-white">
                  {evalReport.cases.map((c) => (
                    <tr key={c.id} className="hover:bg-[#F8FAFC]">
                      <td className="whitespace-nowrap px-3 py-2.5 font-mono font-semibold text-[#0F172A]">
                        {c.id}
                      </td>
                      <td className="max-w-md px-3 py-2.5 text-[#334155]">
                        <div>{c.question}</div>
                        <div className="mt-0.5 text-[11px] text-[#64748B]">{c.notes}</div>
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 font-mono text-[11px] text-[#334155]">
                        {c.expected_source || "OUT_OF_SCOPE"}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 font-mono text-[11px] text-[#2563EB]">
                        {c.retrieved_sources[0] || "—"}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 font-mono text-[11px] font-semibold text-[#0F172A]">
                        {c.top_score.toFixed(4)}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5">
                        {c.passed ? (
                          <span className="inline-flex items-center gap-1 rounded bg-emerald-50 px-2 py-0.5 font-mono text-[10px] font-semibold text-emerald-700 ring-1 ring-emerald-200">
                            <CheckCircle2 className="h-3 w-3" />
                            PASS
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded bg-red-50 px-2 py-0.5 font-mono text-[10px] font-semibold text-red-700 ring-1 ring-red-200">
                            <XCircle className="h-3 w-3" />
                            FAIL
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <div className="py-6 text-center text-xs text-[#64748B]">
            Loading evaluation metrics...
          </div>
        )}
      </section>

      {/* Section 2: Structured Request & Session Logs */}
      <section className="rounded-xl border border-[#E2E8F0] bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-[#2563EB]" />
              <h2 className="text-sm font-semibold text-[#0F172A]">
                Structured Request &amp; Tool Telemetry Logs ({logs.length})
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[#64748B]">
              Per-request trace of tool executions, error codes, handoff tickets, and end-to-end latency
            </p>
          </div>

          <div className="flex items-center gap-2">
            <select
              value={selectedSession}
              onChange={(e) => setSelectedSession(e.target.value)}
              aria-label="Filter logs by session"
              className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-1.5 font-mono text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
            >
              <option value="">All sessions</option>
              {sessions.map((s) => (
                <option key={s.session_id} value={s.session_id}>
                  {s.session_id} — {s.title.slice(0, 28)}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => void loadAll(selectedSession)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium text-[#334155] transition hover:bg-[#F8FAFC]"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </button>
          </div>
        </div>

        <div className="mt-4 space-y-2.5">
          {logs.length === 0 ? (
            <div className="rounded-lg border border-dashed border-[#CBD5E1] bg-[#F8FAFC] py-8 text-center text-xs text-[#64748B]">
              No request logs recorded yet. Send messages in the <strong>Support Chat</strong> tab to inspect live traces.
            </div>
          ) : (
            logs.map((entry) => (
              <div
                key={entry.id}
                className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
                    <span className="font-semibold text-[#0F172A]">
                      {entry.request_id}
                    </span>
                    {entry.session_id && (
                      <span className="rounded bg-white px-1.5 py-0.5 text-[#475569] ring-1 ring-[#E2E8F0]">
                        {entry.session_id}
                      </span>
                    )}
                    <span className="rounded bg-[#EFF6FF] px-1.5 py-0.5 font-semibold text-[#2563EB]">
                      {entry.status}
                    </span>
                    {entry.handoff_triggered && (
                      <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-1.5 py-0.5 font-semibold text-amber-800">
                        <Headphones className="h-3 w-3" />
                        {entry.handoff_ticket_id || "handoff"}
                      </span>
                    )}
                    {entry.insufficient_evidence && (
                      <span className="inline-flex items-center gap-1 rounded bg-amber-50 px-1.5 py-0.5 text-amber-700 ring-1 ring-amber-200">
                        <AlertTriangle className="h-3 w-3" />
                        insufficient_evidence
                      </span>
                    )}
                  </div>
                  <div className="font-mono text-[11px] text-[#64748B]">
                    {entry.latency_ms.toFixed(1)} ms
                  </div>
                </div>

                {entry.input_message && (
                  <div className="mt-2 text-[#0F172A]">
                    <span className="font-semibold text-[#475569]">Input: </span>
                    {entry.input_message}
                  </div>
                )}

                {(entry.error_code || entry.public_message) && (
                  <div className="mt-1.5 rounded border border-red-200 bg-red-50 px-2.5 py-1.5 font-mono text-[11px] text-red-700">
                    {entry.error_code ? `[${entry.error_code}] ` : ""}
                    {entry.public_message || "Request encountered an error."}
                  </div>
                )}

                {entry.tool_calls.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {entry.tool_calls.map((tc, idx) => (
                      <span
                        key={`${entry.id}-tc-${idx}`}
                        className="inline-flex items-center gap-1 rounded border border-[#E2E8F0] bg-white px-2 py-1 font-mono text-[10px] text-[#334155]"
                      >
                        <strong className="text-[#2563EB]">{tc.tool_name}</strong>
                        <span>({tc.error_code || tc.status})</span>
                        <span className="text-[#64748B]">{tc.latency_ms.toFixed(1)}ms</span>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  );
}
