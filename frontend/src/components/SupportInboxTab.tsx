"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  FileText,
  Headphones,
  Inbox,
  Loader2,
  Package,
  RefreshCw,
  Send,
  Sparkles,
} from "lucide-react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { HandoffTicket } from "@/types/api";

interface SupportInboxTabProps {
  onPendingCountChange: (pendingCount: number) => void;
  onDataChanged: () => void;
}

type QueueFilter = "pending" | "resolved";

function formatTimestamp(iso: string): string {
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function parseSummaryBullets(summary: string): string[] {
  const cleaned = summary.trim();
  if (!cleaned) return [];
  const rawParts = cleaned
    .split(/\s*\|\s*|(?<=\.)\s+(?=[A-Z])/)
    .map((p) => p.trim())
    .filter(Boolean);
  return rawParts.length > 0 ? rawParts : [cleaned];
}

function PriorityBadge({
  priority,
  label,
}: {
  priority: string;
  label: string;
}) {
  const norm = priority.toLowerCase();
  const styles =
    norm === "urgent" || norm === "high"
      ? "border-rose-200 bg-rose-50 text-rose-700"
      : norm === "medium" || norm === "normal"
      ? "border-amber-200 bg-amber-50 text-amber-800"
      : "border-slate-200 bg-slate-100 text-slate-700";

  return (
    <span
      className={`inline-flex items-center rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-bold uppercase ${styles}`}
    >
      {label}
    </span>
  );
}

export function SupportInboxTab({
  onPendingCountChange,
  onDataChanged,
}: SupportInboxTabProps) {
  const { t } = useI18n();

  const [filter, setFilter] = useState<QueueFilter>("pending");
  const [tickets, setTickets] = useState<HandoffTicket[]>([]);
  const [pendingCount, setPendingCount] = useState(0);
  const [resolvedCount, setResolvedCount] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draftText, setDraftText] = useState("");
  const [showCitations, setShowCitations] = useState(false);

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [resolving, setResolving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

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
        setDraftText(
          match?.approved_reply || match?.ai_draft_reply || ""
        );
        setShowCitations(false);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to load handoff queue"
        );
      } finally {
        setLoading(false);
      }
    },
    [onPendingCountChange]
  );

  useEffect(() => {
    // Refresh the queue whenever the selected status filter changes.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadQueue(filter);
  }, [filter, loadQueue]);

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

  const handleMarkResolved = async () => {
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
  const summaryBullets = selectedTicket
    ? parseSummaryBullets(selectedTicket.summary)
    : [];
  const draftCitations = selectedTicket?.draft_citations ?? [];

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      {/* LEFT COLUMN: Escalated Handoff Queue */}
      <aside className="flex flex-col rounded-2xl border border-[#E2E8F0] bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)] lg:col-span-5">
        <div className="border-b border-[#E2E8F0] p-4">
          <div className="flex items-start justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <Inbox className="h-4 w-4 text-[#2563EB]" />
                <h2 className="text-sm font-semibold text-[#0F172A]">
                  {t.inbox.queueTitle}
                </h2>
              </div>
              <p className="mt-0.5 text-[11px] text-[#64748B]">
                {t.inbox.queueSubtitle}
              </p>
            </div>
            <button
              type="button"
              onClick={() => void loadQueue(filter, selectedId)}
              className="inline-flex items-center gap-1 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1 text-[11px] font-semibold text-[#334155] transition hover:border-[#CBD5E1] hover:bg-white"
            >
              <RefreshCw
                className={`h-3 w-3 ${loading ? "animate-spin" : ""}`}
              />
              <span>{t.inbox.refreshBtn}</span>
            </button>
          </div>

          {/* Filter Tabs: Needs Review | Resolved */}
          <div className="mt-3 grid grid-cols-2 gap-1 rounded-xl border border-[#E2E8F0] bg-[#F1F5F9] p-1">
            <button
              type="button"
              onClick={() => setFilter("pending")}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                filter === "pending"
                  ? "bg-white text-[#2563EB] shadow-sm ring-1 ring-[#E2E8F0]"
                  : "text-[#475569] hover:text-[#0F172A]"
              }`}
            >
              {t.inbox.tabNeedsReview(pendingCount)}
            </button>
            <button
              type="button"
              onClick={() => setFilter("resolved")}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                filter === "resolved"
                  ? "bg-white text-emerald-700 shadow-sm ring-1 ring-[#E2E8F0]"
                  : "text-[#475569] hover:text-[#0F172A]"
              }`}
            >
              {t.inbox.tabResolved(resolvedCount)}
            </button>
          </div>
        </div>

        {/* Ticket List */}
        <div className="thin-scrollbar max-h-[640px] flex-1 space-y-2.5 overflow-y-auto p-4">
          {loading && tickets.length === 0 ? (
            <div className="flex items-center justify-center gap-2 py-10 text-xs text-[#64748B]">
              <Loader2 className="h-4 w-4 animate-spin text-[#2563EB]" />
              <span>Loading…</span>
            </div>
          ) : tickets.length === 0 ? (
            <div className="blueprint-grid rounded-xl border border-dashed border-[#CBD5E1] p-6 text-center text-xs leading-relaxed text-[#64748B]">
              <Headphones className="mx-auto mb-2 h-6 w-6 text-[#94A3B8]" />
              {filter === "pending" ? t.inbox.emptyPending : t.inbox.emptyResolved}
            </div>
          ) : (
            tickets.map((tk) => {
              const active = tk.ticket_id === selectedId;
              const pLabel =
                t.inbox.priorityLabels[tk.priority.toLowerCase()] ||
                tk.priority.toUpperCase();
              return (
                <button
                  key={tk.ticket_id}
                  type="button"
                  onClick={() => handleSelectTicket(tk)}
                  className={`w-full rounded-xl border p-3.5 text-left transition ${
                    active
                      ? "border-[#2563EB] bg-[#EFF6FF]/65 ring-2 ring-[#2563EB]/15"
                      : "border-[#E2E8F0] bg-white hover:border-[#CBD5E1] hover:bg-[#F8FAFC]"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <PriorityBadge priority={tk.priority} label={pLabel} />
                      <span className="font-mono text-xs font-bold text-[#0F172A]">
                        {tk.ticket_id}
                      </span>
                    </div>
                    <span className="inline-flex items-center gap-1 font-mono text-[10px] text-[#64748B]">
                      <Clock className="h-3 w-3" />
                      {formatTimestamp(tk.created_at)}
                    </span>
                  </div>

                  <div className="mt-2 line-clamp-2 text-xs font-semibold text-[#1E293B]">
                    {tk.reason}
                  </div>

                  <div className="mt-2 flex flex-wrap items-center gap-1.5 font-mono text-[10px] text-[#475569]">
                    {tk.order_ref && (
                      <span className="inline-flex items-center gap-1 rounded bg-white px-1.5 py-0.5 font-semibold text-[#2563EB] ring-1 ring-[#BFDBFE]">
                        <Package className="h-2.5 w-2.5" />
                        {tk.order_ref}
                      </span>
                    )}
                    <span className="rounded bg-[#F1F5F9] px-1.5 py-0.5 text-[#475569]">
                      {tk.session_id}
                    </span>
                    {(tk.draft_citations?.length ?? 0) > 0 && (
                      <span className="rounded bg-indigo-50 px-1.5 py-0.5 font-semibold text-[#4F46E5]">
                        {t.inbox.citedSourcesTag(tk.draft_citations?.length ?? 0)}
                      </span>
                    )}
                  </div>
                </button>
              );
            })
          )}
        </div>
      </aside>

      {/* RIGHT COLUMN: Ticket Detail & AI Draft Copilot */}
      <section className="flex flex-col rounded-2xl border border-[#E2E8F0] bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03)] lg:col-span-7">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] bg-[#F8FAFC] px-5 py-3.5">
          <div>
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[#2563EB]" />
              <h2 className="text-sm font-semibold text-[#0F172A]">
                {t.inbox.detailTitle}
              </h2>
            </div>
            <p className="mt-0.5 text-[11px] text-[#64748B]">
              {t.inbox.detailSubtitle}
            </p>
          </div>

          {selectedTicket && !isResolvedTicket && (
            <button
              type="button"
              disabled={resolving || submitting}
              onClick={() => void handleMarkResolved()}
              className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-300 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800 transition hover:bg-emerald-100 disabled:opacity-50"
            >
              {resolving ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
              )}
              <span>
                {resolving ? t.inbox.markingResolved : t.inbox.markResolvedBtn}
              </span>
            </button>
          )}
        </div>

        <div className="flex-1 space-y-4 p-5">
          {banner && (
            <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs font-medium text-emerald-800">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
              <span>{banner}</span>
            </div>
          )}

          {error && (
            <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700">
              <AlertCircle className="h-4 w-4 shrink-0 text-red-600" />
              <span>{error}</span>
            </div>
          )}

          {!selectedTicket ? (
            <div className="blueprint-grid flex min-h-[380px] flex-col items-center justify-center rounded-xl border border-dashed border-[#CBD5E1] p-8 text-center text-xs text-[#64748B]">
              <Inbox className="mb-2 h-7 w-7 text-[#94A3B8]" />
              <p className="max-w-sm leading-relaxed">{t.inbox.selectTicketHint}</p>
            </div>
          ) : (
            <>
              {/* Ticket Meta Bar */}
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-sm font-bold text-[#0F172A]">
                    {selectedTicket.ticket_id}
                  </span>
                  <PriorityBadge
                    priority={selectedTicket.priority}
                    label={
                      t.inbox.priorityLabels[
                        selectedTicket.priority.toLowerCase()
                      ] || selectedTicket.priority.toUpperCase()
                    }
                  />
                  <span
                    className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold uppercase ${
                      isResolvedTicket
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {selectedTicket.status}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] text-[#475569]">
                  {selectedTicket.order_ref && (
                    <span className="rounded bg-white px-2 py-0.5 font-semibold text-[#2563EB] ring-1 ring-[#BFDBFE]">
                      {t.inbox.recordRefLabel}: {selectedTicket.order_ref}
                    </span>
                  )}
                  <span className="rounded bg-white px-2 py-0.5 ring-1 ring-[#E2E8F0]">
                    {t.inbox.sessionRefLabel}: {selectedTicket.session_id}
                  </span>
                </div>
              </div>

              {/* Light-blue AI Conversation Summary block */}
              <div className="rounded-xl border border-[#BFDBFE] bg-[#EFF6FF] p-4">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-[#1E3A8A]">
                  <Sparkles className="h-3.5 w-3.5 text-[#2563EB]" />
                  <span>{t.inbox.summaryTitle}</span>
                </div>
                <div className="mt-1 text-xs font-semibold text-[#0F172A]">
                  {selectedTicket.reason}
                </div>
                <ul className="mt-2 list-disc space-y-1 pl-4 text-xs leading-relaxed text-[#1E293B]">
                  {summaryBullets.map((bullet, idx) => (
                    <li key={idx}>{bullet}</li>
                  ))}
                </ul>
              </div>

              {/* AI Draft Reply (Human-in-the-Loop) Card */}
              <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-xs font-semibold text-[#0F172A]">
                      {isResolvedTicket && selectedTicket.approved_reply
                        ? t.inbox.approvedReplyLabel
                        : t.inbox.draftTitle}
                    </h3>
                    {!isResolvedTicket && (
                      <p className="mt-0.5 text-[11px] text-[#64748B]">
                        {t.inbox.draftSubtitle}
                      </p>
                    )}
                  </div>

                  {/* Citation Source Count Tag */}
                  <button
                    type="button"
                    onClick={() => setShowCitations((prev) => !prev)}
                    className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-semibold transition ${
                      draftCitations.length > 0
                        ? "border-[#BFDBFE] bg-[#EFF6FF] text-[#1D4ED8] hover:bg-[#DBEAFE]"
                        : "border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B]"
                    }`}
                  >
                    <FileText className="h-3 w-3" />
                    <span>{t.inbox.citedSourcesTag(draftCitations.length)}</span>
                  </button>
                </div>

                {showCitations && draftCitations.length > 0 && (
                  <div className="mt-3 space-y-2 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                    {draftCitations.map((c, idx) => (
                      <div
                        key={`${c.doc_id}-${c.chunk_index}-${idx}`}
                        className="rounded-lg border border-[#E2E8F0] bg-white p-2.5 text-[11px]"
                      >
                        <div className="flex items-center justify-between font-mono text-[10px] text-[#475569]">
                          <span className="font-semibold text-[#1E3A8A]">
                            {c.filename} #{c.chunk_index}
                          </span>
                          <span>score {c.score.toFixed(3)}</span>
                        </div>
                        <p className="mt-1 text-[#334155]">&ldquo;{c.excerpt}&rdquo;</p>
                      </div>
                    ))}
                  </div>
                )}

                <textarea
                  rows={6}
                  value={draftText}
                  disabled={isResolvedTicket || submitting}
                  onChange={(e) => setDraftText(e.target.value)}
                  placeholder={t.inbox.draftPlaceholder}
                  className="mt-3 w-full rounded-xl border border-[#CBD5E1] bg-white p-3 text-xs leading-relaxed text-[#0F172A] focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 disabled:bg-[#F8FAFC] disabled:text-[#475569]"
                />

                {!isResolvedTicket && (
                  <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
                    <button
                      type="button"
                      disabled={submitting || !draftText.trim()}
                      onClick={() => void handleApproveAndSend()}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-[#2563EB] px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-[#1D4ED8] disabled:cursor-not-allowed disabled:opacity-50"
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

                {isResolvedTicket && selectedTicket.resolved_at && (
                  <div className="mt-2 font-mono text-[10px] text-emerald-700">
                    Resolved at {formatTimestamp(selectedTicket.resolved_at)}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </section>
    </div>
  );
}
