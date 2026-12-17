"use client";

import {
  Activity,
  BookOpen,
  Briefcase,
  Building2,
  CheckCircle2,
  Cpu,
  Inbox,
  Layers,
  MessageSquare,
  RefreshCw,
  ShoppingBag,
  Stethoscope,
} from "lucide-react";
import { useI18n } from "@/lib/i18n";
import type {
  EvalReportResponse,
  HealthStatus,
  IndustryId,
  ViewMode,
} from "@/types/api";

export type ActiveTab = "chat" | "inbox" | "kb" | "logs";

interface HeaderBarProps {
  activeTab: ActiveTab;
  onTabChange: (tab: ActiveTab) => void;
  viewMode: ViewMode;
  onViewModeChange: (mode: ViewMode) => void;
  industry: IndustryId;
  onIndustryChange: (industry: IndustryId) => void;
  pendingHandoffCount: number;
  health: HealthStatus | null;
  healthError: string | null;
  evalReport: EvalReportResponse | null;
  onRefreshHealth: () => void;
  onOpenArchitecture: () => void;
}

function NovaTechLogo() {
  return (
    <svg
      width="36"
      height="36"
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
  viewMode,
  onViewModeChange,
  industry,
  onIndustryChange,
  pendingHandoffCount,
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

  const activeDocCount =
    health?.industry_document_counts?.[industry] ??
    health?.document_count ??
    null;

  const tabs: {
    id: ActiveTab;
    label: string;
    icon: React.ReactNode;
    badge?: number;
  }[] = [
    {
      id: "chat",
      label: t.header.tabDemo,
      icon: <MessageSquare className="h-3.5 w-3.5" />,
    },
    {
      id: "inbox",
      label: t.header.tabInbox(pendingHandoffCount),
      icon: <Inbox className="h-3.5 w-3.5" />,
      badge: pendingHandoffCount,
    },
    {
      id: "kb",
      label: t.header.tabKb(activeDocCount),
      icon: <BookOpen className="h-3.5 w-3.5" />,
    },
    {
      id: "logs",
      label: t.header.tabEval,
      icon: <Activity className="h-3.5 w-3.5" />,
    },
  ];

  const industryOptions: {
    id: IndustryId;
    label: string;
    icon: React.ReactNode;
  }[] = [
    {
      id: "ecommerce",
      label: t.header.industries.ecommerce,
      icon: <ShoppingBag className="h-3 w-3" />,
    },
    {
      id: "healthcare",
      label: t.header.industries.healthcare,
      icon: <Stethoscope className="h-3 w-3" />,
    },
    {
      id: "b2b_saas",
      label: t.header.industries.b2b_saas,
      icon: <Building2 className="h-3 w-3" />,
    },
  ];

  return (
    <header className="sticky top-0 z-30 border-b border-[#E2E8F0] bg-white/95 shadow-[0_1px_2px_rgba(15,23,42,0.03)] backdrop-blur">
      <div className="mx-auto max-w-[1440px] px-4 py-2.5 sm:px-6">
        {/* Top Row: Brand + Tabs + Actions */}
        <div className="flex flex-col gap-2.5 xl:flex-row xl:items-center xl:justify-between">
          {/* Left: Geometric Logo + Brand + Health */}
          <div className="flex items-center justify-between gap-3 xl:justify-start">
            <div className="flex items-center gap-2.5">
              <NovaTechLogo />
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-sm font-bold tracking-tight text-[#0F172A] sm:text-[15px]">
                    {t.header.brandTitle}
                  </h1>
                  <span className="inline-flex items-center gap-1 rounded-full border border-[#DBEAFE] bg-[#EFF6FF] px-2 py-0.5 text-[10px] font-medium text-[#1D4ED8]">
                    <span className="h-1.5 w-1.5 rounded-full bg-[#10B981]" />
                    {t.header.brandBadge}
                  </span>
                </div>
                <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-[#64748B]">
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
                  className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    isActive
                      ? "bg-white text-[#2563EB] shadow-sm ring-1 ring-[#E2E8F0]"
                      : "text-[#475569] hover:text-[#0F172A]"
                  }`}
                >
                  {tab.icon}
                  <span>{tab.label}</span>
                  {tab.id === "inbox" && (tab.badge ?? 0) > 0 && (
                    <span className="inline-flex h-4 min-w-[16px] items-center justify-center rounded-full bg-rose-600 px-1 font-mono text-[10px] font-bold text-white">
                      {tab.badge}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>

          {/* Right: Live Pills + EN|VI Toggle + Architecture Modal Button */}
          <div className="flex flex-wrap items-center gap-2">
            <span className="hidden items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 font-mono text-[11px] font-semibold text-emerald-700 sm:inline-flex">
              <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981]" />
              {t.header.testsPill}
            </span>
            <span className="hidden items-center gap-1 rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-1 font-mono text-[11px] font-semibold text-[#4F46E5] sm:inline-flex">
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

        {/* Second Row: Multi-Industry 1-Click Switcher + Business View | Engineer X-Ray Toggle */}
        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-[#F1F5F9] pt-2">
          {/* Multi-Industry 1-Click Switcher */}
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
              {t.header.industryLabel}:
            </span>
            <div
              role="group"
              aria-label="Industry switcher"
              className="inline-flex flex-wrap items-center gap-1 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-0.5"
            >
              {industryOptions.map((opt) => {
                const active = industry === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => onIndustryChange(opt.id)}
                    className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-semibold transition ${
                      active
                        ? "bg-[#2563EB] text-white shadow-sm"
                        : "text-[#475569] hover:bg-white hover:text-[#0F172A]"
                    }`}
                  >
                    {opt.icon}
                    <span>{opt.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Business View | Engineer X-Ray Toggle */}
          <div
            role="group"
            aria-label="View mode toggle"
            className="inline-flex items-center gap-0.5 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-0.5"
          >
            <button
              type="button"
              aria-pressed={viewMode === "business"}
              onClick={() => onViewModeChange("business")}
              className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-semibold transition ${
                viewMode === "business"
                  ? "bg-white text-[#0F172A] shadow-sm ring-1 ring-[#CBD5E1]"
                  : "text-[#64748B] hover:text-[#0F172A]"
              }`}
            >
              <Briefcase className="h-3 w-3 text-[#2563EB]" />
              <span>{t.header.viewBusiness}</span>
            </button>
            <button
              type="button"
              aria-pressed={viewMode === "engineer"}
              onClick={() => onViewModeChange("engineer")}
              className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-semibold transition ${
                viewMode === "engineer"
                  ? "bg-[#0F172A] text-white shadow-sm"
                  : "text-[#64748B] hover:text-[#0F172A]"
              }`}
            >
              <Cpu className="h-3 w-3 text-[#38BDF8]" />
              <span>{t.header.viewEngineer}</span>
            </button>
          </div>
        </div>
      </div>
    </header>
  );
}
