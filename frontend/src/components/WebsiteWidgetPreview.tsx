"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Bot,
  FileText,
  Headphones,
  Loader2,
  MessageCircle,
  Minus,
  Send,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { IndustryId, MessageRecord } from "@/types/api";

interface WebsiteWidgetPreviewProps {
  enabled: boolean;
  industry: IndustryId;
  activeSessionId: string | null;
  syncVersion: number;
  onSessionChange: (sessionId: string) => void;
  onDataChanged: () => void;
  onDisable: () => void;
}

export function WebsiteWidgetPreview({
  enabled,
  industry,
  activeSessionId,
  syncVersion,
  onSessionChange,
  onDataChanged,
  onDisable,
}: WebsiteWidgetPreviewProps) {
  const { t } = useI18n();
  const [expanded, setExpanded] = useState(true);
  const [messages, setMessages] = useState<MessageRecord[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [streamingMessageId, setStreamingMessageId] = useState<string | null>(
    null
  );
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);
  const tempIdCounterRef = useRef(0);

  const loadMessages = useCallback(async (sid: string | null) => {
    if (!sid) {
      setMessages([]);
      return;
    }
    try {
      const detail = await api.getSessionDetail(sid);
      setMessages(detail.messages);
    } catch {
      // Keep current messages if fetch fails transiently.
    }
  }, []);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;

    const sync = async () => {
      if (!activeSessionId) {
        if (!cancelled) setMessages([]);
        return;
      }
      try {
        const detail = await api.getSessionDetail(activeSessionId);
        if (!cancelled) {
          setMessages(detail.messages);
        }
      } catch {
        // Ignore transient sync failures.
      }
    };

    void sync();
    return () => {
      cancelled = true;
    };
  }, [enabled, activeSessionId, syncVersion]);

  useEffect(() => {
    if (enabled && expanded) {
      endRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [enabled, expanded, messages, sending]);

  if (!enabled) {
    return null;
  }

  const quickChips = t.chat.sampleChipsByIndustry[industry].slice(0, 2);

  const handleSend = async (customText?: string) => {
    const text = (customText ?? input).trim();
    if (!text || sending) return;

    setError(null);
    setSending(true);
    if (!customText) setInput("");

    const nowIso = new Date().toISOString();
    tempIdCounterRef.current += 1;
    const seq = tempIdCounterRef.current;
    const tempUserId = `temp-widget-user-${seq}`;
    const tempAssistantId = `temp-widget-assistant-${seq}`;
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
      await loadMessages(resp.session_id);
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

  return (
    <div className="fixed bottom-5 right-5 z-40 flex flex-col items-end gap-3">
      {expanded && (
        <div
          role="dialog"
          aria-label="Website chat widget preview"
          className="flex h-[460px] w-[356px] max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-[0_18px_45px_rgba(15,23,42,0.16)]"
        >
          {/* Compact Branded Widget Header */}
          <div className="flex items-center justify-between gap-2 bg-slate-900 px-4 py-3 text-white">
            <div className="flex min-w-0 items-center gap-2.5">
              <div className="relative flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white">
                <Bot className="h-4 w-4" />
                <span className="absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full border-2 border-slate-900 bg-emerald-400" />
              </div>
              <div className="min-w-0">
                <div className="flex items-center gap-1.5">
                  <span className="truncate text-xs font-semibold">
                    {t.header.brandTitle}
                  </span>
                  <span className="rounded bg-white/15 px-1.5 py-0.5 text-[9px] font-medium uppercase tracking-wide text-slate-200">
                    {t.widget.previewTag}
                  </span>
                </div>
                <div className="flex items-center gap-1.5 text-[10px] text-slate-300">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                  <span>
                    {t.widget.onlineLabel} · {t.header.industries[industry]}
                  </span>
                </div>
              </div>
            </div>

            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => setExpanded(false)}
                aria-label={t.widget.minimizeAria}
                className="rounded-lg p-1 text-slate-300 transition hover:bg-white/10 hover:text-white"
              >
                <Minus className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={onDisable}
                aria-label={t.widget.closePreviewAria}
                className="rounded-lg p-1 text-slate-300 transition hover:bg-white/10 hover:text-white"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          {/* Widget Conversation Body */}
          <div className="thin-scrollbar flex-1 space-y-3 overflow-y-auto bg-slate-50/60 px-3.5 py-3.5">
            {messages.length === 0 ? (
              <div className="space-y-2.5">
                <div className="max-w-[88%] rounded-2xl rounded-tl-sm border border-slate-200 bg-white px-3.5 py-2.5 text-xs leading-relaxed text-slate-700 shadow-sm">
                  {t.widget.greeting}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {quickChips.map((chip) => (
                    <button
                      key={chip.id}
                      type="button"
                      disabled={sending}
                      onClick={() => void handleSend(chip.prompt)}
                      className="rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-600 transition hover:border-blue-300 hover:text-blue-700 disabled:opacity-50"
                    >
                      {chip.label}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((msg) => {
                const isUser = msg.role === "user";
                const isHuman = msg.role === "human_agent";
                return (
                  <div
                    key={msg.id}
                    className={`flex ${isUser ? "justify-end" : "justify-start"}`}
                  >
                    <div
                      className={`max-w-[86%] rounded-2xl px-3 py-2 text-xs leading-relaxed ${
                        isUser
                          ? "rounded-tr-sm bg-blue-600 text-white"
                          : isHuman
                          ? "rounded-tl-sm border border-emerald-200 bg-emerald-50 text-slate-800"
                          : "rounded-tl-sm border border-slate-200 bg-white text-slate-800 shadow-sm"
                      }`}
                    >
                      {isHuman && (
                        <div className="mb-1 inline-flex items-center gap-1 text-[10px] font-semibold text-emerald-800">
                          <Headphones className="h-3 w-3" />
                          <span>{t.chat.humanAgentLabel}</span>
                        </div>
                      )}
                      <div className="whitespace-pre-wrap">
                        {streamingMessageId === msg.id && !msg.content ? (
                          <span className="inline-flex items-center gap-1.5 text-[11px] text-slate-500">
                            <Loader2 className="h-3 w-3 animate-spin text-blue-600" />
                            <span>{t.chat.agentThinking}</span>
                          </span>
                        ) : (
                          <>
                            {msg.content}
                            {streamingMessageId === msg.id && (
                              <span
                                aria-hidden="true"
                                className="ml-0.5 inline-block h-3 w-1 animate-pulse rounded-[1px] bg-blue-500/70 align-middle"
                              />
                            )}
                          </>
                        )}
                      </div>
                      {msg.citations.length > 0 && (
                        <div className="mt-1.5 flex flex-wrap gap-1">
                          {msg.citations.slice(0, 2).map((c, idx) => (
                            <span
                              key={`${msg.id}-wc-${idx}`}
                              className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[9px] text-slate-600"
                            >
                              <FileText className="h-2.5 w-2.5 text-blue-600" />
                              {c.filename} #{c.chunk_index}
                            </span>
                          ))}
                        </div>
                      )}
                      {msg.handoff && (
                        <div className="mt-1.5 inline-flex items-center gap-1 rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 font-mono text-[10px] font-medium text-amber-900">
                          <Headphones className="h-3 w-3 text-amber-700" />
                          {msg.handoff.ticket_id}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })
            )}

            {sending && !streamingMessageId && (
              <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
                <Loader2 className="h-3 w-3 animate-spin text-blue-600" />
                <span>{t.chat.agentThinking}</span>
              </div>
            )}
            <div ref={endRef} />
          </div>

          {error && (
            <div className="border-t border-red-100 bg-red-50 px-3 py-1.5 text-[11px] text-red-700">
              {error}
            </div>
          )}

          {/* Widget Composer */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void handleSend();
            }}
            className="flex items-center gap-1.5 border-t border-slate-200 bg-white px-3 py-2.5"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={t.widget.inputPlaceholder}
              disabled={sending}
              className="flex-1 rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-1.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:bg-white focus:outline-none disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              aria-label={t.chat.sendBtn}
              className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white transition hover:bg-blue-700 disabled:opacity-50"
            >
              {sending ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Send className="h-3.5 w-3.5" />
              )}
            </button>
          </form>

          <div className="border-t border-slate-100 bg-slate-50 px-3 py-1.5 text-center text-[10px] text-slate-400">
            {t.widget.footerNote}
          </div>
        </div>
      )}

      {/* Floating Bottom-Right Website Launcher Bubble */}
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        aria-label={t.widget.launcherAria}
        aria-expanded={expanded}
        className="group inline-flex items-center gap-2 rounded-full bg-blue-600 px-4 py-3 text-xs font-semibold text-white shadow-[0_10px_25px_rgba(37,99,235,0.35)] transition hover:bg-blue-700"
      >
        <span className="relative flex items-center justify-center">
          {expanded ? (
            <X className="h-4 w-4" />
          ) : (
            <MessageCircle className="h-4 w-4" />
          )}
          {!expanded && (
            <span className="absolute -right-1 -top-1 h-2 w-2 rounded-full bg-emerald-400 ring-2 ring-blue-600" />
          )}
        </span>
        {!expanded && <span>{t.widget.openWidgetLabel}</span>}
      </button>
    </div>
  );
}
