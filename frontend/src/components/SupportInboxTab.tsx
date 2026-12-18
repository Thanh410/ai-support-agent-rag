"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Copy,
  FileText,
  Inbox,
  Loader2,
  RefreshCw,
  Send,
  Webhook,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type {
  HandoffTicket,
  HandoffWebhookResponse,
  MessageRecord,
  WebhookTargetType,
} from "@/types/api";

interface SupportInboxTabProps {
  onPendingCountChange: (pendingCount: number) => void;
  onDataChanged: () => void;
}

type QueueFilter = "all" | "pending" | "resolved";

export function SupportInboxTab({
  onPendingCountChange,
  onDataChanged,
}: SupportInboxTabProps) {
  const { t } = useI18n();

  const [filter, setFilter] = useState<QueueFilter>("all");
  const [tickets, setTickets] = useState<HandoffTicket[]>([]);
  const [pendingCount, setPendingCount] = useState(0);
  const [resolvedCount, setResolvedCount] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draftText, setDraftText] = useState("");
  const [showCitations, setShowCitations] = useState(false);

  const [sessionMessages, setSessionMessages] = useState<MessageRecord[]>([]);
  const [loadingMessages, setLoadingMessages] = useState(false);

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [resolving, setResolving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  // Webhook export panel state
  const [webhookOpen, setWebhookOpen] = useState(false);
  const [webhookTargetType, setWebhookTargetType] =
    useState<WebhookTargetType>("n8n");
  const [webhookUrl, setWebhookUrl] = useState("");
  const [sendingWebhook, setSendingWebhook] = useState(false);
  const [webhookResult, setWebhookResult] =
    useState<HandoffWebhookResponse | null>(null);
  const [webhookError, setWebhookError] = useState<string | null>(null);
  const [copiedPayload, setCopiedPayload] = useState(false);

  const fetchConversation = useCallback(async (sessionId: string | null) => {
    if (!sessionId) {
      setSessionMessages([]);
      return;
    }
    setLoadingMessages(true);
    try {
      const detail = await api.getSessionDetail(sessionId);
      setSessionMessages(detail.messages);
    } catch {
      setSessionMessages([]);
    } finally {
      setLoadingMessages(false);
    }
  }, []);

  const loadQueue = useCallback(
    async (activeFilter: QueueFilter, keepSelectedId?: string | null) => {
      setLoading(true);
      setError(null);
      try {
        const res = await api.listHandoffs(activeFilter);
        setTickets(res.tickets);
        setPendingCount(res.pending_count);
        setResolvedCount(res.resolved_count);
        onPendingCountChange(res.pending_count);

        const nextSelected =
          keepSelectedId &&
          res.tickets.some((tk) => tk.ticket_id === keepSelectedId)
            ? keepSelectedId
            : res.tickets[0]?.ticket_id ?? null;
        setSelectedId(nextSelected);
        const match = res.tickets.find((tk) => tk.ticket_id === nextSelected);
        setDraftText(match?.approved_reply || match?.ai_draft_reply || "");
        setShowCitations(false);
        void fetchConversation(match?.session_id ?? null);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to load handoff queue"
        );
      } finally {
        setLoading(false);
      }
    },
    [fetchConversation, onPendingCountChange]
  );

  useEffect(() => {
    let cancelled = false;

    const initialLoad = async () => {
      try {
        const res = await api.listHandoffs(filter);
        if (cancelled) return;
        setTickets(res.tickets);
        setPendingCount(res.pending_count);
        setResolvedCount(res.resolved_count);
        onPendingCountChange(res.pending_count);

        const first = res.tickets[0] ?? null;
        setSelectedId(first?.ticket_id ?? null);
        setDraftText(first?.approved_reply || first?.ai_draft_reply || "");
        setShowCitations(false);

        if (first?.session_id) {
          setLoadingMessages(true);
          try {
            const detail = await api.getSessionDetail(first.session_id);
            if (!cancelled) {
              setSessionMessages(detail.messages);
            }
          } catch {
            if (!cancelled) {
              setSessionMessages([]);
            }
          } finally {
            if (!cancelled) {
              setLoadingMessages(false);
            }
          }
        } else {
          setSessionMessages([]);
        }
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : "Failed to load handoff queue"
          );
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };

    void initialLoad();
    return () => {
      cancelled = true;
    };
  }, [filter, onPendingCountChange]);

  const selectedTicket = useMemo(
    () => tickets.find((tk) => tk.ticket_id === selectedId) ?? null,
    [tickets, selectedId]
  );

  const handleSelectTicket = (tk: HandoffTicket) => {
    setSelectedId(tk.ticket_id);
    setDraftText(tk.approved_reply || tk.ai_draft_reply || "");
    setShowCitations(false);
    setBanner(null);
    setError(null);
    setWebhookResult(null);
    setWebhookError(null);
    setCopiedPayload(false);
    void fetchConversation(tk.session_id);
  };

  const handleSendWebhook = async () => {
    if (!selectedTicket || sendingWebhook) return;
    setSendingWebhook(true);
    setWebhookError(null);
    setWebhookResult(null);
    setCopiedPayload(false);
    try {
      const res = await api.sendHandoffWebhook(selectedTicket.ticket_id, {
        targetUrl: webhookUrl.trim() || undefined,
        targetType: webhookTargetType,
      });
      setWebhookResult(res);
    } catch (err) {
      setWebhookError(
        err instanceof Error ? err.message : "Failed to dispatch webhook"
      );
    } finally {
      setSendingWebhook(false);
    }
  };

  const handleCopyPayload = async () => {
    if (!webhookResult) return;
    try {
      await navigator.clipboard.writeText(
        JSON.stringify(webhookResult.payload, null, 2)
      );
      setCopiedPayload(true);
      window.setTimeout(() => setCopiedPayload(false), 1800);
    } catch {
      // Ignore clipboard write errors in restricted contexts.
    }
  };

  const handleFilterChange = (nextFilter: QueueFilter) => {
    if (nextFilter === filter) return;
    setLoading(true);
    setBanner(null);
    setError(null);
    setFilter(nextFilter);
  };

  const handleApproveAndSend = async () => {
    if (!selectedTicket || !draftText.trim() || submitting) return;
    setSubmitting(true);
    setError(null);
    setBanner(null);
    try {
      await api.approveHandoff(selectedTicket.ticket_id, draftText.trim());
      setBanner(t.inbox.approvedBanner);
      await loadQueue(filter);
      onDataChanged();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to approve handoff reply"
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleResolve = async () => {
    if (!selectedTicket || resolving) return;
    setResolving(true);
    setError(null);
    setBanner(null);
    try {
      await api.resolveHandoff(selectedTicket.ticket_id);
      setBanner(t.inbox.resolvedBanner);
      await loadQueue(filter);
      onDataChanged();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to resolve ticket"
      );
    } finally {
      setResolving(false);
    }
  };

  const isResolvedTicket = selectedTicket?.status === "resolved";
  const draftCitations = selectedTicket?.draft_citations ?? [];

  return (
    <div className="mx-auto grid max-w-6xl grid-cols-1 gap-4 lg:grid-cols-12">
      {/* Left Column: Concise Ticket List */}
      <aside className="flex h-[calc(100vh-116px)] min-h-[540px] flex-col overflow-hidden rounded-2xl border border-slate-200/90 bg-white shadow-[0_1px_3px_rgba(15,23,42,0.04)] lg:col-span-4">
        <div className="border-b border-slate-100 p-3.5">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-900">
              {t.inbox.title}
            </h2>
            <button
              type="button"
              onClick={() => void loadQueue(filter, selectedId)}
              aria-label="Refresh tickets"
              className="rounded-lg border border-slate-200 p-1.5 text-slate-500 transition hover:bg-slate-50 hover:text-slate-800"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`}
              />
            </button>
          </div>

          <div className="mt-2.5 grid grid-cols-3 gap-1 rounded-lg bg-slate-100 p-0.5">
            <button
              type="button"
              onClick={() => handleFilterChange("all")}
              className={`rounded-md px-2 py-1 text-[11px] font-medium transition ${
                filter === "all"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              {t.inbox.allFilter(pendingCount + resolvedCount)}
            </button>
            <button
              type="button"
              onClick={() => handleFilterChange("pending")}
              className={`rounded-md px-2 py-1 text-[11px] font-medium transition ${
                filter === "pending"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              {t.inbox.pendingFilter(pendingCount)}
            </button>
            <button
              type="button"
              onClick={() => handleFilterChange("resolved")}
              className={`rounded-md px-2 py-1 text-[11px] font-medium transition ${
                filter === "resolved"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              {t.inbox.resolvedFilter(resolvedCount)}
            </button>
          </div>
        </div>

        <div className="thin-scrollbar flex-1 divide-y divide-slate-100 overflow-y-auto">
          {loading && tickets.length === 0 ? (
            <div className="flex items-center justify-center gap-2 py-12 text-xs text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
            </div>
          ) : tickets.length === 0 ? (
            <div className="px-4 py-12 text-center text-xs text-slate-500">
              {filter === "all"
                ? t.inbox.emptyAll
                : filter === "pending"
                ? t.inbox.emptyPending
                : t.inbox.emptyResolved}
            </div>
          ) : (
            tickets.map((tk) => {
              const active = tk.ticket_id === selectedId;
              const resolved = tk.status === "resolved";
              return (
                <button
                  key={tk.ticket_id}
                  type="button"
                  onClick={() => handleSelectTicket(tk)}
                  className={`w-full px-4 py-3 text-left transition ${
                    active ? "bg-blue-50/70" : "hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold text-slate-900">
                      {tk.ticket_id}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                        resolved
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-amber-50 text-amber-700"
                      }`}
                    >
                      {resolved ? t.inbox.statusResolved : t.inbox.statusPending}
                    </span>
                  </div>
                  <p className="mt-1 truncate text-xs text-slate-600">
                    {tk.reason || tk.summary}
                  </p>
                </button>
              );
            })
          )}
        </div>
      </aside>

      {/* Right Column: Conversation + Editable AI Draft Reply + 2 Primary Buttons */}
      <section className="flex h-[calc(100vh-116px)] min-h-[540px] flex-col overflow-hidden rounded-2xl border border-slate-200/90 bg-white shadow-[0_1px_3px_rgba(15,23,42,0.04)] lg:col-span-8">
        {!selectedTicket ? (
          <div className="flex flex-1 flex-col items-center justify-center p-8 text-center text-xs text-slate-500">
            <Inbox className="mb-2 h-6 w-6 text-slate-400" />
            <p>{t.inbox.selectTicketHint}</p>
          </div>
        ) : (
          <>
            {/* Compact Ticket Header */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3">
              <div className="flex items-center gap-2">
                <span className="font-mono text-sm font-semibold text-slate-900">
                  {selectedTicket.ticket_id}
                </span>
                <span
                  className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                    isResolvedTicket
                      ? "bg-emerald-50 text-emerald-700"
                      : "bg-amber-50 text-amber-700"
                  }`}
                >
                  {isResolvedTicket
                    ? t.inbox.statusResolved
                    : t.inbox.statusPending}
                </span>
                {selectedTicket.order_ref && (
                  <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-700">
                    {selectedTicket.order_ref}
                  </span>
                )}
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setWebhookOpen((prev) => !prev);
                    setWebhookError(null);
                  }}
                  aria-expanded={webhookOpen}
                  className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                    webhookOpen
                      ? "border-blue-200 bg-blue-50 text-blue-700"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  <Webhook className="h-3.5 w-3.5" />
                  <span>{t.inbox.webhookBtn}</span>
                </button>
                <span className="hidden font-mono text-[11px] text-slate-400 sm:inline">
                  {selectedTicket.session_id}
                </span>
              </div>
            </div>

            {/* Compact Collapsible Webhook Export Panel */}
            {webhookOpen && (
              <div className="border-b border-slate-200/80 bg-slate-50/75 px-5 py-3.5 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 font-semibold text-slate-900">
                    <Webhook className="h-3.5 w-3.5 text-blue-600" />
                    <span>{t.inbox.webhookTitle}</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setWebhookOpen(false)}
                    className="rounded p-0.5 text-slate-400 hover:bg-slate-200/60 hover:text-slate-600"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
                <p className="mt-1 text-[11px] text-slate-500">
                  {t.inbox.webhookSandboxHint}
                </p>

                <div className="mt-2.5 flex flex-wrap items-center gap-2">
                  <select
                    value={webhookTargetType}
                    onChange={(e) =>
                      setWebhookTargetType(e.target.value as WebhookTargetType)
                    }
                    aria-label={t.inbox.webhookTargetLabel}
                    className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 focus:border-blue-500 focus:outline-none"
                  >
                    <option value="n8n">n8n</option>
                    <option value="crm">CRM</option>
                    <option value="slack">Slack</option>
                    <option value="custom">Custom</option>
                  </select>

                  <input
                    type="url"
                    value={webhookUrl}
                    onChange={(e) => setWebhookUrl(e.target.value)}
                    placeholder={t.inbox.webhookUrlPlaceholder}
                    disabled={sendingWebhook}
                    className="min-w-[200px] flex-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none"
                  />

                  <button
                    type="button"
                    disabled={sendingWebhook}
                    onClick={() => void handleSendWebhook()}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-slate-800 disabled:opacity-50"
                  >
                    {sendingWebhook ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Send className="h-3.5 w-3.5" />
                    )}
                    <span>
                      {sendingWebhook
                        ? t.inbox.webhookSendingBtn
                        : t.inbox.webhookSendBtn}
                    </span>
                  </button>
                </div>

                {webhookError && (
                  <div className="mt-2.5 flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[11px] text-red-700">
                    <AlertCircle className="h-3.5 w-3.5 shrink-0 text-red-600" />
                    <span>{webhookError}</span>
                  </div>
                )}

                {webhookResult && (
                  <div className="mt-3 rounded-xl border border-slate-200 bg-white p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span
                          className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold ${
                            webhookResult.delivered
                              ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                              : "bg-amber-50 text-amber-800 ring-1 ring-amber-200"
                          }`}
                        >
                          {webhookResult.mode === "sandbox"
                            ? t.inbox.webhookSandboxBadge
                            : t.inbox.webhookLiveBadge}
                          {webhookResult.status_code
                            ? ` · HTTP ${webhookResult.status_code}`
                            : ""}
                        </span>
                        <span className="text-[11px] text-slate-600">
                          {webhookResult.message}
                        </span>
                      </div>

                      <button
                        type="button"
                        onClick={() => void handleCopyPayload()}
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-medium text-slate-600 transition hover:bg-slate-100"
                      >
                        {copiedPayload ? (
                          <Check className="h-3 w-3 text-emerald-600" />
                        ) : (
                          <Copy className="h-3 w-3" />
                        )}
                        <span>
                          {copiedPayload
                            ? t.inbox.webhookCopiedBtn
                            : t.inbox.webhookCopyBtn}
                        </span>
                      </button>
                    </div>

                    <div className="mt-2 text-[10px] font-medium uppercase tracking-wider text-slate-400">
                      {t.inbox.webhookPayloadLabel}
                    </div>
                    <pre className="thin-scrollbar mt-1 max-h-40 overflow-auto rounded-lg border border-slate-100 bg-slate-50 p-2.5 font-mono text-[10px] leading-relaxed text-slate-700">
                      {JSON.stringify(webhookResult.payload, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            )}

            {banner && (
              <div className="mx-5 mt-3 flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
                <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                <span>{banner}</span>
              </div>
            )}

            {error && (
              <div className="mx-5 mt-3 flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                <AlertCircle className="h-4 w-4 shrink-0 text-red-600" />
                <span>{error}</span>
              </div>
            )}

            {/* Conversation Stream */}
            <div className="thin-scrollbar flex-1 space-y-3 overflow-y-auto px-5 py-4">
              <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
                {t.inbox.conversationTitle}
              </div>

              {loadingMessages ? (
                <div className="flex items-center gap-2 py-6 text-xs text-slate-500">
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-600" />
                </div>
              ) : sessionMessages.length > 0 ? (
                <div className="space-y-2.5">
                  {sessionMessages.map((msg) => {
                    const isUser = msg.role === "user";
                    const isHuman = msg.role === "human_agent";
                    return (
                      <div
                        key={msg.id}
                        className={`rounded-xl border px-3.5 py-2.5 text-xs leading-relaxed ${
                          isUser
                            ? "border-slate-200 bg-slate-50 text-slate-800"
                            : isHuman
                            ? "border-emerald-200 bg-emerald-50/60 text-slate-800"
                            : "border-blue-100 bg-blue-50/40 text-slate-800"
                        }`}
                      >
                        <div className="mb-1 font-medium text-[11px] text-slate-500">
                          {isUser
                            ? t.inbox.customerLabel
                            : isHuman
                            ? t.inbox.agentLabel
                            : t.inbox.aiLabel}
                        </div>
                        <div className="whitespace-pre-wrap">{msg.content}</div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 text-xs leading-relaxed text-slate-700">
                  <div className="mb-1 font-medium text-slate-900">
                    {t.inbox.summaryFallbackTitle}: {selectedTicket.reason}
                  </div>
                  <p>{selectedTicket.summary}</p>
                </div>
              )}
            </div>

            {/* Editable AI Draft Reply + 2 Primary Buttons */}
            <div className="border-t border-slate-100 bg-slate-50/50 p-4">
              <div className="mb-2 flex items-center justify-between gap-2">
                <label
                  htmlFor="ai-draft-reply"
                  className="text-xs font-semibold text-slate-900"
                >
                  {isResolvedTicket && selectedTicket.approved_reply
                    ? t.inbox.approvedReplyLabel
                    : t.inbox.draftLabel}
                </label>

                {draftCitations.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setShowCitations((prev) => !prev)}
                    className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-white px-2.5 py-0.5 font-mono text-[10px] font-medium text-slate-600 transition hover:border-blue-300 hover:text-blue-700"
                  >
                    <FileText className="h-3 w-3" />
                    <span>{t.inbox.citedSourcesTag(draftCitations.length)}</span>
                  </button>
                )}
              </div>

              {showCitations && draftCitations.length > 0 && (
                <div className="mb-2.5 space-y-1.5 rounded-xl border border-slate-200 bg-white p-2.5 text-[11px]">
                  {draftCitations.map((c, idx) => (
                    <div key={`${c.doc_id}-${c.chunk_index}-${idx}`}>
                      <span className="font-mono font-semibold text-slate-800">
                        {c.filename} #{c.chunk_index}:{" "}
                      </span>
                      <span className="text-slate-600">
                        &ldquo;{c.excerpt}&rdquo;
                      </span>
                    </div>
                  ))}
                </div>
              )}

              <textarea
                id="ai-draft-reply"
                rows={4}
                value={draftText}
                disabled={isResolvedTicket || submitting}
                onChange={(e) => setDraftText(e.target.value)}
                placeholder={t.inbox.draftPlaceholder}
                className="w-full rounded-xl border border-slate-200 bg-white p-3 text-xs leading-relaxed text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15 disabled:bg-slate-100 disabled:text-slate-500"
              />

              {!isResolvedTicket && (
                <div className="mt-3 flex items-center justify-end gap-2">
                  <button
                    type="button"
                    disabled={resolving || submitting}
                    onClick={() => void handleResolve()}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
                  >
                    {resolving ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Check className="h-3.5 w-3.5 text-emerald-600" />
                    )}
                    <span>
                      {resolving ? t.inbox.resolvingBtn : t.inbox.resolveBtn}
                    </span>
                  </button>

                  <button
                    type="button"
                    disabled={submitting || resolving || !draftText.trim()}
                    onClick={() => void handleApproveAndSend()}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2 text-xs font-medium text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {submitting ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Send className="h-3.5 w-3.5" />
                    )}
                    <span>
                      {submitting
                        ? t.inbox.approvingBtn
                        : t.inbox.approveSendBtn}
                    </span>
                  </button>
                </div>
              )}
            </div>
          </>
        )}
      </section>
    </div>
  );
}
