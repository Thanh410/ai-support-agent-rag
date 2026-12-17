"use client";

import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Cpu,
  FileText,
  Headphones,
  Loader2,
  Lock,
  MessageSquarePlus,
  Package,
  Play,
  Radar,
  Send,
  ShieldCheck,
  Sparkles,
  User,
  Wrench,
} from "lucide-react";
import { api } from "@/lib/api";
import { useI18n, type GuidedScenarioItem } from "@/lib/i18n";
import type {
  Citation,
  HandoffTicket,
  IndustryId,
  MessageRecord,
  SessionSummary,
  ToolCallRecord,
  ViewMode,
} from "@/types/api";

interface SupportChatTabProps {
  viewMode: ViewMode;
  industry: IndustryId;
  onDataChanged: () => void;
}

const RAG_THRESHOLD = 0.22;

function truncatePrincipalId(principalId: string | null): string {
  if (!principalId) return "—";
  if (principalId.length <= 16) return principalId;
  return `${principalId.slice(0, 8)}…${principalId.slice(-4)}`;
}

function citationKey(messageId: string, c: Citation, index: number): string {
  return `${messageId}:${c.doc_id}:${c.chunk_index}:${index}`;
}

function renderFormattedText(text: string) {
  const lines = text.split("\n");
  return lines.map((line, lineIdx) => {
    const tokens = line.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
    return (
      <Fragment key={lineIdx}>
        {tokens.map((tok, tokIdx) => {
          if (tok.startsWith("**") && tok.endsWith("**") && tok.length > 4) {
            return (
              <strong key={tokIdx} className="font-semibold text-[#0F172A]">
                {tok.slice(2, -2)}
              </strong>
            );
          }
          if (tok.startsWith("`") && tok.endsWith("`") && tok.length > 2) {
            return (
              <code
                key={tokIdx}
                className="rounded bg-[#F1F5F9] px-1.5 py-0.5 font-mono text-[12px] text-[#1E3A8A]"
              >
                {tok.slice(1, -1)}
              </code>
            );
          }
          return <Fragment key={tokIdx}>{tok}</Fragment>;
        })}
        {lineIdx < lines.length - 1 && <br />}
      </Fragment>
    );
  });
}

function ScenarioAccentBadge({
  accent,
  tag,
}: {
  accent: GuidedScenarioItem["accent"];
  tag: string;
}) {
  const styles: Record<GuidedScenarioItem["accent"], string> = {
    cobalt: "border-[#BFDBFE] bg-[#EFF6FF] text-[#1D4ED8]",
    indigo: "border-indigo-200 bg-indigo-50 text-[#4F46E5]",
    amber: "border-amber-200 bg-amber-50 text-amber-800",
    rose: "border-rose-200 bg-rose-50 text-rose-700",
    slate: "border-[#CBD5E1] bg-[#F1F5F9] text-[#334155]",
  };
  return (
    <span
      className={`rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${styles[accent]}`}
    >
      {tag}
    </span>
  );
}

function HandoffTicketCard({
  ticket,
  titleLabel,
  reasonLabel,
  summaryLabel,
}: {
  ticket: HandoffTicket;
  titleLabel: string;
  reasonLabel: string;
  summaryLabel: string;
}) {
  return (
    <div className="rounded-xl border border-amber-300 bg-amber-50/80 p-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-semibold text-amber-950">
          <Headphones className="h-3.5 w-3.5 text-amber-700" />
          <span>{titleLabel}</span>
        </div>
        <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px]">
          <span className="rounded bg-white px-2 py-0.5 font-semibold text-amber-950 ring-1 ring-amber-300">
            {ticket.ticket_id}
          </span>
          <span className="rounded bg-amber-200/80 px-1.5 py-0.5 font-semibold uppercase text-amber-950">
            {ticket.priority}
          </span>
          <span className="rounded bg-emerald-100 px-1.5 py-0.5 font-semibold uppercase text-emerald-800">
            {ticket.status}
          </span>
        </div>
      </div>
      <div className="mt-2 space-y-1 text-[11px] leading-relaxed text-[#334155]">
        <div>
          <span className="font-semibold text-[#0F172A]">{reasonLabel}: </span>
          {ticket.reason}
        </div>
        <div>
          <span className="font-semibold text-[#0F172A]">{summaryLabel}: </span>
          {ticket.summary}
        </div>
      </div>
    </div>
  );
}

