"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Bot,
  FileText,
  Headphones,
  Loader2,
  MessageSquarePlus,
  Package,
  Send,
  User,
  Wrench,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  Citation,
  HandoffTicket,
  MessageRecord,
  SessionSummary,
  ToolCallRecord,
} from "@/types/api";

interface SupportChatTabProps {
  onDataChanged: () => void;
}

const QUICK_PROMPTS = [
  {
    label: "Check Order ORD-1002",
    prompt: "Can you check the status of order ORD-1002?",
    tag: "Tool Calling",
  },
  {
    label: "Follow-up (Multi-turn)",
    prompt: "When will it arrive and what is the tracking number?",
    tag: "Session Context",
  },
  {
    label: "Refund Timeline Policy",
    prompt: "How long do credit card and PayPal refunds take after inspection?",
    tag: "RAG Citations",
  },
  {
    label: "Out-of-scope Refusal",
    prompt: "What is the traditional recipe for Vietnamese pho broth?",
    tag: "No Hallucination",
  },
  {
    label: "Order Not Found",
    prompt: "Can you look up order ORD-9900?",
    tag: "Edge Case",
  },
  {
    label: "Tool Timeout -> Handoff",
    prompt: "Check order ORD-TIMEOUT please",
    tag: "Fault Injection",
  },
  {
    label: "Escalate to Human",
    prompt: "I want to talk to a human agent about an unauthorized charge on my card.",
    tag: "Human Handoff",
  },
];

