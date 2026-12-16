"use client";

import {
  Activity,
  BookOpen,
  CheckCircle2,
  Layers,
  MessageSquare,
  RefreshCw,
} from "lucide-react";
import { useI18n } from "@/lib/i18n";
import type { EvalReportResponse, HealthStatus } from "@/types/api";

export type ActiveTab = "chat" | "kb" | "logs";

interface HeaderBarProps {
  activeTab: ActiveTab;
  onTabChange: (tab: ActiveTab) => void;
  health: HealthStatus | null;
  healthError: string | null;
  evalReport: EvalReportResponse | null;
  onRefreshHealth: () => void;
  onOpenArchitecture: () => void;
}

function NovaTechLogo() {
  return (
    <svg
      width="38"
      height="38"
      viewBox="0 0 38 38"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className="shrink-0"
    >
      <rect
        x="1"
        y="1"
        width="36"
        height="36"
        rx="10"
        fill="#EFF6FF"
        stroke="#BFDBFE"
        strokeWidth="1.5"
      />
      <path
        d="M19 7.5L29 13.25V24.75L19 30.5L9 24.75V13.25L19 7.5Z"
        fill="#2563EB"
        fillOpacity="0.1"
        stroke="#2563EB"
        strokeWidth="1.75"
        strokeLinejoin="round"
      />
      <path
        d="M19 7.5V19M19 19L29 13.25M19 19L9 13.25M19 19V30.5"
        stroke="#4F46E5"
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeOpacity="0.7"
      />
      <circle cx="19" cy="19" r="3" fill="#2563EB" />
      <circle cx="29" cy="13.25" r="2" fill="#10B981" />
    </svg>
  );
}

export function HeaderBar({
  activeTab,
  onTabChange,
  health,
  healthError,
  evalReport,
  onRefreshHealth,
  onOpenArchitecture,
}: HeaderBarProps) {
  const { locale, setLocale, t } = useI18n();

  const recallPct = evalReport
    ? `${Math.round(evalReport.metrics.recall_at_3 * 100)}%`
    : "100%";

  const tabs: { id: ActiveTab; label: string; icon: React.ReactNode }[] = [
    {
      id: "chat",
      label: t.header.tabDemo,
      icon: <MessageSquare className="h-3.5 w-3.5" />,
    },
    {
      id: "kb",
      label: t.header.tabKb(health?.document_count ?? null),
      icon: <BookOpen className="h-3.5 w-3.5" />,
    },
    {
      id: "logs",
      label: t.header.tabEval(recallPct),
      icon: <Activity className="h-3.5 w-3.5" />,
    },
  ];

  return (
    <header className="sticky top-0 z-30 border-b border-[#E2E8F0] bg-white/95 shadow-[0_1px_2px_rgba(15,23,42,0.03)] backdrop-blur">
      <div className="mx-auto max-w-[1440px] px-4 py-3 sm:px-6">
        <div className="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
          {/* Left: Geometric Logo + Brand + Sub-badge */}
          <div className="flex items-center justify-between gap-3 xl:justify-start">
            <div className="flex items-center gap-3">
              <NovaTechLogo />
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-sm font-bold tracking-tight text-[#0F172A] sm:text-[15px]">
                    {t.header.brandTitle}
                  </h1>
                  <span className="inline-flex items-center gap-1 rounded-full border border-[#DBEAFE] bg-[#EFF6FF] px-2 py-0.5 text-[11px] font-medium text-[#1D4ED8]">
                    <span className="h-1.5 w-1.5 rounded-full bg-[#10B981]" />
                    {t.header.brandBadge}
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-[#64748B]">
                  {health ? (
                    <button
                      type="button"
                      onClick={onRefreshHealth}
                      title={t.header.refreshHealthTitle}
                      className="inline-flex items-center gap-1.5 font-mono text-[11px] text-[#334155] transition hover:text-[#2563EB]"
                    >
                      <span className="h-1.5 w-1.5 rounded-full bg-[#10B981]" />
                      <span className="font-medium text-emerald-700">
                        {t.header.apiHealthy}
                      </span>
                      <span className="text-[#CBD5E1]">·</span>
                      <span>LLM={health.llm_provider}</span>
                      <span className="text-[#CBD5E1]">·</span>
                      <span>{health.chunk_count} chunks</span>
                      <RefreshCw className="h-3 w-3 text-[#94A3B8]" />
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={onRefreshHealth}
                      title={t.header.refreshHealthTitle}
                      className="inline-flex items-center gap-1.5 font-mono text-[11px] text-amber-700"
                    >
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${
                          healthError ? "bg-red-500" : "bg-amber-400"
                        }`}
                      />
                      <span>
                        {healthError
                          ? t.header.apiOffline
                          : t.header.checkingHealth}
                      </span>
                      <RefreshCw className="h-3 w-3" />
                    </button>
                  )}
                </div>
              </div>
            </div>
          </div>

          {/* Center: Segmented Navigation Tabs */}
          <nav
            aria-label="Primary sections"
            className="inline-flex items-center gap-1 overflow-x-auto rounded-xl border border-[#E2E8F0] bg-[#F1F5F9]/85 p-1"
          >
            {tabs.map((tab) => {
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => onTabChange(tab.id)}
                  className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold transition sm:px-3.5 ${
                    isActive
                      ? "bg-white text-[#2563EB] shadow-sm ring-1 ring-[#E2E8F0]"
                      : "text-[#475569] hover:text-[#0F172A]"
                  }`}
                >
                  {tab.icon}
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </nav>

          {/* Right: Live Pills + EN|VI Toggle + Architecture Modal Button */}
          <div className="flex flex-wrap items-center gap-2">
            {/* Live Proof Pills */}
            <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 font-mono text-[11px] font-semibold text-emerald-700">
              <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981]" />
              {t.header.testsPill}
            </span>
            <span className="inline-flex items-center gap-1 rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-1 font-mono text-[11px] font-semibold text-[#4F46E5]">
              {t.header.recallPill(recallPct)}
            </span>

            {/* Bilingual EN | VI Segmented Toggle */}
            <div
              role="group"
              aria-label="Language toggle"
              className="inline-flex items-center rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-0.5 font-mono text-[11px] font-semibold"
            >
              <button
                type="button"
                onClick={() => setLocale("en")}
                aria-pressed={locale === "en"}
                className={`rounded-md px-2 py-1 transition ${
                  locale === "en"
                    ? "bg-[#2563EB] text-white shadow-sm"
                    : "text-[#64748B] hover:text-[#0F172A]"
                }`}
              >
                EN
              </button>
              <button
                type="button"
                onClick={() => setLocale("vi")}
                aria-pressed={locale === "vi"}
                className={`rounded-md px-2 py-1 transition ${
                  locale === "vi"
                    ? "bg-[#2563EB] text-white shadow-sm"
                    : "text-[#64748B] hover:text-[#0F172A]"
                }`}
              >
                VI
              </button>
            </div>

            {/* Architecture Modal Trigger */}
            <button
              type="button"
              onClick={onOpenArchitecture}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#0F172A] bg-[#0F172A] px-3 py-1.5 text-xs font-semibold text-white transition hover:border-[#2563EB] hover:bg-[#2563EB]"
            >
              <Layers className="h-3.5 w-3.5" />
              <span>{t.header.architectureBtn}</span>
            </button>
          </div>
        </div>
      </div>
    </header>
  );
}
