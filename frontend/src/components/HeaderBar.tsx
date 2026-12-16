"use client";

import {
  Activity,
  BookOpen,
  Cpu,
  Database,
  MessageSquare,
  RefreshCw,
} from "lucide-react";
import type { HealthStatus } from "@/types/api";

export type ActiveTab = "chat" | "kb" | "logs";

interface HeaderBarProps {
  activeTab: ActiveTab;
  onTabChange: (tab: ActiveTab) => void;
  health: HealthStatus | null;
  healthError: string | null;
  onRefreshHealth: () => void;
}

export function HeaderBar({
  activeTab,
  onTabChange,
  health,
  healthError,
  onRefreshHealth,
}: HeaderBarProps) {
  const tabs: { id: ActiveTab; label: string; icon: React.ReactNode }[] = [
    {
      id: "chat",
      label: "Support Chat",
      icon: <MessageSquare className="h-4 w-4" />,
    },
    {
      id: "kb",
      label: "Knowledge Base (RAG)",
      icon: <BookOpen className="h-4 w-4" />,
    },
    {
      id: "logs",
      label: "Logs & RAG Eval",
      icon: <Activity className="h-4 w-4" />,
    },
  ];

  return (
    <header className="sticky top-0 z-20 border-b border-[#E2E8F0] bg-white/95 backdrop-blur">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="flex flex-col gap-3 py-3.5 md:flex-row md:items-center md:justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-[#BFDBFE] bg-[#EFF6FF] text-[#2563EB]">
              <Cpu className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-semibold tracking-tight text-[#0F172A]">
                  NovaTech AI Support Console
                </h1>
                <span className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-1.5 py-0.5 font-mono text-[11px] text-[#475569]">
                  RAG + AGENT
                </span>
              </div>
              <p className="text-xs text-[#64748B]">
                Grounded citations, schema tool calling, session isolation &amp; evaluation telemetry
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {health ? (
              <div className="flex flex-wrap items-center gap-2 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5 text-xs">
                <span className="inline-flex items-center gap-1.5 font-medium text-emerald-700">
                  <span className="h-2 w-2 rounded-full bg-emerald-500" />
                  API Healthy
                </span>
                <span className="text-[#CBD5E1]">|</span>
                <span className="inline-flex items-center gap-1 font-mono text-[11px] text-[#334155]">
                  <Database className="h-3.5 w-3.5 text-[#2563EB]" />
                  {health.document_count} docs / {health.chunk_count} chunks
                </span>
                <span className="text-[#CBD5E1]">|</span>
                <span className="rounded bg-[#EFF6FF] px-1.5 py-0.5 font-mono text-[11px] font-medium text-[#2563EB]">
                  LLM={health.llm_provider}
                </span>
              </div>
            ) : (
              <div className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 text-xs text-red-700">
                <span className="h-2 w-2 rounded-full bg-red-500" />
                {healthError ? "Backend Unreachable" : "Checking health..."}
              </div>
            )}
            <button
              type="button"
              onClick={onRefreshHealth}
              title="Refresh system health"
              className="inline-flex items-center justify-center rounded-lg border border-[#E2E8F0] bg-white p-1.5 text-[#475569] transition hover:border-[#CBD5E1] hover:bg-[#F8FAFC] hover:text-[#0F172A]"
            >
              <RefreshCw className="h-4 w-4" />
            </button>
          </div>
        </div>

        <nav className="-mb-px flex gap-1 overflow-x-auto" aria-label="Tabs">
          {tabs.map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onTabChange(tab.id)}
                className={`inline-flex items-center gap-2 whitespace-nowrap border-b-2 px-4 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? "border-[#2563EB] text-[#2563EB]"
                    : "border-transparent text-[#64748B] hover:border-[#CBD5E1] hover:text-[#0F172A]"
                }`}
              >
                {tab.icon}
                {tab.label}
              </button>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
