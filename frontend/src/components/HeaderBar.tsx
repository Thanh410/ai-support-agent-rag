"use client";

import { BookOpenCheck, Inbox, MessageCircle, MessageSquare } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import type { IndustryId } from "@/types/api";

export type ActiveTab = "chat" | "inbox" | "eval";

interface HeaderBarProps {
  activeTab: ActiveTab;
  onTabChange: (tab: ActiveTab) => void;
  xrayEnabled: boolean;
  onXrayToggle: (enabled: boolean) => void;
  widgetEnabled: boolean;
  onWidgetToggle: (enabled: boolean) => void;
  industry: IndustryId;
  onIndustryChange: (industry: IndustryId) => void;
  pendingHandoffCount: number;
}

function CopilotLogo() {
  return (
    <svg
      width="28"
      height="28"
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
        d="M19 8L28.5 13.5V24.5L19 30L9.5 24.5V13.5L19 8Z"
        fill="#2563EB"
        fillOpacity="0.12"
        stroke="#2563EB"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <circle cx="19" cy="19" r="3.2" fill="#2563EB" />
    </svg>
  );
}

export function HeaderBar({
  activeTab,
  onTabChange,
  xrayEnabled,
  onXrayToggle,
  widgetEnabled,
  onWidgetToggle,
  industry,
  onIndustryChange,
  pendingHandoffCount,
}: HeaderBarProps) {
  const { locale, setLocale, t } = useI18n();

  const tabs: {
    id: ActiveTab;
    label: string;
    icon: React.ReactNode;
    badge?: number;
  }[] = [
    {
      id: "chat",
      label: t.header.tabChat,
      icon: <MessageSquare className="h-3.5 w-3.5" />,
    },
    {
      id: "inbox",
      label: t.header.tabInbox,
      icon: <Inbox className="h-3.5 w-3.5" />,
      badge: pendingHandoffCount,
    },
    {
      id: "eval",
      label: t.header.tabEvalDocs,
      icon: <BookOpenCheck className="h-3.5 w-3.5" />,
    },
  ];

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/95 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-[1360px] items-center justify-between gap-3 px-4 sm:px-6">
        {/* Left: Logo + Support Copilot + Industry Dropdown */}
        <div className="flex min-w-0 items-center gap-2.5">
          <CopilotLogo />
          <span className="truncate text-sm font-semibold tracking-tight text-slate-900">
            {t.header.brandTitle}
          </span>
          <select
            value={industry}
            onChange={(e) => onIndustryChange(e.target.value as IndustryId)}
            aria-label={t.header.industryLabel}
            className="ml-1 rounded-lg border border-slate-200 bg-slate-50/80 px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:border-slate-300 focus:border-blue-500 focus:bg-white focus:outline-none"
          >
            <option value="ecommerce">{t.header.industries.ecommerce}</option>
            <option value="healthcare">{t.header.industries.healthcare}</option>
            <option value="b2b_saas">{t.header.industries.b2b_saas}</option>
          </select>
        </div>

        {/* Center: 3 Main Tabs */}
        <nav
          aria-label="Primary navigation"
          className="inline-flex items-center gap-1 rounded-lg border border-slate-200/80 bg-slate-100/75 p-0.5"
        >
          {tabs.map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onTabChange(tab.id)}
                className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-md px-3 py-1.5 text-xs font-medium transition ${
                  isActive
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                <span className={isActive ? "text-blue-600" : "text-slate-400"}>
                  {tab.icon}
                </span>
                <span>{tab.label}</span>
                {tab.id === "inbox" && (
                  <span
                    className={`inline-flex h-4 min-w-[16px] items-center justify-center rounded-full px-1 text-[10px] font-semibold ${
                      (tab.badge ?? 0) > 0
                        ? "bg-rose-600 text-white"
                        : "bg-slate-200/80 text-slate-600"
                    }`}
                  >
                    {tab.badge ?? 0}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        {/* Right: Widget Preview + X-Ray Switch + EN | VI Language Switch */}
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            aria-pressed={widgetEnabled}
            onClick={() => onWidgetToggle(!widgetEnabled)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
              widgetEnabled
                ? "border-blue-200 bg-blue-50 text-blue-700"
                : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50 hover:text-slate-900"
            }`}
          >
            <MessageCircle
              className={`h-3.5 w-3.5 ${
                widgetEnabled ? "text-blue-600" : "text-slate-400"
              }`}
            />
            <span>{t.header.widgetLabel}</span>
          </button>

          <button
            type="button"
            role="switch"
            aria-checked={xrayEnabled}
            onClick={() => onXrayToggle(!xrayEnabled)}
            className="inline-flex items-center gap-2 rounded-lg px-1.5 py-1 text-xs font-medium text-slate-700 transition hover:text-slate-900"
          >
            <span>{t.header.xrayLabel}</span>
            <span
              className={`relative inline-flex h-4 w-7 shrink-0 items-center rounded-full transition-colors ${
                xrayEnabled ? "bg-blue-600" : "bg-slate-200"
              }`}
            >
              <span
                className={`inline-block h-3 w-3 transform rounded-full bg-white shadow-sm transition-transform ${
                  xrayEnabled ? "translate-x-3.5" : "translate-x-0.5"
                }`}
              />
            </span>
          </button>

          <div
            role="group"
            aria-label="Language switch"
            className="inline-flex items-center rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-[11px] font-medium"
          >
            <button
              type="button"
              onClick={() => setLocale("vi")}
              aria-pressed={locale === "vi"}
              className={`rounded-md px-2 py-0.5 transition ${
                locale === "vi"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-500 hover:text-slate-800"
              }`}
            >
              VI
            </button>
            <button
              type="button"
              onClick={() => setLocale("en")}
              aria-pressed={locale === "en"}
              className={`rounded-md px-2 py-0.5 transition ${
                locale === "en"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-500 hover:text-slate-800"
              }`}
            >
              EN
            </button>
          </div>
        </div>
      </div>
    </header>
  );
}
