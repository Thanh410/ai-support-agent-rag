"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  FileText,
  Loader2,
  Search,
  Shield,
  Upload,
} from "lucide-react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { DocumentInfo, IndustryId, SearchResponse } from "@/types/api";

interface KnowledgeBaseTabProps {
  industry: IndustryId;
  onDataChanged: () => void;
}

const DEFAULT_QUERY_BY_INDUSTRY: Record<IndustryId, string> = {
  ecommerce: "What is the 30-day return and refund policy?",
  healthcare: "Which health insurance plans does NovaCare Clinic accept and what is the co-pay?",
  b2b_saas: "What is the Enterprise uptime SLA guarantee and service credit tier?",
};

export function KnowledgeBaseTab({
  industry,
  onDataChanged,
}: KnowledgeBaseTabProps) {
  const { t } = useI18n();

  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [totalChunks, setTotalChunks] = useState(0);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [showAllIndustries, setShowAllIndustries] = useState(false);

  const [uploading, setUploading] = useState(false);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [query, setQuery] = useState(DEFAULT_QUERY_BY_INDUSTRY[industry]);
  const [topK, setTopK] = useState(3);
  const [searching, setSearching] = useState(false);
  const [searchResult, setSearchResult] = useState<SearchResponse | null>(null);
  const [searchError, setSearchError] = useState<string | null>(null);

  const activeScope: IndustryId | "all" = showAllIndustries ? "all" : industry;

  const loadDocuments = useCallback(async () => {
    try {
      setLoadingDocs(true);
      const res = await api.listDocuments(activeScope);
      setDocuments(res.documents);
      setTotalChunks(res.total_chunks);
    } catch (err) {
      setUploadError(
        err instanceof Error ? err.message : "Failed to load documents"
      );
    } finally {
      setLoadingDocs(false);
    }
  }, [activeScope]);

  useEffect(() => {
    // Industry changes intentionally reset the search form and result together.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setQuery(DEFAULT_QUERY_BY_INDUSTRY[industry]);
    setSearchResult(null);
  }, [industry]);

  useEffect(() => {
    let cancelled = false;

    const fetchInitialDocs = async () => {
      try {
        setLoadingDocs(true);
        const res = await api.listDocuments(activeScope);
        if (!cancelled) {
          setDocuments(res.documents);
          setTotalChunks(res.total_chunks);
        }
      } catch (err) {
        if (!cancelled) {
          setUploadError(
            err instanceof Error ? err.message : "Failed to load documents"
          );
        }
      } finally {
        if (!cancelled) {
          setLoadingDocs(false);
        }
      }
    };

    void fetchInitialDocs();
    return () => {
      cancelled = true;
    };
  }, [activeScope]);

  const handleFileSelected = async (file: File | undefined) => {
    if (!file) return;
    setUploadSuccess(null);
    setUploadError(null);
    setUploading(true);
    try {
      const res = await api.uploadDocument(file, industry);
      setUploadSuccess(res.message);
      await loadDocuments();
      onDataChanged();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  };

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim() || searching) return;
    setSearchError(null);
    setSearching(true);
    try {
      const res = await api.searchDocuments(query.trim(), topK, activeScope);
      setSearchResult(res);
    } catch (err) {
      setSearchError(err instanceof Error ? err.message : "Search failed");
    } finally {
      setSearching(false);
    }
  };

  const formatBytes = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`;
    return `${(bytes / 1024).toFixed(1)} KB`;
  };

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      {/* Left Column: Document Upload + Indexed Documents */}
      <div className="space-y-5 lg:col-span-5">
        {/* Upload Card */}
        <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[#0F172A]">
                {t.kb.uploadTitle}
              </h2>
              <p className="mt-0.5 text-xs text-[#64748B]">
                {t.kb.uploadSubtitle}
              </p>
            </div>
            <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-700">
              <Shield className="h-3 w-3 text-[#10B981]" />
              {t.kb.streamingBadge}
            </span>
          </div>

          <div className="mt-4">
            <label className="blueprint-grid flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-[#CBD5E1] px-4 py-6 text-center transition hover:border-[#2563EB] hover:bg-[#EFF6FF]/40">
              <input
                ref={fileInputRef}
                type="file"
                accept=".md,.txt,.pdf"
                disabled={uploading}
                onChange={(e) => void handleFileSelected(e.target.files?.[0])}
                className="hidden"
              />
              {uploading ? (
                <Loader2 className="h-7 w-7 animate-spin text-[#2563EB]" />
              ) : (
                <Upload className="h-7 w-7 text-[#2563EB]" />
              )}
              <span className="mt-2 text-xs font-semibold text-[#0F172A]">
                {uploading ? t.kb.uploadDropBusy : t.kb.uploadDropTitle}
              </span>
              <span className="mt-1.5 max-w-sm text-[11px] leading-relaxed text-[#64748B]">
                {t.kb.uploadLimitNote}
              </span>
            </label>
          </div>

          {uploadSuccess && (
            <div className="mt-3 flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#10B981]" />
              <span>{uploadSuccess}</span>
            </div>
          )}

          {uploadError && (
            <div className="mt-3 flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
              <span>{uploadError}</span>
            </div>
          )}
        </section>

        {/* Indexed Documents List */}
        <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-[#0F172A]">
              {t.kb.indexedTitle(documents.length)}
            </h2>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setShowAllIndustries((prev) => !prev)}
                className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-0.5 font-mono text-[10px] font-semibold text-[#475569] transition hover:border-[#CBD5E1]"
              >
                {showAllIndustries
                  ? "Scope: ALL"
                  : `Scope: ${t.header.industries[industry]}`}
              </button>
              <span className="rounded-md border border-[#BFDBFE] bg-[#EFF6FF] px-2 py-0.5 font-mono text-[11px] font-semibold text-[#2563EB]">
                {t.kb.totalChunks(totalChunks)}
              </span>
            </div>
          </div>

          <div className="mt-3 space-y-2">
            {loadingDocs ? (
              <div className="py-6 text-center text-xs text-[#64748B]">
                {t.kb.loadingDocs}
              </div>
            ) : documents.length === 0 ? (
              <div className="py-6 text-center text-xs text-[#64748B]">
                {t.kb.noDocs}
              </div>
            ) : (
              documents.map((doc) => (
                <div
                  key={doc.id}
                  className="flex items-center justify-between gap-3 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2.5 transition hover:border-[#CBD5E1]"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <FileText className="h-4 w-4 shrink-0 text-[#2563EB]" />
                      <span className="truncate text-xs font-semibold text-[#0F172A]">
                        {doc.filename}
                      </span>
                    </div>
                    <div className="mt-0.5 font-mono text-[10px] text-[#64748B]">
                      {doc.id} · {formatBytes(doc.file_size)}
                    </div>
                  </div>
                  <span className="shrink-0 rounded-lg border border-[#E2E8F0] bg-white px-2 py-0.5 font-mono text-[11px] font-semibold text-[#334155]">
                    {doc.chunk_count} {t.kb.chunksUnit}
                  </span>
                </div>
              ))
            )}
          </div>
        </section>
      </div>

      {/* Right Column: Semantic Search Tester */}
      <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] lg:col-span-7">
        <div>
          <h2 className="text-sm font-semibold text-[#0F172A]">
            {t.kb.searchTitle}
          </h2>
          <p className="mt-0.5 text-xs text-[#64748B]">
            {t.kb.searchSubtitle}
          </p>
        </div>

        <form
          onSubmit={(e) => void handleSearch(e)}
          className="mt-4 flex flex-col gap-2 sm:flex-row"
        >
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t.kb.searchPlaceholder}
            className="flex-1 rounded-xl border border-[#CBD5E1] bg-white px-3.5 py-2 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
          />
          <select
            value={topK}
            onChange={(e) => setTopK(Number(e.target.value))}
            aria-label="Top K chunks"
            className="rounded-xl border border-[#CBD5E1] bg-white px-3 py-2 font-mono text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
          >
            <option value={3}>top_k = 3</option>
            <option value={5}>top_k = 5</option>
            <option value={8}>top_k = 8</option>
          </select>
          <button
            type="submit"
            disabled={searching || !query.trim()}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#2563EB] px-4 py-2 text-sm font-semibold text-white transition hover:bg-[#1D4ED8] disabled:opacity-50"
          >
            {searching ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Search className="h-4 w-4" />
            )}
            <span>{t.kb.searchBtn}</span>
          </button>
        </form>

        {searchError && (
          <div className="mt-3 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700">
            {searchError}
          </div>
        )}

        {searchResult ? (
          <div className="mt-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3.5 py-2.5 text-xs">
              <div className="font-mono text-[#334155]">
                {t.kb.thresholdSummary(
                  searchResult.threshold,
                  searchResult.results.length
                )}
              </div>
              {searchResult.insufficient_evidence ? (
                <span className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-amber-800">
                  <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                  {t.kb.insufficientEvidence}
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-emerald-700">
                  <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981]" />
                  {t.kb.groundedMatch}
                </span>
              )}
            </div>

            {searchResult.results.map((chunk, idx) => {
              const pct = Math.min(100, Math.max(3, Math.round(chunk.score * 100)));
              const thresholdPct = Math.round(searchResult.threshold * 100);
              const passes = chunk.score >= searchResult.threshold;
              const delta = chunk.score - searchResult.threshold;

              return (
                <div
                  key={`${chunk.doc_id}-${chunk.chunk_index}-${idx}`}
                  className="rounded-xl border border-[#E2E8F0] bg-white p-4 transition hover:border-[#CBD5E1]"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2 font-mono text-xs">
                      <span className="rounded bg-[#0F172A] px-1.5 py-0.5 text-[10px] font-semibold text-white">
                        #{idx + 1}
                      </span>
                      <span className="font-semibold text-[#1E3A8A]">
                        {chunk.filename}
                      </span>
                      <span className="text-[#64748B]">
                        chunk #{chunk.chunk_index} ({chunk.char_start}–
                        {chunk.char_end})
                      </span>
                    </div>
                    <div className="flex items-center gap-1.5 font-mono text-xs">
                      <span
                        className={`rounded-md px-2 py-0.5 font-semibold ${
                          passes
                            ? "bg-[#EFF6FF] text-[#2563EB] ring-1 ring-[#BFDBFE]"
                            : "bg-amber-50 text-amber-800 ring-1 ring-amber-200"
                        }`}
                      >
                        {chunk.score.toFixed(4)}
                      </span>
                      <span
                        className={`rounded-md px-1.5 py-0.5 text-[10px] font-semibold ${
                          passes
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-slate-100 text-slate-600"
                        }`}
                      >
                        {delta >= 0 ? "+" : ""}
                        {delta.toFixed(3)} ·{" "}
                        {passes ? t.kb.aboveMarker : t.kb.belowMarker}
                      </span>
                    </div>
                  </div>

                  {/* Similarity Score Bar with 0.22 Threshold Marker */}
                  <div className="mt-3">
                    <div className="relative h-2.5 w-full rounded-full bg-[#E2E8F0]">
                      <div
                        className={`h-full rounded-full transition-all ${
                          passes ? "bg-[#2563EB]" : "bg-amber-400"
                        }`}
                        style={{ width: `${pct}%` }}
                      />
                      <div
                        title={t.kb.thresholdMarker(searchResult.threshold)}
                        className="absolute -top-0.5 bottom-0 w-0.5 rounded-full bg-[#0F172A]"
                        style={{ left: `${thresholdPct}%` }}
                      />
                    </div>
                    <div className="mt-1 flex items-center justify-between font-mono text-[10px] text-[#64748B]">
                      <span>0.00</span>
                      <span className="font-semibold text-[#0F172A]">
                        {t.kb.thresholdMarker(searchResult.threshold)}
                      </span>
                      <span>1.00</span>
                    </div>
                  </div>

                  <p className="mt-2.5 whitespace-pre-wrap rounded-lg border border-[#F1F5F9] bg-[#F8FAFC] p-3 text-xs leading-relaxed text-[#334155]">
                    {chunk.content}
                  </p>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="blueprint-grid mt-5 rounded-xl border border-dashed border-[#CBD5E1] p-8 text-center text-xs text-[#64748B]">
            {t.kb.emptySearchHint}
          </div>
        )}
      </section>
    </div>
  );
}
