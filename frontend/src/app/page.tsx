"use client";

import { useCallback, useEffect, useState } from "react";
import { ArchitectureModal } from "@/components/ArchitectureModal";
import { HeaderBar, type ActiveTab } from "@/components/HeaderBar";
import { KnowledgeBaseTab } from "@/components/KnowledgeBaseTab";
import { LogsAndEvalTab } from "@/components/LogsAndEvalTab";
import { SupportChatTab } from "@/components/SupportChatTab";
import { SupportInboxTab } from "@/components/SupportInboxTab";
import { api } from "@/lib/api";
import { LocaleProvider } from "@/lib/i18n";
import type {
  EvalReportResponse,
  HealthStatus,
  IndustryId,
  ViewMode,
} from "@/types/api";

function DashboardShell() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("chat");
  const [viewMode, setViewMode] = useState<ViewMode>("business");
  const [industry, setIndustry] = useState<IndustryId>("ecommerce");
  const [pendingHandoffCount, setPendingHandoffCount] = useState(0);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [evalReport, setEvalReport] = useState<EvalReportResponse | null>(null);
  const [architectureOpen, setArchitectureOpen] = useState(false);

  const refreshHealth = useCallback(async () => {
    try {
      const data = await api.getHealth();
      setHealth(data);
      setHealthError(null);
    } catch (err) {
      setHealth(null);
      setHealthError(
        err instanceof Error ? err.message : "Health check failed"
      );
    }
  }, []);

  const refreshEvalSummary = useCallback(async () => {
    try {
      const report = await api.getEvalReport();
      setEvalReport(report);
    } catch {
      // Keep default/previous eval indicator if report is unavailable.
    }
  }, []);

  const refreshPendingHandoffs = useCallback(async () => {
    try {
      const res = await api.listHandoffs("pending");
      setPendingHandoffCount(res.pending_count);
    } catch {
      // Keep previous count if backend is unreachable.
    }
  }, []);

  useEffect(() => {
    let cancelled = false;

    const loadInitial = async () => {
      try {
        const data = await api.getHealth();
        if (!cancelled) {
          setHealth(data);
          setHealthError(null);
        }
      } catch (err) {
        if (!cancelled) {
          setHealth(null);
          setHealthError(
            err instanceof Error ? err.message : "Health check failed"
          );
        }
      }

      try {
        const report = await api.getEvalReport();
        if (!cancelled) {
          setEvalReport(report);
        }
      } catch {
        // Keep default eval indicator when report is unavailable.
      }

      try {
        const handoffs = await api.listHandoffs("pending");
        if (!cancelled) {
          setPendingHandoffCount(handoffs.pending_count);
        }
      } catch {
        // Ignore transient handoff fetch errors on boot.
      }
    };

    void loadInitial();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="blueprint-canvas min-h-screen text-[#0F172A]">
      <HeaderBar
        activeTab={activeTab}
        onTabChange={setActiveTab}
        viewMode={viewMode}
        onViewModeChange={setViewMode}
        industry={industry}
        onIndustryChange={setIndustry}
        pendingHandoffCount={pendingHandoffCount}
        health={health}
        healthError={healthError}
        evalReport={evalReport}
        onRefreshHealth={() => {
          void refreshHealth();
          void refreshEvalSummary();
          void refreshPendingHandoffs();
        }}
        onOpenArchitecture={() => setArchitectureOpen(true)}
      />

      <main className="mx-auto max-w-[1440px] px-4 py-5 sm:px-6">
        {activeTab === "chat" && (
          <SupportChatTab
            viewMode={viewMode}
            industry={industry}
            onDataChanged={() => {
              void refreshHealth();
              void refreshPendingHandoffs();
            }}
          />
        )}
        {activeTab === "inbox" && (
          <SupportInboxTab
            onPendingCountChange={setPendingHandoffCount}
            onDataChanged={() => void refreshHealth()}
          />
        )}
        {activeTab === "kb" && (
          <KnowledgeBaseTab
            industry={industry}
            onDataChanged={() => void refreshHealth()}
          />
        )}
        {activeTab === "logs" && <LogsAndEvalTab />}
      </main>

      <ArchitectureModal
        open={architectureOpen}
        onClose={() => setArchitectureOpen(false)}
      />
    </div>
  );
}

export default function HomePage() {
  return (
    <LocaleProvider>
      <DashboardShell />
    </LocaleProvider>
  );
}
