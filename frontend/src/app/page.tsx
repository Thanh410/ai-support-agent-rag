"use client";

import { useCallback, useEffect, useState } from "react";
import { EvalAndDocsTab } from "@/components/EvalAndDocsTab";
import { HeaderBar, type ActiveTab } from "@/components/HeaderBar";
import { SupportChatTab } from "@/components/SupportChatTab";
import { SupportInboxTab } from "@/components/SupportInboxTab";
import { WebsiteWidgetPreview } from "@/components/WebsiteWidgetPreview";
import { api } from "@/lib/api";
import { LocaleProvider } from "@/lib/i18n";
import type { IndustryId } from "@/types/api";

function DashboardShell() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("chat");
  const [xrayEnabled, setXrayEnabled] = useState(false);
  const [widgetEnabled, setWidgetEnabled] = useState(false);
  const [industry, setIndustry] = useState<IndustryId>("ecommerce");
  const [pendingHandoffCount, setPendingHandoffCount] = useState(0);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [syncVersion, setSyncVersion] = useState(0);

  const refreshPendingHandoffs = useCallback(async () => {
    setSyncVersion((v) => v + 1);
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
    <div className="min-h-screen bg-[#F9FAFB] text-[#0F172A]">
      <HeaderBar
        activeTab={activeTab}
        onTabChange={setActiveTab}
        xrayEnabled={xrayEnabled}
        onXrayToggle={setXrayEnabled}
        widgetEnabled={widgetEnabled}
        onWidgetToggle={setWidgetEnabled}
        industry={industry}
        onIndustryChange={setIndustry}
        pendingHandoffCount={pendingHandoffCount}
      />

      <main className="mx-auto max-w-[1360px] px-4 py-6 sm:px-6">
        {activeTab === "chat" && (
          <SupportChatTab
            xrayEnabled={xrayEnabled}
            industry={industry}
            activeSessionId={activeSessionId}
            syncVersion={syncVersion}
            onSessionChange={setActiveSessionId}
            onOpenInbox={() => setActiveTab("inbox")}
            onEnableXray={() => setXrayEnabled(true)}
            onDataChanged={() => void refreshPendingHandoffs()}
          />
        )}
        {activeTab === "inbox" && (
          <SupportInboxTab
            onPendingCountChange={setPendingHandoffCount}
            onDataChanged={() => void refreshPendingHandoffs()}
          />
        )}
        {activeTab === "eval" && (
          <EvalAndDocsTab
            industry={industry}
            onOpenChat={() => setActiveTab("chat")}
          />
        )}
      </main>

      {widgetEnabled && (
        <WebsiteWidgetPreview
          enabled={widgetEnabled}
          industry={industry}
          activeSessionId={activeSessionId}
          syncVersion={syncVersion}
          onSessionChange={(sid) => setActiveSessionId(sid)}
          onDataChanged={() => void refreshPendingHandoffs()}
          onDisable={() => setWidgetEnabled(false)}
        />
      )}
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
