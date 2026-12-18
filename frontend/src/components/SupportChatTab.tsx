"use client";

import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Compass,
  Cpu,
  FileText,
  Headphones,
  History,
  Loader2,
  Lock,
  MessageSquarePlus,
  Package,
  Radar,
  Send,
  ShieldCheck,
  ThumbsDown,
  ThumbsUp,
  User,
  Wrench,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type {
  Citation,
  HandoffTicket,
  IndustryId,
  MessageRecord,
  SessionFeedbackRecord,
  SessionSummary,
  ToolCallRecord,
} from "@/types/api";

interface SupportChatTabProps {
  xrayEnabled: boolean;
  industry: IndustryId;
  activeSessionId: string | null;
  syncVersion: number;
  onSessionChange: (sessionId: string | null) => void;
  onOpenInbox: () => void;
  onEnableXray: () => void;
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
              <strong key={tokIdx} className="font-semibold text-slate-900">
                {tok.slice(2, -2)}
              </strong>
            );
          }
          if (tok.startsWith("`") && tok.endsWith("`") && tok.length > 2) {
            return (
              <code
                key={tokIdx}
                className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[12px] text-slate-800"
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
    <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-medium text-amber-950">
          <Headphones className="h-3.5 w-3.5 text-amber-700" />
          <span>{titleLabel}</span>
        </div>
        <div className="flex items-center gap-1.5 font-mono text-[10px]">
          <span className="rounded bg-white px-2 py-0.5 font-semibold text-amber-900 ring-1 ring-amber-200">
            {ticket.ticket_id}
          </span>
          <span className="rounded bg-emerald-100 px-1.5 py-0.5 font-semibold uppercase text-emerald-800">
            {ticket.status}
          </span>
        </div>
      </div>
      <div className="mt-1.5 space-y-0.5 text-[11px] leading-relaxed text-slate-700">
        <div>
          <span className="font-medium text-slate-900">{reasonLabel}: </span>
          {ticket.reason}
        </div>
        <div>
          <span className="font-medium text-slate-900">{summaryLabel}: </span>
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
    <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-2.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-mono text-[11px] font-semibold text-slate-900">
          <Wrench className="h-3.5 w-3.5 text-blue-600" />
          <span>{call.tool_name}</span>
        </div>
        <div className="flex items-center gap-1.5">
          <span
            className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase ${statusStyles[call.status]}`}
          >
            {call.error_code || call.status}
          </span>
          <span className="font-mono text-[10px] text-slate-500">
            {call.latency_ms.toFixed(1)}ms
          </span>
        </div>
      </div>
      <div className="mt-1.5 overflow-x-auto rounded border border-slate-200 bg-white px-2 py-1 font-mono text-[10px] text-slate-600">
        <span className="text-slate-400">{argsLabel}: </span>
        {JSON.stringify(call.arguments)}
      </div>
      <div className="mt-1.5 text-[11px] text-slate-700">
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
  xrayEnabled,
  industry,
  activeSessionId,
  syncVersion,
  onSessionChange,
  onOpenInbox,
  onEnableXray,
  onDataChanged,
}: SupportChatTabProps) {
  const { t } = useI18n();
  const sampleChips = t.chat.sampleChipsByIndustry[industry];

  const [messages, setMessages] = useState<MessageRecord[]>([]);
  const [activeOrderId, setActiveOrderId] = useState<string | null>(null);
  const [principalId, setPrincipalId] = useState<string | null>(null);
  const [guidedFlowOverride, setGuidedFlowOverride] = useState<boolean | null>(
    null
  );

  // Recent Conversations dropdown state
  const [historyOpen, setHistoryOpen] = useState(false);
  const [recentSessions, setRecentSessions] = useState<SessionSummary[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const historyPopoverRef = useRef<HTMLDivElement | null>(null);

  // Per-message CSAT ratings & transient thank-you indicator
  const [messageRatings, setMessageRatings] = useState<
    Record<string, "up" | "down">
  >({});
  const [submittingRatingId, setSubmittingRatingId] = useState<string | null>(
    null
  );
  const [thankedMessageIds, setThankedMessageIds] = useState<
    Record<string, boolean>
  >({});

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
  const [streamingMessageId, setStreamingMessageId] = useState<string | null>(
    null
  );
  const [error, setError] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const xrayCitationRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const tempIdCounterRef = useRef(0);

  const mapFeedbackList = useCallback(
    (items?: SessionFeedbackRecord[]): Record<string, "up" | "down"> => {
      const next: Record<string, "up" | "down"> = {};
      if (!items) return next;
      for (const fb of items) {
        if (fb.message_id) {
          next[fb.message_id] = fb.rating;
        }
      }
      return next;
    },
    []
  );

  const loadSessionDetail = useCallback(
    async (sid: string) => {
      try {
        const detail = await api.getSessionDetail(sid);
        setMessages(detail.messages);
        setActiveOrderId(detail.session.active_order_id);
        setPrincipalId(api.getCurrentPrincipalId());
        setMessageRatings(mapFeedbackList(detail.feedback));

        const latestAssistant = [...detail.messages]
          .reverse()
          .find((m) => m.role === "assistant");
        setSelectedAssistantId(latestAssistant?.id ?? null);
        setHighlightedCitationKey(null);
        setExpandedChatCitationKey(null);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load session");
      }
    },
    [mapFeedbackList]
  );

  const fetchRecentSessions = useCallback(async () => {
    setLoadingHistory(true);
    try {
      const res = await api.listSessions();
      setRecentSessions(res.sessions);
    } catch {
      // Keep existing list on transient error.
    } finally {
      setLoadingHistory(false);
    }
  }, []);

  useEffect(() => {
    if (!historyOpen) return;
    const onPointerDown = (event: MouseEvent) => {
      if (
        historyPopoverRef.current &&
        !historyPopoverRef.current.contains(event.target as Node)
      ) {
        setHistoryOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setHistoryOpen(false);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [historyOpen]);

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
        if (activeSessionId) {
          const detail = await api.getSessionDetail(activeSessionId);
          if (cancelled) return;
          setPrincipalId(api.getCurrentPrincipalId());
          setMessages(detail.messages);
          setActiveOrderId(detail.session.active_order_id);
          setMessageRatings(mapFeedbackList(detail.feedback));
          const latestAssistant = [...detail.messages]
            .reverse()
            .find((m) => m.role === "assistant");
          setSelectedAssistantId(latestAssistant?.id ?? null);
          return;
        }
        const res = await api.listSessions();
        if (cancelled) return;
        setPrincipalId(api.getCurrentPrincipalId());
        setRecentSessions(res.sessions);
        const target = res.sessions[0]?.session_id || null;
        if (target) {
          onSessionChange(target);
          const detail = await api.getSessionDetail(target);
          if (cancelled) return;
          setMessages(detail.messages);
          setActiveOrderId(detail.session.active_order_id);
          setMessageRatings(mapFeedbackList(detail.feedback));
          const latestAssistant = [...detail.messages]
            .reverse()
            .find((m) => m.role === "assistant");
          setSelectedAssistantId(latestAssistant?.id ?? null);
        } else {
          setMessages([]);
          setActiveOrderId(null);
          setMessageRatings({});
          setSelectedAssistantId(null);
        }
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : "Failed to load sessions"
          );
        }
      }
    };

    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, [activeSessionId, syncVersion, onSessionChange, mapFeedbackList]);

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

  const handleNewChat = async () => {
    if (sending) return;
    setError(null);
    setHistoryOpen(false);
    try {
      const created = await api.createSession();
      onSessionChange(created.session_id);
      setMessages([]);
      setActiveOrderId(null);
      setMessageRatings({});
      setThankedMessageIds({});
      setSelectedAssistantId(null);
      setHighlightedCitationKey(null);
      setExpandedChatCitationKey(null);
      setGuidedFlowOverride(null);
      void fetchRecentSessions();
      onDataChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create session");
    }
  };

  const handleToggleHistory = () => {
    const next = !historyOpen;
    setHistoryOpen(next);
    if (next) {
      void fetchRecentSessions();
    }
  };

  const handleSelectHistorySession = (sid: string) => {
    setHistoryOpen(false);
    setThankedMessageIds({});
    setError(null);
    if (sid === activeSessionId) {
      void loadSessionDetail(sid);
      return;
    }
    onSessionChange(sid);
  };

  const handleRateMessage = async (
    msg: MessageRecord,
    rating: "up" | "down"
  ) => {
    const sid =
      msg.session_id && msg.session_id !== "pending"
        ? msg.session_id
        : activeSessionId;
    if (!sid || submittingRatingId === msg.id || msg.id.startsWith("temp-")) {
      return;
    }
    setSubmittingRatingId(msg.id);
    try {
      await api.submitSessionFeedback(sid, rating, { messageId: msg.id });
      setMessageRatings((prev) => ({ ...prev, [msg.id]: rating }));
      setThankedMessageIds((prev) => ({ ...prev, [msg.id]: true }));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to submit feedback"
      );
    } finally {
      setSubmittingRatingId(null);
    }
  };

  const handleSend = async (customText?: string) => {
    const text = (customText ?? input).trim();
    if (!text || sending) return;

    setError(null);
    setSending(true);
    if (!customText) setInput("");

    const nowIso = new Date().toISOString();
    tempIdCounterRef.current += 1;
    const seq = tempIdCounterRef.current;
    const tempUserId = `temp-user-${seq}`;
    const tempAssistantId = `temp-assistant-${seq}`;
    const optimisticSessionId = activeSessionId ?? "pending";

    const optimisticUser: MessageRecord = {
      id: tempUserId,
      session_id: optimisticSessionId,
      role: "user",
      content: text,
      citations: [],
      tool_calls: [],
      insufficient_evidence: false,
      handoff: null,
      request_id: null,
      created_at: nowIso,
    };

    const optimisticAssistant: MessageRecord = {
      id: tempAssistantId,
      session_id: optimisticSessionId,
      role: "assistant",
      content: "",
      citations: [],
      tool_calls: [],
      insufficient_evidence: false,
      handoff: null,
      request_id: null,
      created_at: nowIso,
    };

    setMessages((prev) => [...prev, optimisticUser, optimisticAssistant]);
    setStreamingMessageId(tempAssistantId);
    setSelectedAssistantId(tempAssistantId);

    try {
      const resp = await api.sendChatStream(text, activeSessionId, industry, {
        onDelta: (chunk) => {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === tempAssistantId
                ? { ...m, content: m.content + chunk }
                : m
            )
          );
        },
        onDone: (finalResp) => {
          const resolvedHandoff =
            finalResp.handoff ?? finalResp.handoff_ticket ?? null;
          setMessages((prev) =>
            prev.map((m) =>
              m.id === tempAssistantId
                ? {
                    ...m,
                    session_id: finalResp.session_id,
                    content: finalResp.reply,
                    citations: finalResp.citations,
                    tool_calls: finalResp.tool_calls,
                    insufficient_evidence: finalResp.insufficient_evidence,
                    escalation_suggested: Boolean(finalResp.escalation_suggested),
                    handoff: resolvedHandoff,
                    request_id: finalResp.request_id,
                    provider_used:
                      finalResp.provider_used ??
                      finalResp.xray_trace?.provider_used ??
                      null,
                    fallback_from:
                      finalResp.fallback_from ??
                      finalResp.xray_trace?.fallback_from ??
                      null,
                    fallback_reason:
                      finalResp.fallback_reason ??
                      finalResp.xray_trace?.fallback_reason ??
                      null,
                    xray_trace: finalResp.xray_trace ?? null,
                  }
                : m
            )
          );
        },
      });
      onSessionChange(resp.session_id);
      setPrincipalId(api.getCurrentPrincipalId());
      await loadSessionDetail(resp.session_id);
      onDataChanged();
    } catch (err) {
      setMessages((prev) =>
        prev.filter((m) => m.id !== tempAssistantId || m.content.length > 0)
      );
      setError(err instanceof Error ? err.message : "Failed to send message");
    } finally {
      setStreamingMessageId(null);
      setSending(false);
    }
  };

  const showGuidedFlow = guidedFlowOverride ?? messages.length === 0;
  const step1Done = useMemo(
    () => messages.some((m) => Boolean(m.handoff)),
    [messages]
  );
  const step2Done = useMemo(
    () => messages.some((m) => m.role === "human_agent"),
    [messages]
  );
  const step3Done = xrayEnabled;

  const handleRunGuidedStep1 = () => {
    setGuidedFlowOverride(true);
    void handleSend(t.chat.guidedFlowPromptByIndustry[industry]);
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

    if (xrayEnabled) {
      window.setTimeout(() => {
        const el = xrayCitationRefs.current[key];
        if (el) {
          el.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }
      }, 60);
    }
  };

  const inspectedHasError = useMemo(() => {
    if (!inspectedMessage) return false;
    return inspectedMessage.tool_calls.some(
      (tc) =>
        tc.status === "error" ||
        tc.status === "timeout" ||
        Boolean(tc.error_code)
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
      className={
        xrayEnabled
          ? "grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_380px]"
          : "mx-auto w-full max-w-3xl"
      }
    >
      {/* Centered, airy chat frame */}
      <section className="flex h-[calc(100vh-116px)] min-h-[560px] flex-col overflow-hidden rounded-2xl border border-slate-200/90 bg-white shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
        {/* Minimal Chat Header */}
        <div className="flex items-center justify-between gap-3 border-b border-slate-100 px-5 py-3">
          <div className="flex min-w-0 items-center gap-2">
            <span className="text-sm font-semibold text-slate-900">
              {t.header.brandTitle}
            </span>
            <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
              {t.header.industries[industry]}
            </span>
            {activeOrderId && (
              <span className="inline-flex items-center gap-1 rounded-md bg-blue-50 px-2 py-0.5 font-mono text-[11px] font-medium text-blue-700">
                <Package className="h-3 w-3" />
                {t.chat.activeRefPrefix}: {activeOrderId}
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            {/* Compact Recent Conversations Popover */}
            <div ref={historyPopoverRef} className="relative">
              <button
                type="button"
                onClick={handleToggleHistory}
                aria-expanded={historyOpen}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                  historyOpen
                    ? "border-blue-200 bg-blue-50 text-blue-700"
                    : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                }`}
              >
                <History className="h-3.5 w-3.5" />
                <span>{t.chat.historyBtn}</span>
              </button>

              {historyOpen && (
                <div
                  role="dialog"
                  aria-label={t.chat.historyTitle}
                  className="absolute right-0 top-full z-30 mt-2 w-72 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-[0_12px_32px_rgba(15,23,42,0.12)]"
                >
                  <div className="flex items-center justify-between border-b border-slate-100 px-3 py-2">
                    <span className="text-[11px] font-semibold text-slate-800">
                      {t.chat.historyTitle}
                    </span>
                    <button
                      type="button"
                      onClick={() => setHistoryOpen(false)}
                      className="rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>

                  <div className="thin-scrollbar max-h-64 divide-y divide-slate-100 overflow-y-auto">
                    {loadingHistory && recentSessions.length === 0 ? (
                      <div className="flex items-center justify-center py-6 text-slate-400">
                        <Loader2 className="h-4 w-4 animate-spin" />
                      </div>
                    ) : recentSessions.length === 0 ? (
                      <div className="px-3 py-6 text-center text-xs text-slate-500">
                        {t.chat.historyEmpty}
                      </div>
                    ) : (
                      recentSessions.map((sess) => {
                        const isCurrent = sess.session_id === activeSessionId;
                        return (
                          <button
                            key={sess.session_id}
                            type="button"
                            onClick={() =>
                              handleSelectHistorySession(sess.session_id)
                            }
                            className={`flex w-full items-start justify-between gap-2 px-3 py-2.5 text-left transition ${
                              isCurrent ? "bg-blue-50/70" : "hover:bg-slate-50"
                            }`}
                          >
                            <div className="min-w-0 flex-1">
                              <div className="truncate text-xs font-medium text-slate-900">
                                {sess.title}
                              </div>
                              <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[10px] text-slate-500">
                                <span>
                                  {t.chat.historyMessagesCount(
                                    sess.message_count
                                  )}
                                </span>
                                {sess.active_order_id && (
                                  <span className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[9px] text-slate-700">
                                    {sess.active_order_id}
                                  </span>
                                )}
                                {sess.latest_feedback && (
                                  <span className="text-[10px]">
                                    {sess.latest_feedback === "up" ? "👍" : "👎"}
                                  </span>
                                )}
                              </div>
                            </div>
                            {isCurrent && (
                              <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-blue-600" />
                            )}
                          </button>
                        );
                      })
                    )}
                  </div>

                  <div className="border-t border-slate-100 bg-slate-50/70 p-2">
                    <button
                      type="button"
                      disabled={sending}
                      onClick={() => void handleNewChat()}
                      className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition hover:border-blue-300 hover:text-blue-700 disabled:opacity-50"
                    >
                      <MessageSquarePlus className="h-3.5 w-3.5" />
                      <span>{t.chat.historyNewSession}</span>
                    </button>
                  </div>
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={() => setGuidedFlowOverride(!showGuidedFlow)}
              aria-pressed={showGuidedFlow}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                showGuidedFlow
                  ? "border-blue-200 bg-blue-50 text-blue-700"
                  : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-slate-900"
              }`}
            >
              <Compass className="h-3.5 w-3.5" />
              <span>{t.chat.guidedFlowBtn}</span>
            </button>

            <button
              type="button"
              disabled={sending}
              onClick={() => void handleNewChat()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
            >
              <MessageSquarePlus className="h-3.5 w-3.5 text-slate-500" />
              <span>{t.chat.newChatBtn}</span>
            </button>
          </div>
        </div>

        {/* Minimalist Guided 3-Step Flow Strip */}
        {showGuidedFlow && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 bg-slate-50/75 px-5 py-2">
            <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
              <button
                type="button"
                disabled={sending}
                onClick={handleRunGuidedStep1}
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-medium transition disabled:opacity-50 ${
                  step1Done
                    ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                    : "border-slate-200 bg-white text-slate-700 hover:border-blue-300 hover:text-blue-700"
                }`}
              >
                <span
                  className={`inline-flex h-4 w-4 items-center justify-center rounded-full text-[10px] font-semibold ${
                    step1Done
                      ? "bg-emerald-600 text-white"
                      : "bg-slate-100 text-slate-600"
                  }`}
                >
                  {step1Done ? <Check className="h-2.5 w-2.5" /> : "1"}
                </span>
                <span>{t.chat.guidedFlowStep1}</span>
              </button>

              <ArrowRight className="h-3 w-3 shrink-0 text-slate-300" />

              <button
                type="button"
                onClick={onOpenInbox}
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-medium transition ${
                  step2Done
                    ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                    : "border-slate-200 bg-white text-slate-700 hover:border-blue-300 hover:text-blue-700"
                }`}
              >
                <span
                  className={`inline-flex h-4 w-4 items-center justify-center rounded-full text-[10px] font-semibold ${
                    step2Done
                      ? "bg-emerald-600 text-white"
                      : "bg-slate-100 text-slate-600"
                  }`}
                >
                  {step2Done ? <Check className="h-2.5 w-2.5" /> : "2"}
                </span>
                <span>{t.chat.guidedFlowStep2}</span>
              </button>

              <ArrowRight className="h-3 w-3 shrink-0 text-slate-300" />

              <button
                type="button"
                onClick={onEnableXray}
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-medium transition ${
                  step3Done
                    ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                    : "border-slate-200 bg-white text-slate-700 hover:border-blue-300 hover:text-blue-700"
                }`}
              >
                <span
                  className={`inline-flex h-4 w-4 items-center justify-center rounded-full text-[10px] font-semibold ${
                    step3Done
                      ? "bg-emerald-600 text-white"
                      : "bg-slate-100 text-slate-600"
                  }`}
                >
                  {step3Done ? <Check className="h-2.5 w-2.5" /> : "3"}
                </span>
                <span>{t.chat.guidedFlowStep3}</span>
              </button>
            </div>

            <button
              type="button"
              onClick={() => setGuidedFlowOverride(false)}
              aria-label={t.chat.guidedFlowDismiss}
              className="rounded-md p-1 text-slate-400 transition hover:bg-slate-200/60 hover:text-slate-600"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}

        {/* Messages Area */}
        <div className="thin-scrollbar flex-1 space-y-5 overflow-y-auto px-5 py-6">
          {messages.length === 0 ? (
            <div className="flex h-full min-h-[300px] flex-col items-center justify-center text-center">
              <div className="flex h-11 w-11 items-center justify-center rounded-2xl border border-slate-200 bg-slate-50 text-blue-600">
                <Bot className="h-5 w-5" />
              </div>
              <h2 className="mt-3 text-base font-semibold text-slate-900">
                {t.chat.emptyTitle}
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                {t.chat.emptySubtitle}
              </p>
            </div>
          ) : (
            messages.map((msg) => {
              const isUser = msg.role === "user";
              const isHumanAgent = msg.role === "human_agent";
              const isInspected =
                xrayEnabled &&
                !isUser &&
                !isHumanAgent &&
                inspectedMessage?.id === msg.id;

              return (
                <div
                  key={msg.id}
                  className={`flex gap-3 ${
                    isUser ? "justify-end" : "justify-start"
                  }`}
                >
                  {!isUser && (
                    <div
                      className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border ${
                        isHumanAgent
                          ? "border-emerald-200 bg-emerald-600 text-white"
                          : isInspected
                          ? "border-blue-600 bg-blue-600 text-white"
                          : "border-slate-200 bg-slate-50 text-blue-600"
                      }`}
                    >
                      {isHumanAgent ? (
                        <Headphones className="h-3.5 w-3.5" />
                      ) : (
                        <Bot className="h-3.5 w-3.5" />
                      )}
                    </div>
                  )}

                  <div className="max-w-[82%] space-y-2">
                    {isUser ? (
                      <div className="rounded-2xl rounded-tr-sm bg-blue-600 px-4 py-2.5 text-sm leading-relaxed text-white">
                        <div className="whitespace-pre-wrap">{msg.content}</div>
                      </div>
                    ) : isHumanAgent ? (
                      <div className="rounded-2xl rounded-tl-sm border border-emerald-200 bg-emerald-50/70 px-4 py-3 text-left">
                        <div className="mb-1.5 flex items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-900">
                            <Headphones className="h-3.5 w-3.5 text-emerald-700" />
                            {t.chat.humanAgentLabel}
                          </span>
                          <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-medium text-emerald-800">
                            {t.chat.humanAgentApprovedBadge}
                          </span>
                        </div>
                        <div className="text-sm leading-relaxed text-slate-800">
                          {streamingMessageId === msg.id && !msg.content ? (
                            <span className="inline-flex items-center gap-2 text-xs text-slate-500">
                              <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-600" />
                              <span>{t.chat.agentThinking}</span>
                            </span>
                          ) : (
                            <>
                              {renderFormattedText(msg.content)}
                              {streamingMessageId === msg.id && (
                                <span
                                  aria-hidden="true"
                                  className="ml-0.5 inline-block h-3.5 w-1.5 animate-pulse rounded-[1px] bg-blue-500/70 align-middle"
                                />
                              )}
                            </>
                          )}
                        </div>
                        {msg.citations.length > 0 && (
                          <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                            {msg.citations.map((cite, idx) => (
                              <span
                                key={`${msg.id}-hc-${idx}`}
                                className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-white px-2.5 py-0.5 font-mono text-[10px] font-medium text-emerald-800"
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
                        role={xrayEnabled ? "button" : undefined}
                        tabIndex={xrayEnabled ? 0 : undefined}
                        onClick={() => {
                          if (!xrayEnabled) return;
                          setSelectedAssistantId(msg.id);
                          setHighlightedCitationKey(null);
                        }}
                        onKeyDown={(e) => {
                          if (!xrayEnabled) return;
                          if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            setSelectedAssistantId(msg.id);
                            setHighlightedCitationKey(null);
                          }
                        }}
                        className={`rounded-2xl rounded-tl-sm border px-4 py-3 text-left transition ${
                          xrayEnabled ? "cursor-pointer" : ""
                        } ${
                          isInspected
                            ? "border-blue-500 bg-white ring-2 ring-blue-500/15"
                            : "border-slate-200/90 bg-slate-50/50 hover:border-slate-300"
                        }`}
                      >
                        {xrayEnabled && (
                          <div className="mb-2 flex items-center justify-between gap-2 border-b border-slate-100 pb-1.5">
                            <div className="flex flex-wrap items-center gap-1">
                              {msg.tool_calls.map((tc, idx) => (
                                <span
                                  key={`${msg.id}-pill-${idx}`}
                                  className="inline-flex items-center gap-1 rounded bg-white px-1.5 py-0.5 font-mono text-[10px] font-medium text-slate-700 ring-1 ring-slate-200"
                                >
                                  <Wrench className="h-2.5 w-2.5 text-blue-600" />
                                  {tc.tool_name}
                                </span>
                              ))}
                            </div>
                            <span
                              className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-mono text-[10px] font-medium ${
                                isInspected
                                  ? "bg-blue-50 text-blue-700"
                                  : "text-slate-500"
                              }`}
                            >
                              <Radar className="h-2.5 w-2.5" />
                              {isInspected
                                ? t.chat.inspectingBadge
                                : t.chat.clickToInspect}
                            </span>
                          </div>
                        )}

                        <div className="text-sm leading-relaxed text-slate-800">
                          {streamingMessageId === msg.id && !msg.content ? (
                            <span className="inline-flex items-center gap-2 text-xs text-slate-500">
                              <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-600" />
                              <span>{t.chat.agentThinking}</span>
                            </span>
                          ) : (
                            <>
                              {renderFormattedText(msg.content)}
                              {streamingMessageId === msg.id && (
                                <span
                                  aria-hidden="true"
                                  className="ml-0.5 inline-block h-3.5 w-1.5 animate-pulse rounded-[1px] bg-blue-500/70 align-middle"
                                />
                              )}
                            </>
                          )}
                        </div>

                        {msg.insufficient_evidence && (
                          <div className="mt-2.5 inline-flex items-center gap-1.5 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1 text-[11px] font-medium text-amber-800">
                            <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                            <span>{t.chat.insufficientBannerShort}</span>
                          </div>
                        )}

                        {/* Compact Citation Pills */}
                        {msg.citations.length > 0 && (
                          <div
                            className="mt-2.5 space-y-2 pt-1"
                            onClick={(e) => e.stopPropagation()}
                          >
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="text-[11px] font-medium text-slate-400">
                                {t.chat.citationsLabel}:
                              </span>
                              {msg.citations.map((cite, idx) => {
                                const key = citationKey(msg.id, cite, idx);
                                const isExpanded =
                                  expandedChatCitationKey === key;
                                return (
                                  <button
                                    key={key}
                                    type="button"
                                    onClick={() =>
                                      handleCitationChipClick(msg.id, cite, idx)
                                    }
                                    className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-medium transition ${
                                      isExpanded
                                        ? "border-blue-600 bg-blue-600 text-white"
                                        : "border-slate-200 bg-white text-slate-700 hover:border-blue-300 hover:text-blue-700"
                                    }`}
                                  >
                                    <FileText className="h-2.5 w-2.5" />
                                    <span>
                                      {cite.filename} #{cite.chunk_index}
                                    </span>
                                    {isExpanded ? (
                                      <ChevronUp className="h-2.5 w-2.5" />
                                    ) : (
                                      <ChevronDown className="h-2.5 w-2.5" />
                                    )}
                                  </button>
                                );
                              })}
                            </div>

                            {msg.citations.map((cite, idx) => {
                              const key = citationKey(msg.id, cite, idx);
                              if (expandedChatCitationKey !== key) return null;
                              return (
                                <div
                                  key={`${key}-preview`}
                                  className="rounded-xl border border-slate-200 bg-white p-2.5 text-xs"
                                >
                                  <div className="flex items-center justify-between font-mono text-[10px] text-slate-500">
                                    <span className="font-semibold text-slate-700">
                                      {cite.filename} · #{cite.chunk_index}
                                    </span>
                                    <span>score {cite.score.toFixed(2)}</span>
                                  </div>
                                  <p className="mt-1 text-xs leading-relaxed text-slate-600">
                                    &ldquo;{cite.excerpt}&rdquo;
                                  </p>
                                </div>
                              );
                            })}
                          </div>
                        )}

                        {!msg.handoff &&
                          (msg.escalation_suggested ||
                            msg.content.includes("**Inbox**")) &&
                          streamingMessageId !== msg.id && (
                            <div
                              className="mt-2.5"
                              onClick={(e) => e.stopPropagation()}
                            >
                              <button
                                type="button"
                                disabled={sending}
                                onClick={() =>
                                  void handleSend(t.chat.escalateToInboxPrompt)
                                }
                                className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 transition hover:bg-indigo-100 disabled:opacity-50"
                              >
                                <Headphones className="h-3.5 w-3.5" />
                                <span>{t.chat.escalateToInboxCta}</span>
                                <ArrowRight className="h-3 w-3" />
                              </button>
                            </div>
                          )}

                        {msg.handoff && (
                          <div
                            className="mt-2.5"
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

                        {/* Compact CSAT Feedback Bar */}
                        {streamingMessageId !== msg.id &&
                          !msg.id.startsWith("temp-") && (
                            <div
                              className="mt-2.5 flex items-center gap-1.5 border-t border-slate-100/90 pt-2"
                              onClick={(e) => e.stopPropagation()}
                            >
                              <button
                                type="button"
                                aria-label={t.chat.csatHelpfulAria}
                                aria-pressed={messageRatings[msg.id] === "up"}
                                disabled={submittingRatingId === msg.id}
                                onClick={() => void handleRateMessage(msg, "up")}
                                className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] transition disabled:opacity-50 ${
                                  messageRatings[msg.id] === "up"
                                    ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                                    : "border-transparent text-slate-400 hover:border-slate-200 hover:bg-white hover:text-slate-700"
                                }`}
                              >
                                <ThumbsUp className="h-3 w-3" />
                              </button>
                              <button
                                type="button"
                                aria-label={t.chat.csatNotHelpfulAria}
                                aria-pressed={messageRatings[msg.id] === "down"}
                                disabled={submittingRatingId === msg.id}
                                onClick={() =>
                                  void handleRateMessage(msg, "down")
                                }
                                className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] transition disabled:opacity-50 ${
                                  messageRatings[msg.id] === "down"
                                    ? "border-rose-200 bg-rose-50 text-rose-700"
                                    : "border-transparent text-slate-400 hover:border-slate-200 hover:bg-white hover:text-slate-700"
                                }`}
                              >
                                <ThumbsDown className="h-3 w-3" />
                              </button>
                              {thankedMessageIds[msg.id] && (
                                <span className="ml-1 text-[11px] text-emerald-700">
                                  {t.chat.csatThanks}
                                </span>
                              )}
                            </div>
                          )}
                      </div>
                    )}
                  </div>

                  {isUser && (
                    <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-slate-200 bg-slate-100 text-slate-600">
                      <User className="h-3.5 w-3.5" />
                    </div>
                  )}
                </div>
              );
            })
          )}

          {sending && !streamingMessageId && (
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-600" />
              <span>{t.chat.agentThinking}</span>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {error && (
          <div className="mx-5 mb-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}

        {/* Footer: 3 Sample Question Chips + Message Input */}
        <div className="border-t border-slate-100 bg-white px-5 py-3.5">
          <div className="mb-2.5 flex flex-wrap items-center gap-1.5">
            {sampleChips.slice(0, 3).map((chip) => (
              <button
                key={chip.id}
                type="button"
                disabled={sending}
                onClick={() => void handleSend(chip.prompt)}
                className="rounded-full border border-slate-200 bg-slate-50/80 px-3 py-1 text-xs font-medium text-slate-600 transition hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700 disabled:opacity-50"
              >
                {chip.label}
              </button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void handleSend();
            }}
            className="flex items-center gap-2"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={t.chat.inputPlaceholderByIndustry[industry]}
              disabled={sending}
              className="flex-1 rounded-xl border border-slate-200 bg-slate-50/50 px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/15 disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {sending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Send className="h-4 w-4" />
              )}
              <span>{t.chat.sendBtn}</span>
            </button>
          </form>
        </div>
      </section>

      {/* Live Execution Trace Column (Only shown when X-Ray is ON) */}
      {xrayEnabled && (
        <aside className="flex h-[calc(100vh-116px)] min-h-[560px] flex-col overflow-hidden rounded-2xl border border-slate-200/90 bg-white shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
          <div className="flex items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
            <div className="flex items-center gap-2">
              <div className="flex h-7 w-7 items-center justify-center rounded-lg border border-blue-200 bg-blue-50 text-blue-600">
                <Radar className="h-4 w-4" />
              </div>
              <div>
                <h2 className="text-xs font-semibold text-slate-900">
                  {t.chat.xrayTitle}
                </h2>
                <p className="font-mono text-[10px] uppercase tracking-wider text-blue-600">
                  {t.chat.xraySubtitle}
                </p>
              </div>
            </div>
            {inspectedMessage?.request_id && (
              <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[10px] text-slate-600">
                {inspectedMessage.request_id}
              </span>
            )}
          </div>

          <div className="thin-scrollbar flex-1 space-y-4 overflow-y-auto p-4">
            {/* Security & Auth */}
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-3">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-emerald-800">
                  {t.chat.sectionSecurity}
                </span>
                <Lock className="h-3.5 w-3.5 text-emerald-600" />
              </div>
              <div className="mt-2 inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-white px-2.5 py-0.5 text-[11px] font-medium text-emerald-800">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                <span>{t.chat.hmacVerified}</span>
              </div>
              <div className="mt-2 flex items-center justify-between rounded-lg border border-emerald-200/70 bg-white/80 px-2.5 py-1 font-mono text-[11px]">
                <span className="text-slate-500">{t.chat.principalLabel}</span>
                <span className="font-semibold text-slate-900">
                  {truncatePrincipalId(principalId)}
                </span>
              </div>
              <p className="mt-1.5 text-[10px] text-emerald-800/80">
                {t.chat.tokenProtectedNote}
              </p>
            </div>

            {!inspectedMessage ? (
              <div className="rounded-xl border border-dashed border-slate-200 p-6 text-center">
                <Cpu className="mx-auto h-5 w-5 text-slate-400" />
                <div className="mt-2 text-xs font-medium text-slate-900">
                  {t.chat.xrayEmptyTitle}
                </div>
                <p className="mt-1 text-[11px] leading-relaxed text-slate-500">
                  {t.chat.xrayEmptyBody}
                </p>
              </div>
            ) : (
              <>
                {/* AI Provider & Fallback (subtle telemetry) */}
                {(inspectedMessage.provider_used ||
                  inspectedMessage.xray_trace?.provider_used) && (
                  <div
                    className={`rounded-xl border p-3 text-xs ${
                      inspectedMessage.fallback_from ||
                      inspectedMessage.xray_trace?.fallback_from
                        ? "border-amber-200 bg-amber-50/60"
                        : "border-slate-200 bg-slate-50/70"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                        {t.chat.sectionProvider}
                      </span>
                      {(inspectedMessage.fallback_from ||
                        inspectedMessage.xray_trace?.fallback_from) && (
                        <span className="rounded-full border border-amber-200 bg-white px-2 py-0.5 font-mono text-[10px] font-semibold text-amber-800">
                          {t.chat.fallbackBadge}
                        </span>
                      )}
                    </div>
                    <div className="mt-2 flex items-center justify-between rounded-lg border border-slate-200/80 bg-white px-2.5 py-1 font-mono text-[11px]">
                      <span className="text-slate-500">
                        {t.chat.providerUsedLabel}
                      </span>
                      <span className="font-semibold text-slate-900">
                        {inspectedMessage.provider_used ??
                          inspectedMessage.xray_trace?.provider_used}
                      </span>
                    </div>
                    {(inspectedMessage.fallback_from ||
                      inspectedMessage.xray_trace?.fallback_from) && (
                      <div className="mt-1.5 space-y-1 text-[11px] text-amber-900/90">
                        <div className="flex items-center justify-between font-mono text-[10px]">
                          <span className="text-amber-800/80">
                            {t.chat.fallbackFromLabel}
                          </span>
                          <span className="font-semibold text-amber-900">
                            {inspectedMessage.fallback_from ??
                              inspectedMessage.xray_trace?.fallback_from}{" "}
                            →{" "}
                            {inspectedMessage.provider_used ??
                              inspectedMessage.xray_trace?.provider_used}
                          </span>
                        </div>
                        {(inspectedMessage.fallback_reason ||
                          inspectedMessage.xray_trace?.fallback_reason) && (
                          <p className="rounded-md border border-amber-200/70 bg-white/80 px-2 py-1 text-[10px] leading-relaxed text-amber-900">
                            {inspectedMessage.fallback_reason ??
                              inspectedMessage.xray_trace?.fallback_reason}
                          </p>
                        )}
                      </div>
                    )}
                  </div>
                )}

                {/* Tool Execution */}
                <div>
                  <h3 className="mb-2 font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                    {t.chat.sectionTools} ({inspectedMessage.tool_calls.length})
                  </h3>
                  {inspectedMessage.tool_calls.length === 0 ? (
                    <div className="rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs text-slate-500">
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

                {/* RAG Grounding */}
                <div>
                  <div className="mb-2 flex items-center justify-between">
                    <h3 className="font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                      {t.chat.sectionRag}
                    </h3>
                    <span className="font-mono text-[10px] text-slate-400">
                      {t.chat.thresholdLabel}
                    </span>
                  </div>

                  {inspectedMessage.insufficient_evidence ? (
                    <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                      <div className="flex items-center gap-1.5 font-semibold">
                        <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
                        <span>{t.chat.insufficientGuardrailTitle}</span>
                      </div>
                      <p className="mt-1 text-[11px] leading-relaxed text-amber-900/90">
                        {t.chat.insufficientGuardrailBody}
                      </p>
                    </div>
                  ) : inspectedMessage.citations.length > 0 ? (
                    <div className="space-y-2">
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
                                ? "border-blue-500 bg-blue-50/40 ring-2 ring-blue-500/20"
                                : "border-slate-200 bg-slate-50/70"
                            }`}
                          >
                            <div className="flex flex-wrap items-center justify-between gap-1.5">
                              <div className="flex items-center gap-1 font-mono text-[11px] font-semibold text-slate-800">
                                <FileText className="h-3.5 w-3.5 text-blue-600" />
                                <span className="truncate">
                                  {cite.filename} #{cite.chunk_index}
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

                            <div className="relative mt-2 h-1.5 w-full rounded-full bg-slate-200">
                              <div
                                className={`h-full rounded-full ${
                                  passes ? "bg-blue-600" : "bg-amber-500"
                                }`}
                                style={{ width: `${scorePct}%` }}
                              />
                              <div
                                title={t.chat.thresholdLabel}
                                className="absolute -top-0.5 bottom-0 w-0.5 rounded-full bg-slate-900"
                                style={{ left: `${thresholdPct}%` }}
                              />
                            </div>

                            <p className="mt-2 rounded-lg border border-slate-200 bg-white p-2 text-[11px] leading-relaxed text-slate-600">
                              &ldquo;{cite.excerpt}&rdquo;
                            </p>
                          </div>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs text-slate-500">
                      {t.chat.noRagNeeded}
                    </div>
                  )}
                </div>

                {/* Guardrails */}
                <div>
                  <h3 className="mb-2 font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                    {t.chat.sectionGuardrails}
                  </h3>
                  <div className="space-y-1.5">
                    <div
                      className={`flex items-center justify-between rounded-xl border px-3 py-2 text-xs font-medium ${
                        inspectedMessage.insufficient_evidence
                          ? "border-amber-200 bg-amber-50 text-amber-800"
                          : inspectedUsedRag
                          ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                          : "border-slate-200 bg-slate-50 text-slate-600"
                      }`}
                    >
                      <span className="inline-flex items-center gap-1.5">
                        {inspectedMessage.insufficient_evidence ? (
                          <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                        ) : (
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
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

                    <div
                      className={`flex items-center justify-between rounded-xl border px-3 py-2 text-xs font-medium ${
                        inspectedHasError
                          ? "border-blue-200 bg-blue-50 text-blue-800"
                          : "border-emerald-200 bg-emerald-50 text-emerald-800"
                      }`}
                    >
                      <span className="inline-flex items-center gap-1.5">
                        <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                        {inspectedHasError
                          ? t.chat.guardrailErrorSanitizedActive
                          : t.chat.guardrailErrorSanitized}
                      </span>
                      <span className="font-mono text-[10px] uppercase">
                        SAFE
                      </span>
                    </div>

                    <div
                      className={`flex items-center justify-between rounded-xl border px-3 py-2 text-xs font-medium ${
                        inspectedMessage.handoff
                          ? "border-indigo-200 bg-indigo-50 text-indigo-800"
                          : "border-slate-200 bg-slate-50 text-slate-600"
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
