"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Coins,
  Gauge,
  GitCompare,
  Headphones,
  Loader2,
  Play,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type {
  EvalCompareResponse,
  EvalSimulateResponse,
  PromptVersionId,
  RequestLogEntry,
  SessionSummary,
} from "@/types/api";

function ComparisonBarRow({
  label,
  baselinePct,
  prodPct,
  baselineText,
  prodText,
  deltaText,
  positiveGood = true,
}: {
  label: string;
  baselinePct: number;
  prodPct: number;
  baselineText: string;
  prodText: string;
  deltaText: string;
  positiveGood?: boolean;
}) {
  return (
    <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-semibold text-[#0F172A]">{label}</span>
        <span
          className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-bold ${
            positiveGood
              ? "bg-emerald-100 text-emerald-800"
              : "bg-indigo-100 text-[#4F46E5]"
          }`}
        >
          {deltaText}
        </span>
      </div>
      <div className="mt-2.5 space-y-2">
        <div>
          <div className="mb-1 flex justify-between font-mono text-[10px] text-[#64748B]">
            <span>v1_baseline</span>
            <span className="font-semibold text-[#475569]">{baselineText}</span>
          </div>
          <div className="h-2 w-full rounded-full bg-[#E2E8F0]">
            <div
              className="h-full rounded-full bg-slate-400 transition-all"
              style={{ width: `${Math.min(100, Math.max(4, baselinePct))}%` }}
            />
          </div>
        </div>
        <div>
          <div className="mb-1 flex justify-between font-mono text-[10px] text-[#1D4ED8]">
            <span>v2_strict_grounded</span>
            <span className="font-semibold text-[#2563EB]">{prodText}</span>
          </div>
          <div className="h-2 w-full rounded-full bg-[#E2E8F0]">
            <div
              className="h-full rounded-full bg-[#2563EB] transition-all"
              style={{ width: `${Math.min(100, Math.max(4, prodPct))}%` }}
            />
          </div>
        </div>
      </div>
    </div>
  );
}

export function LogsAndEvalTab() {
  const { t } = useI18n();

  const [compare, setCompare] = useState<EvalCompareResponse | null>(null);
  const [compareError, setCompareError] = useState<string | null>(null);

  const [simResult, setSimResult] = useState<EvalSimulateResponse | null>(null);
  const [simulatingVersion, setSimulatingVersion] =
    useState<PromptVersionId | null>(null);
  const [simError, setSimError] = useState<string | null>(null);

  const [logs, setLogs] = useState<RequestLogEntry[]>([]);
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [selectedSession, setSelectedSession] = useState<string>("");
  const [loading, setLoading] = useState(true);

  const loadAll = useCallback(async (sessionFilter: string) => {
    setLoading(true);
    try {
      const [sessionsRes, logsRes] = await Promise.all([
        api.listSessions(),
        api.getLogs(sessionFilter || null, 50),
      ]);
      setSessions(sessionsRes.sessions);
      setLogs(logsRes.logs);
    } catch {
      // Keep previous logs on transient error
    }

    try {
      const cmp = await api.getEvalCompare();
      setCompare(cmp);
      setCompareError(null);
    } catch (err) {
      setCompareError(
        err instanceof Error
          ? err.message
          : "Prompt comparison observatory unavailable"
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
          api.getLogs(selectedSession || null, 50),
        ]);
        if (!cancelled) {
          setSessions(sessionsRes.sessions);
          setLogs(logsRes.logs);
        }
      } catch {
        // Keep previous logs on transient error
      }

      try {
        const cmp = await api.getEvalCompare();
        if (!cancelled) {
          setCompare(cmp);
          setCompareError(null);
        }
      } catch (err) {
        if (!cancelled) {
          setCompareError(
            err instanceof Error
              ? err.message
              : "Prompt comparison observatory unavailable"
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

  const handleSimulate = async (version: PromptVersionId) => {
    if (simulatingVersion) return;
    setSimulatingVersion(version);
    setSimError(null);
    try {
      const res = await api.simulateEval(version);
      setSimResult(res);
    } catch (err) {
      setSimError(
        err instanceof Error ? err.message : "Failed to run eval simulation"
      );
    } finally {
      setSimulatingVersion(null);
    }
  };

  const displayedCases = simResult?.cases ?? compare?.cases ?? [];
  const activeGateStatus =
    simResult?.gate_status ?? compare?.production.gate_status ?? "PASS";
  const activeCitationPct = simResult
    ? simResult.metrics.citation_accuracy * 100
    : (compare?.production.metrics.citation_accuracy ?? 1) * 100;
  const activeLatencyMs =
    simResult?.avg_latency_ms ?? compare?.production.avg_latency_ms ?? 0;
  const activeCost1k =
    simResult?.estimated_cost_per_1k_chats_usd ??
    compare?.production.estimated_cost_per_1k_chats_usd ??
    0;
  const activeAvgTokens =
    simResult?.avg_tokens_per_request ??
    compare?.production.avg_tokens_per_request ??
    0;

  return (
    <div className="space-y-6">
      {/* Section 1: 4 KPI Cards */}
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
              {t.eval.compareSubtitle}
            </p>
          </div>
          {compare && (
            <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] text-[#475569]">
              <span className="rounded-lg border border-[#BFDBFE] bg-[#EFF6FF] px-2.5 py-1 font-semibold text-[#1D4ED8]">
                dataset {compare.dataset_version} ({compare.total_cases} cases)
              </span>
              <span className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1">
                active: {simResult?.prompt_version ?? compare.active_prompt_version}
              </span>
            </div>
          )}
        </div>

        {compareError ? (
          <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
            {compareError}
          </div>
        ) : compare ? (
          <div className="mt-4 grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-4">
            {/* KPI 1: Regression Gate */}
            <div
              className={`rounded-xl border p-4 ${
                activeGateStatus === "PASS"
                  ? "border-emerald-200 bg-emerald-50/55"
                  : "border-red-300 bg-red-50/75"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-[#475569]">
                  Regression Gate
                </span>
                {activeGateStatus === "PASS" ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                ) : (
                  <ShieldAlert className="h-4 w-4 text-red-600" />
                )}
              </div>
              <div
                className={`mt-1.5 font-mono text-2xl font-bold ${
                  activeGateStatus === "PASS"
                    ? "text-emerald-700"
                    : "text-red-700"
                }`}
              >
                {activeGateStatus}
              </div>
              <div className="mt-1 font-mono text-[10px] text-[#475569]">
                {activeGateStatus === "PASS"
                  ? "All 3 gates ≥ 90.0%"
                  : "Deployment blocked (< 90%)"}
              </div>
            </div>

            {/* KPI 2: Citation Accuracy */}
            <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                  {t.eval.citationTitle}
                </span>
                <span
                  className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold ${
                    activeCitationPct >= 90
                      ? "bg-emerald-100 text-emerald-800"
                      : "bg-red-100 text-red-700"
                  }`}
                >
                  {activeCitationPct >= 90 ? "PASS" : "FAIL"}
                </span>
              </div>
              <div
                className={`mt-1.5 font-mono text-2xl font-bold ${
                  activeCitationPct >= 90 ? "text-[#2563EB]" : "text-red-700"
                }`}
              >
                {activeCitationPct.toFixed(1)}%
              </div>
              <div className="mt-1 font-mono text-[10px] text-emerald-700">
                +{(compare.deltas.citation_accuracy_delta * 100).toFixed(1)}pp vs
                v1 baseline
              </div>
            </div>

            {/* KPI 3: Avg Latency */}
            <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                  Avg Latency
                </span>
                <Gauge className="h-4 w-4 text-[#4F46E5]" />
              </div>
              <div className="mt-1.5 font-mono text-2xl font-bold text-[#0F172A]">
                {activeLatencyMs.toFixed(2)}{" "}
                <span className="text-sm font-normal text-[#64748B]">ms</span>
              </div>
              <div className="mt-1 font-mono text-[10px] text-[#64748B]">
                {activeAvgTokens} avg tokens / req (
                {compare.deltas.token_savings_pct > 0
                  ? `-${compare.deltas.token_savings_pct}% vs v1`
                  : "optimized"}
                )
              </div>
            </div>

            {/* KPI 4: Est. Cost / 1K Chats */}
            <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                  Est. Cost / 1K Chats
                </span>
                <Coins className="h-4 w-4 text-emerald-600" />
              </div>
              <div className="mt-1.5 font-mono text-2xl font-bold text-[#0F172A]">
                ${activeCost1k.toFixed(3)}
              </div>
              <div className="mt-1 inline-flex items-center gap-1 rounded bg-emerald-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-800">
                {t.eval.localOllamaFreeNote}
              </div>
            </div>
          </div>
        ) : (
          <div className="py-6 text-center text-xs text-[#64748B]">
            {t.eval.loadingEval}
          </div>
        )}
      </section>

      {/* Section 2: Prompt v1 Baseline vs v2 Strict Grounded + Cost Observatory */}
      {compare && (
        <section className="grid grid-cols-1 gap-5 xl:grid-cols-12">
          {/* Left: Prompt Version Comparison Bars + Table */}
          <div className="rounded-2xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] xl:col-span-7">
            <div className="flex items-center gap-2">
              <GitCompare className="h-4 w-4 text-[#2563EB]" />
              <h2 className="text-sm font-semibold text-[#0F172A]">
                {t.eval.compareTitle}
              </h2>
            </div>

            <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
              <ComparisonBarRow
                label={t.eval.recallTitle}
                baselinePct={compare.baseline.metrics.recall_at_3 * 100}
                prodPct={compare.production.metrics.recall_at_3 * 100}
                baselineText={`${(
                  compare.baseline.metrics.recall_at_3 * 100
                ).toFixed(1)}%`}
                prodText={`${(
                  compare.production.metrics.recall_at_3 * 100
                ).toFixed(1)}%`}
                deltaText={`+${(compare.deltas.recall_at_3_delta * 100).toFixed(
                  1
                )}pp`}
              />
              <ComparisonBarRow
                label={t.eval.citationTitle}
                baselinePct={compare.baseline.metrics.citation_accuracy * 100}
                prodPct={compare.production.metrics.citation_accuracy * 100}
                baselineText={`${(
                  compare.baseline.metrics.citation_accuracy * 100
                ).toFixed(1)}%`}
                prodText={`${(
                  compare.production.metrics.citation_accuracy * 100
                ).toFixed(1)}%`}
                deltaText={`+${(
                  compare.deltas.citation_accuracy_delta * 100
                ).toFixed(1)}pp`}
              />
              <ComparisonBarRow
                label={t.eval.refusalTitle}
                baselinePct={
                  compare.baseline.metrics.out_of_scope_refusal_rate * 100
                }
                prodPct={
                  compare.production.metrics.out_of_scope_refusal_rate * 100
                }
                baselineText={`${(
                  compare.baseline.metrics.out_of_scope_refusal_rate * 100
                ).toFixed(1)}%`}
                prodText={`${(
                  compare.production.metrics.out_of_scope_refusal_rate * 100
                ).toFixed(1)}%`}
                deltaText={`+${(compare.deltas.refusal_rate_delta * 100).toFixed(
                  1
                )}pp`}
              />
              <ComparisonBarRow
                label={t.eval.metricTokens}
                baselinePct={100}
                prodPct={Math.round(
                  (compare.production.avg_tokens_per_request /
                    Math.max(compare.baseline.avg_tokens_per_request, 1)) *
                    100
                )}
                baselineText={`${compare.baseline.avg_tokens_per_request} tok`}
                prodText={`${compare.production.avg_tokens_per_request} tok`}
                deltaText={`-${compare.deltas.token_savings_pct}% tokens`}
                positiveGood={false}
              />
            </div>

            {/* Compact side-by-side table */}
            <div className="mt-4 overflow-x-auto rounded-xl border border-[#E2E8F0]">
              <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                <thead className="bg-[#F8FAFC] font-mono text-[10px] uppercase text-[#64748B]">
                  <tr>
                    <th className="px-3 py-2">Metric</th>
                    <th className="px-3 py-2">{t.eval.baselineCol}</th>
                    <th className="px-3 py-2">{t.eval.productionCol}</th>
                    <th className="px-3 py-2">{t.eval.deltaCol}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0] bg-white font-mono text-[11px]">
                  <tr>
                    <td className="px-3 py-2 font-sans font-medium text-[#0F172A]">
                      {t.eval.metricCost}
                    </td>
                    <td className="px-3 py-2 text-[#64748B]">
                      ${compare.baseline.estimated_cost_per_1k_chats_usd.toFixed(4)}
                    </td>
                    <td className="px-3 py-2 font-semibold text-emerald-700">
                      ${compare.production.estimated_cost_per_1k_chats_usd.toFixed(4)}
                    </td>
                    <td className="px-3 py-2 font-semibold text-emerald-700">
                      -{compare.deltas.cost_savings_pct}%
                    </td>
                  </tr>
                  <tr>
                    <td className="px-3 py-2 font-sans font-medium text-[#0F172A]">
                      Gate Verdict
                    </td>
                    <td className="px-3 py-2 font-semibold text-red-700">
                      {compare.baseline.gate_status}
                    </td>
                    <td className="px-3 py-2 font-semibold text-emerald-700">
                      {compare.production.gate_status}
                    </td>
                    <td className="px-3 py-2 text-[#2563EB]">Production Ready</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          {/* Right: Transparent Cost Formula & Pricing Table */}
          <div className="rounded-2xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] xl:col-span-5">
            <div className="flex items-center gap-2">
              <Coins className="h-4 w-4 text-emerald-600" />
              <h2 className="text-sm font-semibold text-[#0F172A]">
                {t.eval.costFormulaTitle}
              </h2>
            </div>

            <div className="mt-3 rounded-xl border border-[#BFDBFE] bg-[#EFF6FF] p-3 font-mono text-[11px] leading-relaxed text-[#1E3A8A]">
              {compare.cost_model.formula}
            </div>
            <div className="mt-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-800">
              {compare.cost_model.local_ollama_note}
            </div>

            <div className="mt-3 overflow-x-auto rounded-xl border border-[#E2E8F0]">
              <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
                <thead className="bg-[#F8FAFC] font-mono text-[10px] uppercase text-[#64748B]">
                  <tr>
                    <th className="px-3 py-2">Model / Provider</th>
                    <th className="px-3 py-2">In / Out ($/1M)</th>
                    <th className="px-3 py-2">Est. / 1K</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0] bg-white font-mono text-[11px]">
                  {compare.cost_model.pricing_table.map((tier) => (
                    <tr key={tier.model}>
                      <td className="px-3 py-2">
                        <div className="font-semibold text-[#0F172A]">
                          {tier.model}
                        </div>
                        <div className="font-sans text-[10px] text-[#64748B]">
                          {tier.provider}
                        </div>
                      </td>
                      <td className="whitespace-nowrap px-3 py-2 text-[#475569]">
                        ${tier.input_per_1m_usd.toFixed(2)} / $
                        {tier.output_per_1m_usd.toFixed(2)}
                      </td>
                      <td
                        className={`whitespace-nowrap px-3 py-2 font-bold ${
                          tier.estimated_cost_per_1k_chats_usd === 0
                            ? "text-emerald-700"
                            : "text-[#0F172A]"
                        }`}
                      >
                        ${tier.estimated_cost_per_1k_chats_usd.toFixed(4)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      )}

      {/* Section 3: Regression Guardrail Simulator */}
      <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-[#4F46E5]" />
              <h2 className="text-sm font-semibold text-[#0F172A]">
                {t.eval.simulatorTitle}
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-[#64748B]">
              {t.eval.simulatorSubtitle}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={Boolean(simulatingVersion)}
              onClick={() => void handleSimulate("v2_strict_grounded")}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-700 disabled:opacity-50"
            >
              {simulatingVersion === "v2_strict_grounded" ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Play className="h-3.5 w-3.5" />
              )}
              <span>
                {simulatingVersion === "v2_strict_grounded"
                  ? t.eval.simRunning
                  : t.eval.btnRunV2}
              </span>
            </button>

            <button
              type="button"
              disabled={Boolean(simulatingVersion)}
              onClick={() => void handleSimulate("v2_broken")}
              className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-rose-700 disabled:opacity-50"
            >
              {simulatingVersion === "v2_broken" ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <AlertTriangle className="h-3.5 w-3.5" />
              )}
              <span>
                {simulatingVersion === "v2_broken"
                  ? t.eval.simRunning
                  : t.eval.btnSimBroken}
              </span>
            </button>
          </div>
        </div>

        {simError && (
          <div className="mt-3 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700">
            {simError}
          </div>
        )}

        {simResult && (
          <div
            className={`mt-4 rounded-xl border p-4 ${
              simResult.gate_status === "PASS"
                ? "border-emerald-300 bg-emerald-50/75"
                : "border-red-300 bg-red-50/85"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                {simResult.gate_status === "PASS" ? (
                  <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                ) : (
                  <XCircle className="h-5 w-5 text-red-600" />
                )}
                <div>
                  <div
                    className={`text-sm font-bold ${
                      simResult.gate_status === "PASS"
                        ? "text-emerald-900"
                        : "text-red-900"
                    }`}
                  >
                    {simResult.gate_status === "PASS"
                      ? t.eval.simPassHeadline
                      : t.eval.simBlockedHeadline}
                  </div>
                  <div className="font-mono text-[11px] text-[#475569]">
                    prompt={simResult.prompt_version} · {simResult.prompt_label}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap gap-2 font-mono text-[11px]">
                <span className="rounded-lg bg-white px-2.5 py-1 font-semibold text-[#0F172A] ring-1 ring-[#E2E8F0]">
                  Recall@3: {(simResult.metrics.recall_at_3 * 100).toFixed(1)}%
                </span>
                <span className="rounded-lg bg-white px-2.5 py-1 font-semibold text-[#0F172A] ring-1 ring-[#E2E8F0]">
                  Citation:{" "}
                  {(simResult.metrics.citation_accuracy * 100).toFixed(1)}%
                </span>
                <span className="rounded-lg bg-white px-2.5 py-1 font-semibold text-[#0F172A] ring-1 ring-[#E2E8F0]">
                  Refusal:{" "}
                  {(
                    simResult.metrics.out_of_scope_refusal_rate * 100
                  ).toFixed(1)}
                  %
                </span>
              </div>
            </div>

            {simResult.failed_reasons.length > 0 && (
              <div className="mt-3 rounded-lg border border-red-200 bg-white/90 p-3">
                <div className="font-mono text-[10px] font-bold uppercase tracking-wider text-red-700">
                  {t.eval.simViolationsLabel}:
                </div>
                <ul className="mt-1.5 list-disc space-y-1 pl-4 font-mono text-xs text-red-800">
                  {simResult.failed_reasons.map((reason, idx) => (
                    <li key={idx}>{reason}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </section>

      {/* Section 4A: Versioned Dataset Cases (v1.2) */}
      {displayedCases.length > 0 && (
        <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-[#0F172A]">
              {t.eval.datasetTitle(
                compare?.dataset_version ?? "v1.2",
                displayedCases.length
              )}
            </h2>
            <span className="font-mono text-[11px] text-[#64748B]">
              prompt={simResult?.prompt_version ?? "v2_strict_grounded"}
            </span>
          </div>

          <div className="mt-4 overflow-x-auto rounded-xl border border-[#E2E8F0]">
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
                {displayedCases.map((c) => (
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
        </section>
      )}

      {/* Section 4B: Compact Live Request Logs */}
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

        <div className="mt-4 max-h-[340px] space-y-2 overflow-y-auto pr-1">
          {logs.length === 0 ? (
            <div className="blueprint-grid rounded-xl border border-dashed border-[#CBD5E1] py-6 text-center text-xs text-[#64748B]">
              {t.eval.noLogs}
            </div>
          ) : (
            logs.map((entry) => (
              <div
                key={entry.id}
                className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs"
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
                  <div className="mt-1.5 truncate text-[#0F172A]">
                    <span className="font-semibold text-[#475569]">
                      {t.eval.inputLabel}:{" "}
                    </span>
                    {entry.input_message}
                  </div>
                )}

                {(entry.error_code || entry.public_message) && (
                  <div className="mt-1.5 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1 font-mono text-[11px] text-red-700">
                    {entry.error_code ? `[${entry.error_code}] ` : ""}
                    {entry.public_message || t.eval.errorFallback}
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
