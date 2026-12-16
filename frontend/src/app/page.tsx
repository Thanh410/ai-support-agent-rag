"use client";

import { useCallback, useEffect, useState } from "react";
import { HeaderBar, type ActiveTab } from "@/components/HeaderBar";
import { KnowledgeBaseTab } from "@/components/KnowledgeBaseTab";
import { LogsAndEvalTab } from "@/components/LogsAndEvalTab";
import { SupportChatTab } from "@/components/SupportChatTab";
import { api } from "@/lib/api";
import type { HealthStatus } from "@/types/api";

export default function HomePage() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("chat");
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  const refreshHealth = useCallback(async () => {
    try {
      const data = await api.getHealth();
      setHealth(data);
      setHealthError(null);
    } catch (err) {
      setHealth(null);
      setHealthError(err instanceof Error ? err.message : "Health check failed");
    }
  }, []);

  useEffect(() => {
    void refreshHealth();
  }, [refreshHealth]);

  return (
    <div className="min-h-screen bg-[#F7F9FC]">
      <HeaderBar
        activeTab={activeTab}
        onTabChange={setActiveTab}
        health={health}
        healthError={healthError}
        onRefreshHealth={() => void refreshHealth()}
      />

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
        {activeTab === "chat" && (
          <SupportChatTab onDataChanged={() => void refreshHealth()} />
        )}
        {activeTab === "kb" && (
          <KnowledgeBaseTab onDataChanged={() => void refreshHealth()} />
        )}
        {activeTab === "logs" && <LogsAndEvalTab />}
      </main>
    </div>
  );
}