function ToolBadge({ call }: { call: ToolCallRecord }) {
  const statusStyles: Record<ToolCallRecord["status"], string> = {
    success: "border-emerald-200 bg-emerald-50 text-emerald-700",
    not_found: "border-amber-200 bg-amber-50 text-amber-700",
    timeout: "border-red-200 bg-red-50 text-red-700",
    error: "border-red-200 bg-red-50 text-red-700",
  };

  return (
    <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-mono font-medium text-[#0F172A]">
          <Wrench className="h-3.5 w-3.5 text-[#2563EB]" />
          <span>{call.tool_name}</span>
        </div>
        <div className="flex items-center gap-1.5">
          <span
            className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase ${statusStyles[call.status]}`}
          >
            {call.error_code || call.status}
          </span>
          <span className="font-mono text-[11px] text-[#64748B]">
            {call.latency_ms.toFixed(1)}ms
          </span>
        </div>
      </div>
      <div className="mt-1 font-mono text-[11px] text-[#475569]">
        args: {JSON.stringify(call.arguments)}
      </div>
      <div className="mt-1 text-[11px] text-[#334155]">
        {call.result_summary}
        {call.public_message ? ` — ${call.public_message}` : ""}
      </div>
    </div>
  );
}

function CitationCard({ citation }: { citation: Citation }) {
  return (
    <div className="rounded-lg border border-[#DBEAFE] bg-[#F8FAFC] p-2.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-mono font-medium text-[#1E3A8A]">
          <FileText className="h-3.5 w-3.5 text-[#2563EB]" />
          <span>{citation.filename}</span>
          <span className="rounded bg-[#EFF6FF] px-1.5 py-0.5 text-[10px] text-[#2563EB]">
            chunk #{citation.chunk_index}
          </span>
        </div>
        <div className="flex items-center gap-2 font-mono text-[11px] text-[#475569]">
          <span>
            chars {citation.char_start}–{citation.char_end}
          </span>
          <span className="rounded bg-white px-1.5 py-0.5 font-semibold text-[#2563EB] ring-1 ring-[#BFDBFE]">
            score {citation.score.toFixed(3)}
          </span>
        </div>
      </div>
      <p className="mt-1.5 leading-relaxed text-[#334155]">
        &ldquo;{citation.excerpt}&rdquo;
      </p>
    </div>
  );
}

function HandoffCard({ ticket }: { ticket: HandoffTicket }) {
  return (
    <div className="rounded-lg border border-amber-300 bg-amber-50/70 p-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-semibold text-amber-900">
          <Headphones className="h-4 w-4 text-amber-700" />
          <span>Human Handoff Created</span>
        </div>
        <div className="flex items-center gap-1.5 font-mono text-[11px]">
          <span className="rounded bg-white px-2 py-0.5 font-semibold text-amber-900 ring-1 ring-amber-300">
            {ticket.ticket_id}
          </span>
          <span className="rounded bg-amber-200/80 px-1.5 py-0.5 uppercase text-amber-950">
            {ticket.priority}
          </span>
          <span className="rounded bg-emerald-100 px-1.5 py-0.5 uppercase text-emerald-800">
            {ticket.status}
          </span>
        </div>
      </div>
      <div className="mt-2 space-y-1 text-[#334155]">
        <div>
          <span className="font-semibold text-[#0F172A]">Reason: </span>
          {ticket.reason}
        </div>
        <div>
          <span className="font-semibold text-[#0F172A]">Summary: </span>
          {ticket.summary}
        </div>
      </div>
    </div>
  );
}

export function SupportChatTab({ onDataChanged }: SupportChatTabProps) {
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageRecord[]>([]);
  const [activeOrderId, setActiveOrderId] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [loadingSessions, setLoadingSessions] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  const loadSessionDetail = useCallback(async (sid: string) => {
    try {
      const detail = await api.getSessionDetail(sid);
      setMessages(detail.messages);
      setActiveOrderId(detail.session.active_order_id);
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
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to list sessions");
      } finally {
        setLoadingSessions(false);
      }
    },
    [activeSessionId, loadSessionDetail]
  );

  useEffect(() => {
    void loadSessions();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const handleNewSession = async () => {
    setError(null);
    try {
      const created = await api.createSession();
      setActiveSessionId(created.session_id);
      setMessages([]);
      setActiveOrderId(null);
      await loadSessions(created.session_id);
      onDataChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create session");
    }
  };

  const handleSelectSession = async (sid: string) => {
    setError(null);
    setActiveSessionId(sid);
    await loadSessionDetail(sid);
  };

  const handleSend = async (customText?: string) => {
    const text = (customText ?? input).trim();
    if (!text || sending) return;

    setError(null);
    setSending(true);
    if (!customText) setInput("");

    try {
      const resp = await api.sendChat(text, activeSessionId);
      setActiveSessionId(resp.session_id);
      await loadSessions(resp.session_id);
      onDataChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send message");
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      {/* Left Sidebar: Session Management */}
      <aside className="rounded-xl border border-[#E2E8F0] bg-white p-4 lg:col-span-3">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-[#0F172A]">Sessions</h2>
            <p className="text-[11px] text-[#64748B]">Isolated multi-turn contexts</p>
          </div>
          <button
            type="button"
            onClick={handleNewSession}
            className="inline-flex items-center gap-1 rounded-lg bg-[#2563EB] px-2.5 py-1.5 text-xs font-medium text-white transition hover:bg-[#1D4ED8]"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />
            New
          </button>
        </div>

        <div className="mt-3 max-h-[520px] space-y-2 overflow-y-auto pr-0.5">
          {loadingSessions && sessions.length === 0 ? (
            <div className="py-6 text-center text-xs text-[#64748B]">
              Loading sessions...
            </div>
          ) : sessions.length === 0 ? (
            <div className="rounded-lg border border-dashed border-[#CBD5E1] bg-[#F8FAFC] p-4 text-center text-xs text-[#64748B]">
              No sessions yet. Send a message or click <strong>New</strong> to start.
            </div>
          ) : (
            sessions.map((s) => {
              const selected = s.session_id === activeSessionId;
              return (
                <button
                  key={s.session_id}
                  type="button"
                  onClick={() => handleSelectSession(s.session_id)}
                  className={`w-full rounded-lg border p-2.5 text-left transition ${
                    selected
                      ? "border-[#2563EB] bg-[#EFF6FF]/70"
                      : "border-[#E2E8F0] bg-white hover:border-[#CBD5E1] hover:bg-[#F8FAFC]"
                  }`}
                >
                  <div className="truncate text-xs font-medium text-[#0F172A]">
                    {s.title}
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-1.5 font-mono text-[10px] text-[#64748B]">
                    <span>{s.session_id}</span>
                    <span>• {s.message_count} msgs</span>
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {s.active_order_id && (
                      <span className="inline-flex items-center gap-1 rounded bg-white px-1.5 py-0.5 font-mono text-[10px] font-medium text-[#2563EB] ring-1 ring-[#BFDBFE]">
                        <Package className="h-2.5 w-2.5" />
                        {s.active_order_id}
                      </span>
                    )}
                    {s.status === "handed_off" && (
                      <span className="rounded bg-amber-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-amber-800">
                        Handed Off
                      </span>
                    )}
                  </div>
                </button>
              );
            })
          )}
        </div>

        <div className="mt-4 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-[11px] text-[#475569]">
          <div className="font-semibold text-[#0F172A]">Sample Orders (SQLite)</div>
          <ul className="mt-1.5 space-y-1 font-mono text-[10px]">
            <li>ORD-1001 • delivered (Headphones)</li>
            <li>ORD-1002 • in_transit (Keyboard)</li>
            <li>ORD-1003 • processing (4K Monitor)</li>
            <li>ORD-1004 • cancelled (Mouse)</li>
            <li>ORD-1005 • delayed (Smart Hub)</li>
            <li className="text-red-600">ORD-TIMEOUT / ORD-ERROR • fault test</li>
          </ul>
        </div>
      </aside>

      {/* Main Chat Panel */}
      <section className="flex flex-col rounded-xl border border-[#E2E8F0] bg-white lg:col-span-9">
        {/* Session Context Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] px-4 py-3">
          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold text-[#0F172A]">
              Conversation Stream
            </span>
            {activeSessionId && (
              <span className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-0.5 font-mono text-[11px] text-[#475569]">
                {activeSessionId}
              </span>
            )}
          </div>
          {activeOrderId && (
            <div className="inline-flex items-center gap-1.5 rounded-full border border-[#BFDBFE] bg-[#EFF6FF] px-2.5 py-0.5 font-mono text-[11px] font-medium text-[#2563EB]">
              <Package className="h-3.5 w-3.5" />
              Active Context: {activeOrderId}
            </div>
          )}
        </div>

        {/* Quick-Prompt Demo Chips */}
        <div className="border-b border-[#E2E8F0] bg-[#F8FAFC] px-4 py-2.5">
          <div className="mb-1.5 text-[11px] font-medium uppercase tracking-wider text-[#64748B]">
            Quick Demo Scenarios
          </div>
          <div className="flex flex-wrap gap-1.5">
            {QUICK_PROMPTS.map((chip) => (
              <button
                key={chip.label}
                type="button"
                disabled={sending}
                onClick={() => void handleSend(chip.prompt)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1 text-xs text-[#0F172A] transition hover:border-[#2563EB] hover:bg-[#EFF6FF] hover:text-[#1D4ED8] disabled:opacity-50"
              >
                <span>{chip.label}</span>
                <span className="rounded bg-[#F1F5F9] px-1 py-0.5 font-mono text-[9px] text-[#475569]">
                  {chip.tag}
                </span>
              </button>
            ))}
          </div>
        </div>

        {/* Messages Area */}
        <div className="flex-1 space-y-4 overflow-y-auto p-4" style={{ minHeight: "380px", maxHeight: "520px" }}>
          {messages.length === 0 ? (
            <div className="blueprint-grid flex h-full min-h-[320px] flex-col items-center justify-center rounded-xl border border-dashed border-[#CBD5E1] p-6 text-center">
              <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-[#BFDBFE] bg-white text-[#2563EB]">
                <Bot className="h-6 w-6" />
              </div>
              <h3 className="mt-3 text-sm font-semibold text-[#0F172A]">
                Start a Customer Support Conversation
              </h3>
              <p className="mt-1 max-w-md text-xs leading-relaxed text-[#64748B]">
                Ask about shipping, returns, warranties, or payments with verifiable
                RAG citations — or look up orders like{" "}
                <span className="font-mono text-[#2563EB]">ORD-1002</span> and ask
                follow-up questions across turns.
              </p>
            </div>
          ) : (
            messages.map((msg) => {
              const isUser = msg.role === "user";
              return (
                <div
                  key={msg.id}
                  className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}
                >
                  {!isUser && (
                    <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#BFDBFE] bg-[#EFF6FF] text-[#2563EB]">
                      <Bot className="h-4 w-4" />
                    </div>
                  )}

                  <div
                    className={`max-w-[85%] space-y-2.5 ${
                      isUser ? "items-end" : "items-start"
                    }`}
                  >
                    <div
                      className={`rounded-xl px-4 py-3 text-sm leading-relaxed ${
                        isUser
                          ? "bg-[#2563EB] text-white"
                          : "border border-[#E2E8F0] bg-white text-[#0F172A]"
                      }`}
                    >
                      <div className="whitespace-pre-wrap">{msg.content}</div>
                      {msg.request_id && !isUser && (
                        <div className="mt-2 font-mono text-[10px] text-[#94A3B8]">
                          request_id: {msg.request_id}
                        </div>
                      )}
                    </div>

                    {/* Insufficient Evidence Indicator */}
                    {!isUser && msg.insufficient_evidence && (
                      <div className="flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                        <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
                        <span>
                          <strong>insufficient_evidence: true</strong> — Retrieval
                          score fell below threshold; no facts were fabricated.
                        </span>
                      </div>
                    )}

                    {/* Tool Call Trace Badges */}
                    {!isUser && msg.tool_calls.length > 0 && (
                      <div className="space-y-1.5">
                        <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
                          Tool Call Trace ({msg.tool_calls.length})
                        </div>
                        <div className="grid grid-cols-1 gap-1.5">
                          {msg.tool_calls.map((tc, idx) => (
                            <ToolBadge key={`${msg.id}-tc-${idx}`} call={tc} />
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Verifiable Citations */}
                    {!isUser && msg.citations.length > 0 && (
                      <div className="space-y-1.5">
                        <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
                          Verifiable Citations ({msg.citations.length})
                        </div>
                        <div className="space-y-1.5">
                          {msg.citations.map((cite, idx) => (
                            <CitationCard key={`${msg.id}-c-${idx}`} citation={cite} />
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Human Handoff Card */}
                    {!isUser && msg.handoff && <HandoffCard ticket={msg.handoff} />}
                  </div>

                  {isUser && (
                    <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] text-[#475569]">
                      <User className="h-4 w-4" />
                    </div>
                  )}
                </div>
              );
            })
          )}
          {sending && (
            <div className="flex items-center gap-2 text-xs text-[#64748B]">
              <Loader2 className="h-4 w-4 animate-spin text-[#2563EB]" />
              <span>Agent running tools &amp; evaluating knowledge base...</span>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Error Banner */}
        {error && (
          <div className="mx-4 mb-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}

        {/* Composer */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void handleSend();
          }}
          className="border-t border-[#E2E8F0] p-3"
        >
          <div className="flex gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about policies, check order ORD-1002, or request a human specialist..."
              disabled={sending}
              className="flex-1 rounded-lg border border-[#CBD5E1] bg-white px-3.5 py-2.5 text-sm text-[#0F172A] placeholder:text-[#94A3B8] focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 disabled:bg-[#F8FAFC]"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="inline-flex items-center gap-2 rounded-lg bg-[#2563EB] px-4 py-2.5 text-sm font-medium text-white transition hover:bg-[#1D4ED8] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {sending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Send className="h-4 w-4" />
              )}
              Send
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