function XRayToolCard({
  call,
  argsLabel,
  sanitizedLabel,
}: {
  call: ToolCallRecord;
  argsLabel: string;
  sanitizedLabel: string;
}) {
  const statusStyles: Record<ToolCallRecord["status"], string> = {
    success: "border-emerald-200 bg-emerald-50 text-emerald-700",
    not_found: "border-amber-200 bg-amber-50 text-amber-800",
    timeout: "border-red-200 bg-red-50 text-red-700",
    error: "border-red-200 bg-red-50 text-red-700",
  };

  return (
    <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-mono text-[11px] font-semibold text-[#0F172A]">
          <Wrench className="h-3.5 w-3.5 text-[#2563EB]" />
          <span>{call.tool_name}</span>
        </div>
        <div className="flex items-center gap-1.5">
          <span
            className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase ${statusStyles[call.status]}`}
          >
            {call.error_code || call.status}
          </span>
          <span className="font-mono text-[10px] text-[#64748B]">
            {call.latency_ms.toFixed(1)}ms
          </span>
        </div>
      </div>
      <div className="mt-1.5 overflow-x-auto rounded border border-[#E2E8F0] bg-white px-2 py-1 font-mono text-[10px] text-[#475569]">
        <span className="text-[#94A3B8]">{argsLabel}: </span>
        {JSON.stringify(call.arguments)}
      </div>
      <div className="mt-1.5 text-[11px] text-[#334155]">
        {call.result_summary}
      </div>
      {call.public_message && (
        <div className="mt-1.5 rounded-lg border border-amber-200 bg-amber-50/80 px-2 py-1.5 text-[11px] text-amber-900">
          <span className="font-mono text-[10px] font-semibold uppercase text-amber-800">
            {sanitizedLabel}
            {call.error_code ? ` (${call.error_code})` : ""}:{" "}
          </span>
          <span>{call.public_message}</span>
        </div>
      )}
    </div>
  );
}

export function SupportChatTab({
  viewMode,
  industry,
  onDataChanged,
}: SupportChatTabProps) {
  const { t } = useI18n();
  const isEngineerView = viewMode === "engineer";
  const activeScenarios = t.chat.scenariosByIndustry[industry] ?? t.chat.scenarios;

  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageRecord[]>([]);
  const [activeOrderId, setActiveOrderId] = useState<string | null>(null);
  const [principalId, setPrincipalId] = useState<string | null>(null);

  const [selectedAssistantId, setSelectedAssistantId] = useState<string | null>(
    null
  );
  const [highlightedCitationKey, setHighlightedCitationKey] = useState<
    string | null
  >(null);
  const [expandedChatCitationKey, setExpandedChatCitationKey] = useState<
    string | null
  >(null);

  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [runningScenarioId, setRunningScenarioId] = useState<string | null>(
    null
  );
  const [loadingSessions, setLoadingSessions] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const xrayCitationRefs = useRef<Record<string, HTMLDivElement | null>>({});

  const loadSessionDetail = useCallback(async (sid: string) => {
    try {
      const detail = await api.getSessionDetail(sid);
      setMessages(detail.messages);
      setActiveOrderId(detail.session.active_order_id);
      setPrincipalId(api.getCurrentPrincipalId());

      const latestAssistant = [...detail.messages]
        .reverse()
        .find((m) => m.role === "assistant");
      setSelectedAssistantId(latestAssistant?.id ?? null);
      setHighlightedCitationKey(null);
      setExpandedChatCitationKey(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load session");
    }
  }, []);

  const loadSessions = useCallback(
    async (selectId?: string | null) => {
      try {
        setLoadingSessions(true);
        const res = await api.listSessions();
        setSessions(res.sessions);
        setPrincipalId(api.getCurrentPrincipalId());
        const target =
          selectId !== undefined
            ? selectId
            : activeSessionId || res.sessions[0]?.session_id || null;
        if (target) {
          setActiveSessionId(target);
          await loadSessionDetail(target);
        } else {
          setMessages([]);
          setActiveOrderId(null);
          setSelectedAssistantId(null);
        }
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to list sessions"
        );
      } finally {
        setLoadingSessions(false);
      }
    },
    [activeSessionId, loadSessionDetail]
  );

  useEffect(() => {
    let cancelled = false;

    const bootstrap = async () => {
      try {
        const pid = await api.ensureAuthPrincipal();
        if (!cancelled) {
          setPrincipalId(pid);
        }
      } catch {
        // Handled when API requests run.
      }

      try {
        const res = await api.listSessions();
        if (cancelled) return;
        setSessions(res.sessions);
        setPrincipalId(api.getCurrentPrincipalId());
        const target = res.sessions[0]?.session_id || null;
        if (target) {
          setActiveSessionId(target);
          const detail = await api.getSessionDetail(target);
          if (cancelled) return;
          setMessages(detail.messages);
          setActiveOrderId(detail.session.active_order_id);
          const latestAssistant = [...detail.messages]
            .reverse()
            .find((m) => m.role === "assistant");
          setSelectedAssistantId(latestAssistant?.id ?? null);
        } else {
          setMessages([]);
          setActiveOrderId(null);
          setSelectedAssistantId(null);
        }
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : "Failed to list sessions"
          );
        }
      } finally {
        if (!cancelled) {
          setLoadingSessions(false);
        }
      }
    };

    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const inspectedMessage = useMemo(() => {
    const assistants = messages.filter((m) => m.role === "assistant");
    if (assistants.length === 0) return null;
    if (selectedAssistantId) {
      const match = assistants.find((m) => m.id === selectedAssistantId);
      if (match) return match;
    }
    return assistants[assistants.length - 1];
  }, [messages, selectedAssistantId]);

  const handleNewSession = async () => {
    if (sending) return;
    setError(null);
    try {
      const created = await api.createSession();
      setActiveSessionId(created.session_id);
      setMessages([]);
      setActiveOrderId(null);
      setSelectedAssistantId(null);
      setHighlightedCitationKey(null);
      setExpandedChatCitationKey(null);
      await loadSessions(created.session_id);
      onDataChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create session");
    }
  };

  const handleSelectSession = async (sid: string) => {
    if (sending) return;
    setError(null);
    setActiveSessionId(sid);
    await loadSessionDetail(sid);
  };

  const handleSend = async (customText?: string, scenarioId?: string) => {
    const text = (customText ?? input).trim();
    if (!text || sending) return;

    setError(null);
    setSending(true);
    setRunningScenarioId(scenarioId ?? null);
    if (!customText) setInput("");

    try {
      const resp = await api.sendChat(text, activeSessionId, industry);
      setActiveSessionId(resp.session_id);
      setPrincipalId(api.getCurrentPrincipalId());
      await loadSessions(resp.session_id);
      onDataChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send message");
    } finally {
      setSending(false);
      setRunningScenarioId(null);
    }
  };

  const handleCitationChipClick = (
    messageId: string,
    citation: Citation,
    idx: number
  ) => {
    const key = citationKey(messageId, citation, idx);
    setSelectedAssistantId(messageId);
    setHighlightedCitationKey(key);
    setExpandedChatCitationKey((prev) => (prev === key ? null : key));

    window.setTimeout(() => {
      const el = xrayCitationRefs.current[key];
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    }, 60);
  };

  // Compute guardrail states for inspected message
  const inspectedHasError = useMemo(() => {
    if (!inspectedMessage) return false;
    return inspectedMessage.tool_calls.some(
      (tc) => tc.status === "error" || tc.status === "timeout" || Boolean(tc.error_code)
    );
  }, [inspectedMessage]);

  const inspectedUsedRag = useMemo(() => {
    if (!inspectedMessage) return false;
    return (
      inspectedMessage.citations.length > 0 ||
      inspectedMessage.insufficient_evidence ||
      inspectedMessage.tool_calls.some(
        (tc) => tc.tool_name === "search_knowledge_base"
      )
    );
  }, [inspectedMessage]);

  return (
    <div
      className={`grid grid-cols-1 gap-4 ${
        isEngineerView
          ? "xl:grid-cols-[minmax(265px,25%)_minmax(0,43%)_minmax(310px,32%)]"
          : "xl:grid-cols-[minmax(285px,30%)_minmax(0,70%)]"
      }`}
    >
      {/* LEFT COLUMN: Guided Scenarios + Compact Session Switcher */}
      <aside className="flex flex-col gap-4">
        {/* Guided Scenarios Card */}
        <section className="rounded-2xl border border-[#E2E8F0] bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
          <div className="flex items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-1.5">
                <Sparkles className="h-4 w-4 text-[#2563EB]" />
                <h2 className="text-sm font-semibold text-[#0F172A]">
                  {t.chat.scenariosTitle}
                </h2>
              </div>
              <p className="mt-0.5 text-[11px] text-[#64748B]">
                {t.chat.scenariosSubtitle}
              </p>
            </div>
            <span className="rounded-md bg-[#EFF6FF] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#1D4ED8] ring-1 ring-[#BFDBFE]">
              {t.header.industries[industry]}
            </span>
          </div>

          <div className="mt-3 space-y-2">
            {activeScenarios.map((scenario, idx) => {
              const isRunning = runningScenarioId === scenario.id && sending;
              return (
                <button
                  key={scenario.id}
                  type="button"
                  disabled={sending}
                  onClick={() => void handleSend(scenario.prompt, scenario.id)}
                  className={`group w-full rounded-xl border p-2.5 text-left transition ${
                    isRunning
                      ? "border-[#2563EB] bg-[#EFF6FF] ring-2 ring-[#2563EB]/20"
                      : "border-[#E2E8F0] bg-white hover:border-[#2563EB]/70 hover:bg-[#F8FAFC]"
                  } disabled:cursor-not-allowed disabled:opacity-65`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <span className="font-mono text-[10px] font-bold text-[#94A3B8]">
                        0{idx + 1}
                      </span>
                      <span className="text-xs font-semibold text-[#0F172A] group-hover:text-[#1D4ED8]">
                        {scenario.title}
                      </span>
                    </div>
                    {isRunning ? (
                      <span className="inline-flex items-center gap-1 font-mono text-[10px] font-semibold text-[#2563EB]">
                        <Loader2 className="h-3 w-3 animate-spin" />
                        {t.chat.runningScenario}
                      </span>
                    ) : (
                      <ScenarioAccentBadge
                        accent={scenario.accent}
                        tag={scenario.tag}
                      />
                    )}
                  </div>
                  <p className="mt-1 text-[11px] leading-snug text-[#64748B]">
                    {scenario.description}
                  </p>
                  <div className="mt-1.5 flex items-center justify-between gap-2 rounded-lg bg-[#F8FAFC] px-2 py-1 font-mono text-[10px] text-[#475569] group-hover:bg-white">
                    <span className="truncate">&ldquo;{scenario.prompt}&rdquo;</span>
                    <Play className="h-3 w-3 shrink-0 text-[#2563EB] opacity-70 transition group-hover:opacity-100" />
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        {/* Compact Session Switcher */}
        <section className="rounded-2xl border border-[#E2E8F0] bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[#0F172A]">
                {t.chat.sessionsTitle}
              </h2>
              <p className="text-[11px] text-[#64748B]">
                {t.chat.sessionsSubtitle}
              </p>
            </div>
            <span className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#475569]">
              {sessions.length}
            </span>
          </div>

          <button
            type="button"
            disabled={sending}
            onClick={() => void handleNewSession()}
            className="mt-3 flex w-full items-center justify-center gap-1.5 rounded-xl border border-[#2563EB] bg-[#2563EB] px-3 py-2 text-xs font-semibold text-white transition hover:bg-[#1D4ED8] disabled:opacity-50"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />
            <span>{t.chat.newIsolatedSession}</span>
          </button>

          <div className="thin-scrollbar mt-3 max-h-[240px] space-y-1.5 overflow-y-auto pr-0.5">
            {loadingSessions && sessions.length === 0 ? (
              <div className="py-5 text-center text-xs text-[#64748B]">
                {t.chat.loadingSessions}
              </div>
            ) : sessions.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#CBD5E1] bg-[#F8FAFC] p-3 text-center text-[11px] text-[#64748B]">
                {t.chat.noSessions}
              </div>
            ) : (
              sessions.map((s) => {
                const selected = s.session_id === activeSessionId;
                return (
                  <button
                    key={s.session_id}
                    type="button"
                    onClick={() => void handleSelectSession(s.session_id)}
                    className={`w-full rounded-xl border px-2.5 py-2 text-left transition ${
                      selected
                        ? "border-[#2563EB] bg-[#EFF6FF]/80"
                        : "border-[#E2E8F0] bg-white hover:border-[#CBD5E1] hover:bg-[#F8FAFC]"
                    }`}
                  >
                    <div className="truncate text-xs font-semibold text-[#0F172A]">
                      {s.title}
                    </div>
                    <div className="mt-0.5 flex flex-wrap items-center gap-1.5 font-mono text-[10px] text-[#64748B]">
                      <span>{s.session_id}</span>
                      <span>
                        · {s.message_count} {t.chat.msgsSuffix}
                      </span>
                    </div>
                    {(s.active_order_id || s.status === "handed_off") && (
                      <div className="mt-1 flex flex-wrap gap-1">
                        {s.active_order_id && (
                          <span className="inline-flex items-center gap-1 rounded bg-white px-1.5 py-0.5 font-mono text-[10px] font-medium text-[#2563EB] ring-1 ring-[#BFDBFE]">
                            <Package className="h-2.5 w-2.5" />
                            {s.active_order_id}
                          </span>
                        )}
                        {s.status === "handed_off" && (
                          <span className="rounded bg-amber-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-amber-800">
                            {t.chat.handedOffBadge}
                          </span>
                        )}
                      </div>
                    )}
                  </button>
                );
              })
            )}
          </div>
        </section>
      </aside>

      {/* MIDDLE COLUMN (~43%): Live Customer Chat */}
      <section className="flex min-h-[640px] flex-col rounded-2xl border border-[#E2E8F0] bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)] xl:max-h-[calc(100vh-118px)]">
        {/* Chat Header */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] px-4 py-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-semibold text-[#0F172A]">
                {t.chat.chatTitle}
              </h2>
              {activeSessionId && (
                <span className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-0.5 font-mono text-[10px] font-medium text-[#475569]">
                  {activeSessionId}
                </span>
              )}
            </div>
            <p className="mt-0.5 text-[11px] text-[#64748B]">
              {isEngineerView ? t.chat.chatSubtitle : t.chat.chatSubtitleBusiness}
            </p>
          </div>
          {activeOrderId && (
            <span className="inline-flex items-center gap-1 rounded-full border border-[#BFDBFE] bg-[#EFF6FF] px-2.5 py-1 font-mono text-[11px] font-semibold text-[#2563EB]">
              <Package className="h-3 w-3" />
              {t.chat.activeOrderPrefix}: {activeOrderId}
            </span>
          )}
        </div>

        {/* Messages Stream */}
        <div className="thin-scrollbar flex-1 space-y-4 overflow-y-auto p-4">
          {messages.length === 0 ? (
            <div className="blueprint-grid flex h-full min-h-[420px] flex-col items-center justify-center rounded-xl border border-dashed border-[#CBD5E1] p-6 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-[#BFDBFE] bg-white text-[#2563EB] shadow-sm">
                <Bot className="h-6 w-6" />
              </div>
              <h3 className="mt-3 text-sm font-semibold text-[#0F172A]">
                {t.chat.emptyTitle}
              </h3>
              <p className="mt-1.5 max-w-md text-xs leading-relaxed text-[#64748B]">
                {t.chat.emptyBody}
              </p>
            </div>
          ) : (
            messages.map((msg) => {
              const isUser = msg.role === "user";
              const isHumanAgent = msg.role === "human_agent";
              const isInspected =
                isEngineerView &&
                !isUser &&
                !isHumanAgent &&
                inspectedMessage?.id === msg.id;
              const totalToolLatency = msg.tool_calls.reduce(
                (sum, tc) => sum + tc.latency_ms,
                0
              );

              return (
                <div
                  key={msg.id}
                  className={`flex gap-2.5 ${
                    isUser ? "justify-end" : "justify-start"
                  }`}
                >
                  {!isUser && (
                    <div
                      className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border ${
                        isHumanAgent
                          ? "border-emerald-300 bg-emerald-600 text-white"
                          : isInspected
                          ? "border-[#2563EB] bg-[#2563EB] text-white"
                          : "border-[#BFDBFE] bg-[#EFF6FF] text-[#2563EB]"
                      }`}
                    >
                      {isHumanAgent ? (
                        <Headphones className="h-4 w-4" />
                      ) : (
                        <Bot className="h-4 w-4" />
                      )}
                    </div>
                  )}

                  <div
                    className={`max-w-[88%] space-y-2 ${
                      isUser ? "items-end" : "items-start"
                    }`}
                  >
                    {isUser ? (
                      <div className="rounded-2xl rounded-tr-sm bg-[#2563EB] px-4 py-2.5 text-sm leading-relaxed text-white shadow-sm">
                        <div className="whitespace-pre-wrap">{msg.content}</div>
                      </div>
                    ) : isHumanAgent ? (
                      <div className="w-full rounded-2xl rounded-tl-sm border border-emerald-300 bg-emerald-50/70 p-3.5 text-left shadow-sm">
                        <div className="mb-2 flex flex-wrap items-center justify-between gap-2 border-b border-emerald-200/80 pb-2">
                          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-900">
                            <Headphones className="h-3.5 w-3.5 text-emerald-700" />
                            {t.chat.humanAgentLabel}
                          </span>
                          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 font-mono text-[10px] font-semibold text-emerald-800 ring-1 ring-emerald-300">
                            <CheckCircle2 className="h-3 w-3 text-emerald-600" />
                            {t.chat.humanAgentApprovedBadge}
                          </span>
                        </div>
                        <div className="text-sm leading-relaxed text-[#0F172A]">
                          {renderFormattedText(msg.content)}
                        </div>
                        {msg.citations.length > 0 && (
                          <div className="mt-2.5 flex flex-wrap items-center gap-1.5 border-t border-emerald-200/70 pt-2">
                            <span className="font-mono text-[10px] font-semibold uppercase text-emerald-800">
                              {t.chat.citationsLabel}:
                            </span>
                            {msg.citations.map((cite, idx) => (
                              <span
                                key={`${msg.id}-hc-${idx}`}
                                className="inline-flex items-center gap-1 rounded-md border border-emerald-200 bg-white px-2 py-0.5 font-mono text-[10px] font-semibold text-emerald-800"
                              >
                                <FileText className="h-3 w-3" />
                                {cite.filename} #{cite.chunk_index}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    ) : (
                      <div
                        role={isEngineerView ? "button" : undefined}
                        tabIndex={isEngineerView ? 0 : undefined}
                        onClick={() => {
                          if (!isEngineerView) return;
                          setSelectedAssistantId(msg.id);
                          setHighlightedCitationKey(null);
                        }}
                        onKeyDown={(e) => {
                          if (!isEngineerView) return;
                          if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            setSelectedAssistantId(msg.id);
                            setHighlightedCitationKey(null);
                          }
                        }}
                        className={`w-full rounded-2xl rounded-tl-sm border bg-white p-3.5 text-left transition ${
                          isEngineerView ? "cursor-pointer" : ""
                        } ${
                          isInspected
                            ? "border-[#2563EB] ring-2 ring-[#2563EB]/15"
                            : "border-[#E2E8F0] hover:border-[#94A3B8]"
                        }`}
                      >
                        {/* Top status line inside AI bubble (Engineer X-Ray only) */}
                        {isEngineerView && (
                          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 border-b border-[#F1F5F9] pb-2">
                            <div className="flex flex-wrap items-center gap-1.5">
                              {msg.tool_calls.map((tc, idx) => (
                                <span
                                  key={`${msg.id}-pill-${idx}`}
                                  className={`inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                                    tc.status === "success"
                                      ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                                      : tc.status === "not_found"
                                      ? "border-amber-200 bg-amber-50 text-amber-800"
                                      : "border-red-200 bg-red-50 text-red-700"
                                  }`}
                                >
                                  <Wrench className="h-2.5 w-2.5" />
                                  {tc.tool_name}
                                </span>
                              ))}
                              {totalToolLatency > 0 && (
                                <span className="font-mono text-[10px] text-[#64748B]">
                                  {totalToolLatency.toFixed(1)}ms
                                </span>
                              )}
                            </div>
                            <span
                              className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold ${
                                isInspected
                                  ? "bg-[#EFF6FF] text-[#2563EB]"
                                  : "bg-[#F8FAFC] text-[#64748B]"
                              }`}
                            >
                              <Radar className="h-2.5 w-2.5" />
                              {isInspected
                                ? t.chat.inspectingBadge
                                : t.chat.clickToInspect}
                            </span>
                          </div>
                        )}

                        {/* Message Body */}
                        <div className="text-sm leading-relaxed text-[#1E293B]">
                          {renderFormattedText(msg.content)}
                        </div>

                        {/* Insufficient Evidence Pill */}
                        {msg.insufficient_evidence && (
                          <div className="mt-2.5 flex items-center gap-1.5 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-[11px] font-medium text-amber-800">
                            <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                            <span>{t.chat.insufficientBannerShort}</span>
                          </div>
                        )}

                        {/* Interactive Citation Chips + Expandable Excerpt */}
                        {msg.citations.length > 0 && (
                          <div
                            className="mt-3 space-y-2 border-t border-[#F1F5F9] pt-2.5"
                            onClick={(e) => e.stopPropagation()}
                          >
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
                                {t.chat.citationsLabel}:
                              </span>
                              {msg.citations.map((cite, idx) => {
                                const key = citationKey(msg.id, cite, idx);
                                const isExpanded =
                                  expandedChatCitationKey === key;
                                const isActiveChip =
                                  highlightedCitationKey === key;
                                return (
                                  <button
                                    key={key}
                                    type="button"
                                    onClick={() =>
                                      handleCitationChipClick(msg.id, cite, idx)
                                    }
                                    className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 font-mono text-[10px] font-semibold transition ${
                                      isActiveChip
                                        ? "border-[#2563EB] bg-[#2563EB] text-white"
                                        : "border-[#BFDBFE] bg-[#EFF6FF] text-[#1D4ED8] hover:border-[#2563EB]"
                                    }`}
                                    title={
                                      isExpanded
                                        ? t.chat.collapseExcerpt
                                        : t.chat.expandExcerpt
                                    }
                                  >
                                    <FileText className="h-3 w-3" />
                                    <span>
                                      {cite.filename} #{cite.chunk_index}
                                    </span>
                                    <span
                                      className={
                                        isActiveChip
                                          ? "text-blue-100"
                                          : "text-[#4F46E5]"
                                      }
                                    >
                                      · {cite.score.toFixed(2)}
                                    </span>
                                    {isExpanded ? (
                                      <ChevronUp className="h-3 w-3" />
                                    ) : (
                                      <ChevronDown className="h-3 w-3" />
                                    )}
                                  </button>
                                );
                              })}
                            </div>

                            {/* Expanded Verbatim Citation Excerpt */}
                            {msg.citations.map((cite, idx) => {
                              const key = citationKey(msg.id, cite, idx);
                              if (expandedChatCitationKey !== key) return null;
                              return (
                                <div
                                  key={`${key}-preview`}
                                  className="rounded-xl border border-[#BFDBFE] bg-[#F8FAFC] p-2.5 text-xs"
                                >
                                  <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[10px] text-[#475569]">
                                    <span className="font-semibold text-[#1E3A8A]">
                                      {cite.filename} · chunk #{cite.chunk_index}
                                    </span>
                                    <span>
                                      chars {cite.char_start}–{cite.char_end} ·
                                      score {cite.score.toFixed(4)}
                                    </span>
                                  </div>
                                  <p className="mt-1.5 text-xs leading-relaxed text-[#334155]">
                                    &ldquo;{cite.excerpt}&rdquo;
                                  </p>
                                </div>
                              );
                            })}
                          </div>
                        )}

                        {/* Human Handoff Ticket Card */}
                        {msg.handoff && (
                          <div
                            className="mt-3"
                            onClick={(e) => e.stopPropagation()}
                          >
                            <HandoffTicketCard
                              ticket={msg.handoff}
                              titleLabel={t.chat.handoffTitle}
                              reasonLabel={t.chat.handoffReason}
                              summaryLabel={t.chat.handoffSummary}
                            />
                          </div>
                        )}

                        {isEngineerView && msg.request_id && (
                          <div className="mt-2 font-mono text-[10px] text-[#94A3B8]">
                            {msg.request_id}
                          </div>
                        )}
                      </div>
                    )}
                  </div>

                  {isUser && (
                    <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] text-[#475569]">
                      <User className="h-4 w-4" />
                    </div>
                  )}
                </div>
              );
            })
          )}

          {sending && (
            <div className="flex items-center gap-2 rounded-xl border border-[#BFDBFE] bg-[#EFF6FF]/60 px-3 py-2 text-xs font-medium text-[#1D4ED8]">
              <Loader2 className="h-4 w-4 animate-spin text-[#2563EB]" />
              <span>{t.chat.agentThinking}</span>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Error Banner */}
        {error && (
          <div className="mx-4 mb-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}

        {/* Composer */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void handleSend();
          }}
          className="border-t border-[#E2E8F0] bg-[#F8FAFC]/70 p-3"
        >
          <div className="flex gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={
                t.chat.inputPlaceholderByIndustry[industry] ||
                t.chat.inputPlaceholder
              }
              disabled={sending}
              className="flex-1 rounded-xl border border-[#CBD5E1] bg-white px-3.5 py-2.5 text-sm text-[#0F172A] placeholder:text-[#94A3B8] focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 disabled:bg-[#F8FAFC]"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#2563EB] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#1D4ED8] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {sending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Send className="h-4 w-4" />
              )}
              <span>{t.chat.sendBtn}</span>
            </button>
          </div>
        </form>
      </section>

      {/* RIGHT COLUMN (~32%): Live Execution Trace (Engineer X-Ray Mode only) */}
      {isEngineerView && (
      <aside className="flex flex-col rounded-2xl border border-[#E2E8F0] bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)] xl:max-h-[calc(100vh-118px)]">
        {/* Inspector Header */}
        <div className="flex items-center justify-between gap-2 border-b border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3">
          <div className="flex items-center gap-2">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg border border-indigo-200 bg-indigo-50 text-[#4F46E5]">
              <Radar className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-[#0F172A]">
                {t.chat.xrayTitle}
              </h2>
              <p className="font-mono text-[10px] font-medium uppercase tracking-wider text-[#4F46E5]">
                {t.chat.xraySubtitle}
              </p>
            </div>
          </div>
          {inspectedMessage?.request_id && (
            <span className="rounded-md border border-[#E2E8F0] bg-white px-2 py-0.5 font-mono text-[10px] font-semibold text-[#334155]">
              {inspectedMessage.request_id}
            </span>
          )}
        </div>

        <div className="thin-scrollbar flex-1 space-y-4 overflow-y-auto p-4">
          {/* 1. Security & Auth (Always Visible) */}
          <div className="rounded-xl border border-emerald-200 bg-emerald-50/55 p-3">
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-emerald-800">
                {t.chat.sectionSecurity}
              </span>
              <Lock className="h-3.5 w-3.5 text-[#10B981]" />
            </div>
            <div className="mt-2 inline-flex items-center gap-1.5 rounded-full border border-emerald-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-emerald-800 shadow-sm">
              <ShieldCheck className="h-3.5 w-3.5 text-[#10B981]" />
              <span>{t.chat.hmacVerified}</span>
            </div>
            <div className="mt-2 flex items-center justify-between rounded-lg border border-emerald-200/80 bg-white/80 px-2.5 py-1.5 font-mono text-[11px]">
              <span className="text-[#64748B]">{t.chat.principalLabel}</span>
              <span className="font-semibold text-[#0F172A]">
                {truncatePrincipalId(principalId)}
              </span>
            </div>
            <p className="mt-1.5 text-[10px] text-emerald-800/80">
              {t.chat.tokenProtectedNote}
            </p>
          </div>

          {!inspectedMessage ? (
            <div className="blueprint-grid rounded-xl border border-dashed border-[#CBD5E1] p-6 text-center">
              <Cpu className="mx-auto h-6 w-6 text-[#64748B]" />
              <div className="mt-2 text-xs font-semibold text-[#0F172A]">
                {t.chat.xrayEmptyTitle}
              </div>
              <p className="mt-1 text-[11px] leading-relaxed text-[#64748B]">
                {t.chat.xrayEmptyBody}
              </p>
            </div>
          ) : (
            <>
              {/* 2. Tool Execution */}
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <h3 className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
                    {t.chat.sectionTools} ({inspectedMessage.tool_calls.length})
                  </h3>
                </div>
                {inspectedMessage.tool_calls.length === 0 ? (
                  <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2.5 text-xs text-[#64748B]">
                    {t.chat.noToolsExecuted}
                  </div>
                ) : (
                  <div className="space-y-2">
                    {inspectedMessage.tool_calls.map((tc, idx) => (
                      <XRayToolCard
                        key={`${inspectedMessage.id}-xray-tc-${idx}`}
                        call={tc}
                        argsLabel={t.chat.argsLabel}
                        sanitizedLabel={t.chat.sanitizedPublicMsg}
                      />
                    ))}
                  </div>
                )}
              </div>

              {/* 3. RAG Grounding */}
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <h3 className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
                    {t.chat.sectionRag}
                  </h3>
                  <span className="font-mono text-[10px] text-[#64748B]">
                    {t.chat.thresholdLabel}
                  </span>
                </div>

                {inspectedMessage.insufficient_evidence ? (
                  <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                    <div className="flex items-center gap-1.5 font-semibold text-amber-950">
                      <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
                      <span>{t.chat.insufficientGuardrailTitle}</span>
                    </div>
                    <p className="mt-1.5 text-[11px] leading-relaxed text-amber-900/90">
                      {t.chat.insufficientGuardrailBody}
                    </p>
                  </div>
                ) : inspectedMessage.citations.length > 0 ? (
                  <div className="space-y-2.5">
                    {inspectedMessage.citations.map((cite, idx) => {
                      const key = citationKey(inspectedMessage.id, cite, idx);
                      const isHighlighted = highlightedCitationKey === key;
                      const scorePct = Math.min(
                        100,
                        Math.max(4, Math.round(cite.score * 100))
                      );
                      const thresholdPct = Math.round(RAG_THRESHOLD * 100);
                      const passes = cite.score >= RAG_THRESHOLD;

                      return (
                        <div
                          key={key}
                          ref={(node) => {
                            xrayCitationRefs.current[key] = node;
                          }}
                          className={`rounded-xl border p-3 text-xs transition ${
                            isHighlighted
                              ? "border-[#2563EB] bg-[#EFF6FF]/60 ring-2 ring-[#2563EB]/25"
                              : "border-[#E2E8F0] bg-[#F8FAFC]"
                          }`}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-1.5">
                            <div className="flex items-center gap-1.5 font-mono text-[11px] font-semibold text-[#1E3A8A]">
                              <FileText className="h-3.5 w-3.5 text-[#2563EB]" />
                              <span className="truncate">{cite.filename}</span>
                              <span className="rounded bg-white px-1.5 py-0.5 text-[10px] text-[#2563EB] ring-1 ring-[#BFDBFE]">
                                #{cite.chunk_index}
                              </span>
                            </div>
                            <span
                              className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                                passes
                                  ? "bg-emerald-100 text-emerald-800"
                                  : "bg-amber-100 text-amber-800"
                              }`}
                            >
                              {cite.score.toFixed(3)} ·{" "}
                              {passes
                                ? t.chat.aboveThreshold
                                : t.chat.belowThreshold}
                            </span>
                          </div>

                          {/* Similarity Score Progress Bar vs 0.22 Threshold */}
                          <div className="relative mt-2.5 h-2 w-full rounded-full bg-[#E2E8F0]">
                            <div
                              className={`h-full rounded-full transition-all ${
                                passes ? "bg-[#2563EB]" : "bg-amber-500"
                              }`}
                              style={{ width: `${scorePct}%` }}
                            />
                            <div
                              title={`${t.chat.thresholdLabel}`}
                              className="absolute -top-0.5 bottom-0 w-0.5 rounded-full bg-[#0F172A]"
                              style={{ left: `${thresholdPct}%` }}
                            />
                          </div>
                          <div className="mt-1 flex items-center justify-between font-mono text-[10px] text-[#64748B]">
                            <span>
                              chars {cite.char_start}–{cite.char_end}
                            </span>
                            <span>gate {RAG_THRESHOLD}</span>
                          </div>

                          <p className="mt-2 rounded-lg border border-[#E2E8F0] bg-white p-2 text-[11px] leading-relaxed text-[#334155]">
                            &ldquo;{cite.excerpt}&rdquo;
                          </p>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2.5 text-xs text-[#64748B]">
                    {t.chat.noRagNeeded}
                  </div>
                )}
              </div>

              {/* 4. Guardrails Verdict Grid */}
              <div>
                <h3 className="mb-2 font-mono text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
                  {t.chat.sectionGuardrails}
                </h3>
                <div className="grid grid-cols-1 gap-2">
                  {/* Grounded Verdict */}
                  <div
                    className={`flex items-center justify-between rounded-xl border px-3 py-2 text-xs font-semibold ${
                      inspectedMessage.insufficient_evidence
                        ? "border-amber-200 bg-amber-50 text-amber-800"
                        : inspectedUsedRag
                        ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                        : "border-[#E2E8F0] bg-[#F8FAFC] text-[#475569]"
                    }`}
                  >
                    <span className="inline-flex items-center gap-1.5">
                      {inspectedMessage.insufficient_evidence ? (
                        <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                      ) : (
                        <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981]" />
                      )}
                      {inspectedMessage.insufficient_evidence
                        ? t.chat.guardrailGroundedRefused
                        : inspectedUsedRag
                        ? t.chat.guardrailGroundedPass
                        : t.chat.guardrailGroundedToolOnly}
                    </span>
                    <span className="font-mono text-[10px] uppercase">
                      {inspectedMessage.insufficient_evidence
                        ? "REFUSED"
                        : inspectedUsedRag
                        ? "PASS"
                        : "TOOL"}
                    </span>
                  </div>

                  {/* Error Sanitized Verdict */}
                  <div
                    className={`flex items-center justify-between rounded-xl border px-3 py-2 text-xs font-semibold ${
                      inspectedHasError
                        ? "border-[#BFDBFE] bg-[#EFF6FF] text-[#1D4ED8]"
                        : "border-emerald-200 bg-emerald-50 text-emerald-800"
                    }`}
                  >
                    <span className="inline-flex items-center gap-1.5">
                      <ShieldCheck className="h-3.5 w-3.5 text-[#10B981]" />
                      {inspectedHasError
                        ? t.chat.guardrailErrorSanitizedActive
                        : t.chat.guardrailErrorSanitized}
                    </span>
                    <span className="font-mono text-[10px] uppercase">
                      SAFE
                    </span>
                  </div>

                  {/* Handoff Verdict */}
                  <div
                    className={`flex items-center justify-between rounded-xl border px-3 py-2 text-xs font-semibold ${
                      inspectedMessage.handoff
                        ? "border-indigo-200 bg-indigo-50 text-[#4F46E5]"
                        : "border-[#E2E8F0] bg-[#F8FAFC] text-[#475569]"
                    }`}
                  >
                    <span className="inline-flex items-center gap-1.5">
                      <Headphones className="h-3.5 w-3.5" />
                      {inspectedMessage.handoff
                        ? t.chat.guardrailHandoffTriggered
                        : t.chat.guardrailHandoffNotNeeded}
                    </span>
                    <span className="font-mono text-[10px] uppercase">
                      {inspectedMessage.handoff
                        ? inspectedMessage.handoff.ticket_id
                        : "NONE"}
                    </span>
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
      </aside>
      )}
    </div>
  );
}
