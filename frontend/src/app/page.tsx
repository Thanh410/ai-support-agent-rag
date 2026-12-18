"use client";

import { useCallback, useEffect, useState } from "react";
import { EvalAndDocsTab } from "@/components/EvalAndDocsTab";
import { HeaderBar, type ActiveTab } from "@/components/HeaderBar";
import { SupportChatTab } from "@/components/SupportChatTab";
import { SupportInboxTab } from "@/components/SupportInboxTab";
import { api } from "@/lib/api";
import { LocaleProvider } from "@/lib/i18n";
import type { IndustryId } from "@/types/api";

function DashboardShell() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("chat");
  const [xrayEnabled, setXrayEnabled] = useState(false);
  const [industry, setIndustry] = useState<IndustryId>("ecommerce");
  const [pendingHandoffCount, setPendingHandoffCount] = useState(0);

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
        industry={industry}
        onIndustryChange={setIndustry}
        pendingHandoffCount={pendingHandoffCount}
      />

      <main className="mx-auto max-w-[1360px] px-4 py-6 sm:px-6">
        {activeTab === "chat" && (
          <SupportChatTab
            xrayEnabled={xrayEnabled}
            industry={industry}
            onDataChanged={() => void refreshPendingHandoffs()}
          />
        )}
        {activeTab === "inbox" && (
          <SupportInboxTab
            onPendingCountChange={setPendingHandoffCount}
            onDataChanged={() => void refreshPendingHandoffs()}
          />
        )}
        {activeTab === "eval" && <EvalAndDocsTab industry={industry} />}
      </main>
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
