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
import { useI18n } from "@/lib/i18n";
import type {
  EvalReportResponse,
  RequestLogEntry,
  SessionSummary,
} from "@/types/api";

interface GateMetricCardProps {
  title: string;
  valueRatio: number;
  gateRatio: number;
  subtitle: string;
  barColor: string;
  textColor: string;
  gateLabel: string;
}

function GateMetricCard({
  title,
  valueRatio,
  gateRatio,
  subtitle,
  barColor,
  textColor,
  gateLabel,
}: GateMetricCardProps) {
  const valuePct = Math.min(100, Math.max(0, valueRatio * 100));
  const gatePct = Math.min(100, Math.max(0, gateRatio * 100));
  const passed = valueRatio >= gateRatio;

  return (
    <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
      <div className="flex items-center justify-between gap-2">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
          {title}
        </div>
        <span
          className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold ${
            passed
              ? "bg-emerald-100 text-emerald-800"
              : "bg-red-100 text-red-700"
          }`}
        >
          {passed ? "PASS" : "FAIL"}
        </span>
      </div>
      <div className={`mt-1.5 font-mono text-2xl font-bold ${textColor}`}>
        {valuePct.toFixed(1)}%
      </div>

      {/* Progress Bar vs >= 90% Regression Gate */}
      <div className="mt-2.5">
        <div className="relative h-2 w-full rounded-full bg-[#E2E8F0]">
          <div
            className={`h-full rounded-full transition-all ${barColor}`}
            style={{ width: `${valuePct}%` }}
          />
          <div
            title={gateLabel}
            className="absolute -top-0.5 bottom-0 w-0.5 rounded-full bg-[#0F172A]"
            style={{ left: `${gatePct}%` }}
          />
        </div>
        <div className="mt-1 flex items-center justify-between font-mono text-[10px] text-[#64748B]">
          <span>{subtitle}</span>
          <span className="font-semibold text-[#0F172A]">{gateLabel}</span>
        </div>
      </div>
    </div>
  );
}

export function LogsAndEvalTab() {
  const { t } = useI18n();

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
    let cancelled = false;

    const fetchData = async () => {
      try {
        const [sessionsRes, logsRes] = await Promise.all([
          api.listSessions(),
          api.getLogs(selectedSession || null, 100),
        ]);
        if (!cancelled) {
          setSessions(sessionsRes.sessions);
          setLogs(logsRes.logs);
        }
      } catch {
        // Keep previous logs on transient error
      }

      try {
        const report = await api.getEvalReport();
        if (!cancelled) {
          setEvalReport(report);
          setEvalError(null);
        }
      } catch (err) {
        if (!cancelled) {
          setEvalError(
            err instanceof Error ? err.message : "Evaluation report unavailable"
          );
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };

    void fetchData();
    return () => {
      cancelled = true;
    };
  }, [selectedSession]);

  const minRecall = evalReport?.thresholds?.min_recall_at_k ?? 0.9;
  const minCitation = evalReport?.thresholds?.min_citation_accuracy ?? 0.9;
  const minRefusal = evalReport?.thresholds?.min_refusal_rate ?? 0.9;

  return (
    <div className="space-y-6">
      {/* Section 1: RAG Evaluation Dashboard */}
      <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[#2563EB]" />
              <h2 className="text-sm font-semibold text-[#0F172A]">
                {t.eval.dashboardTitle}
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[#64748B]">
              {t.eval.dashboardSubtitle}
            </p>
          </div>
          {evalReport && (
            <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] text-[#475569]">
              {evalReport.overall_status && (
                <span
                  className={`rounded-lg border px-2.5 py-1 font-semibold ${
                    evalReport.overall_status === "PASS"
                      ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                      : "border-red-200 bg-red-50 text-red-700"
                  }`}
                >
                  {t.eval.gateLabel}: {evalReport.overall_status}
                </span>
              )}
              <span className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-1">
                {t.eval.providerLabel}: {evalReport.llm_provider}
              </span>
              <span className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-1">
                {t.eval.thresholdLabel}: {evalReport.threshold}
              </span>
              <span className="inline-flex items-center gap-1 rounded-lg border border-[#BFDBFE] bg-[#EFF6FF] px-2 py-1 text-[#1D4ED8]">
                <Terminal className="h-3 w-3" />
                {evalReport.rerun_command}
              </span>
            </div>
          )}
        </div>

        {evalError ? (
          <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
            {evalError}
          </div>
        ) : evalReport ? (
          <>
            {/* KPI Metric Cards with >=90% Gate Progress Bars */}
            <div className="mt-4 grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-4">
              <GateMetricCard
                title={t.eval.recallTitle}
                valueRatio={evalReport.metrics.recall_at_3}
                gateRatio={minRecall}
                subtitle={t.eval.inScopeCases(
                  evalReport.metrics.in_scope_cases
                )}
                barColor="bg-[#2563EB]"
                textColor="text-[#2563EB]"
                gateLabel={t.eval.regressionGateTarget(
                  Math.round(minRecall * 100)
                )}
              />

              <GateMetricCard
                title={t.eval.citationTitle}
                valueRatio={evalReport.metrics.citation_accuracy}
                gateRatio={minCitation}
                subtitle={t.eval.exactSourceHint}
                barColor="bg-[#10B981]"
                textColor="text-emerald-700"
                gateLabel={t.eval.regressionGateTarget(
                  Math.round(minCitation * 100)
                )}
              />

              <GateMetricCard
                title={t.eval.refusalTitle}
                valueRatio={evalReport.metrics.out_of_scope_refusal_rate}
                gateRatio={minRefusal}
                subtitle={t.eval.outOfScopeCases(
                  evalReport.metrics.out_of_scope_cases
                )}
                barColor="bg-[#4F46E5]"
                textColor="text-[#4F46E5]"
                gateLabel={t.eval.regressionGateTarget(
                  Math.round(minRefusal * 100)
                )}
              />

              {/* In-Scope vs Out-of-Scope Separation Card */}
              <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                  {t.eval.avgScoreTitle}
                </div>
                <div className="mt-1.5 font-mono text-2xl font-bold text-[#0F172A]">
                  {evalReport.metrics.avg_top_score_in_scope.toFixed(3)}{" "}
                  <span className="text-sm font-normal text-[#94A3B8]">/</span>{" "}
                  <span className="text-[#64748B]">
                    {evalReport.metrics.avg_top_score_out_of_scope.toFixed(3)}
                  </span>
                </div>
                <div className="mt-2.5 space-y-1.5">
                  <div className="relative h-2 w-full rounded-full bg-[#E2E8F0]">
                    <div
                      className="h-full rounded-full bg-[#2563EB]"
                      style={{
                        width: `${Math.min(
                          100,
                          Math.round(
                            evalReport.metrics.avg_top_score_in_scope * 100
                          )
                        )}%`,
                      }}
                    />
                    <div
                      className="absolute -top-0.5 bottom-0 w-0.5 bg-[#0F172A]"
                      style={{
                        left: `${Math.round(evalReport.threshold * 100)}%`,
                      }}
                    />
                  </div>
                  <div className="font-mono text-[10px] text-[#64748B]">
                    {t.eval.thresholdSeparator(evalReport.threshold)}
                  </div>
                </div>
              </div>
            </div>

            {/* Per-case Eval Table */}
            <div className="mt-5 overflow-x-auto rounded-xl border border-[#E2E8F0]">
              <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                <thead className="bg-[#F8FAFC] font-mono text-[11px] uppercase text-[#64748B]">
                  <tr>
                    <th className="px-3.5 py-2.5">{t.eval.colId}</th>
                    <th className="px-3.5 py-2.5">{t.eval.colQuestion}</th>
                    <th className="px-3.5 py-2.5">{t.eval.colExpected}</th>
                    <th className="px-3.5 py-2.5">{t.eval.colRetrieved}</th>
                    <th className="px-3.5 py-2.5">{t.eval.colScore}</th>
                    <th className="px-3.5 py-2.5">{t.eval.colResult}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0] bg-white">
                  {evalReport.cases.map((c) => (
                    <tr key={c.id} className="hover:bg-[#F8FAFC]">
                      <td className="whitespace-nowrap px-3.5 py-2.5 font-mono font-semibold text-[#0F172A]">
                        {c.id}
                      </td>
                      <td className="max-w-md px-3.5 py-2.5 text-[#334155]">
                        <div className="font-medium text-[#0F172A]">
                          {c.question}
                        </div>
                        <div className="mt-0.5 text-[11px] text-[#64748B]">
                          {c.notes}
                        </div>
                      </td>
                      <td className="whitespace-nowrap px-3.5 py-2.5 font-mono text-[11px] text-[#334155]">
                        {c.expected_source || "OUT_OF_SCOPE"}
                      </td>
                      <td className="whitespace-nowrap px-3.5 py-2.5 font-mono text-[11px] text-[#2563EB]">
                        {c.retrieved_sources[0] || "—"}
                      </td>
                      <td className="whitespace-nowrap px-3.5 py-2.5 font-mono text-[11px] font-semibold text-[#0F172A]">
                        {c.top_score.toFixed(4)}
                      </td>
                      <td className="whitespace-nowrap px-3.5 py-2.5">
                        {c.passed ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 font-mono text-[10px] font-semibold text-emerald-700 ring-1 ring-emerald-200">
                            <CheckCircle2 className="h-3 w-3 text-[#10B981]" />
                            PASS
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2 py-0.5 font-mono text-[10px] font-semibold text-red-700 ring-1 ring-red-200">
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
            {t.eval.loadingEval}
          </div>
        )}
      </section>

      {/* Section 2: Real-Time Request & Session Telemetry Logs */}
      <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-[#2563EB]" />
              <h2 className="text-sm font-semibold text-[#0F172A]">
                {t.eval.logsTitle(logs.length)}
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[#64748B]">
              {t.eval.logsSubtitle}
            </p>
          </div>

          <div className="flex items-center gap-2">
            <select
              value={selectedSession}
              onChange={(e) => setSelectedSession(e.target.value)}
              aria-label="Filter logs by session"
              className="rounded-xl border border-[#CBD5E1] bg-white px-3 py-1.5 font-mono text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
            >
              <option value="">{t.eval.allSessions}</option>
              {sessions.map((s) => (
                <option key={s.session_id} value={s.session_id}>
                  {s.session_id} — {s.title.slice(0, 28)}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => void loadAll(selectedSession)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold text-[#334155] transition hover:border-[#CBD5E1] hover:bg-[#F8FAFC]"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`}
              />
              <span>{t.eval.refreshBtn}</span>
            </button>
          </div>
        </div>

        <div className="mt-4 space-y-2.5">
          {logs.length === 0 ? (
            <div className="blueprint-grid rounded-xl border border-dashed border-[#CBD5E1] py-8 text-center text-xs text-[#64748B]">
              {t.eval.noLogs}
            </div>
          ) : (
            logs.map((entry) => (
              <div
                key={entry.id}
                className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 text-xs"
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
                  <div className="font-mono text-[11px] font-semibold text-[#64748B]">
                    {entry.latency_ms.toFixed(1)} ms
                  </div>
                </div>

                {entry.input_message && (
                  <div className="mt-2 text-[#0F172A]">
                    <span className="font-semibold text-[#475569]">
                      {t.eval.inputLabel}:{" "}
                    </span>
                    {entry.input_message}
                  </div>
                )}

                {(entry.error_code || entry.public_message) && (
                  <div className="mt-1.5 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1.5 font-mono text-[11px] text-red-700">
                    {entry.error_code ? `[${entry.error_code}] ` : ""}
                    {entry.public_message || t.eval.errorFallback}
                  </div>
                )}

                {entry.tool_calls.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {entry.tool_calls.map((tc, idx) => (
                      <span
                        key={`${entry.id}-tc-${idx}`}
                        className="inline-flex items-center gap-1 rounded-lg border border-[#E2E8F0] bg-white px-2 py-1 font-mono text-[10px] text-[#334155]"
                      >
                        <strong className="text-[#2563EB]">
                          {tc.tool_name}
                        </strong>
                        <span>({tc.error_code || tc.status})</span>
                        <span className="text-[#64748B]">
                          {tc.latency_ms.toFixed(1)}ms
                        </span>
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
