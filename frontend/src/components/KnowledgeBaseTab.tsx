"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  FileText,
  Loader2,
  Search,
  Upload,
} from "lucide-react";
import { api } from "@/lib/api";
import type { DocumentInfo, SearchResponse } from "@/types/api";

interface KnowledgeBaseTabProps {
  onDataChanged: () => void;
}

export function KnowledgeBaseTab({ onDataChanged }: KnowledgeBaseTabProps) {
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [totalChunks, setTotalChunks] = useState(0);
  const [loadingDocs, setLoadingDocs] = useState(true);

  const [uploading, setUploading] = useState(false);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [query, setQuery] = useState("How long do credit card and PayPal refunds take?");
  const [topK, setTopK] = useState(3);
  const [searching, setSearching] = useState(false);
  const [searchResult, setSearchResult] = useState<SearchResponse | null>(null);
  const [searchError, setSearchError] = useState<string | null>(null);

  const loadDocuments = useCallback(async () => {
    try {
      setLoadingDocs(true);
      const res = await api.listDocuments();
      setDocuments(res.documents);
      setTotalChunks(res.total_chunks);
    } catch (err) {
      setUploadError(
        err instanceof Error ? err.message : "Failed to load documents"
      );
    } finally {
      setLoadingDocs(false);
    }
  }, []);

  useEffect(() => {
    void loadDocuments();
  }, [loadDocuments]);

  const handleFileSelected = async (file: File | undefined) => {
    if (!file) return;
    setUploadSuccess(null);
    setUploadError(null);
    setUploading(true);
    try {
      const res = await api.uploadDocument(file);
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
      const res = await api.searchDocuments(query.trim(), topK);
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
        <section className="rounded-xl border border-[#E2E8F0] bg-white p-5">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-[#0F172A]">
                Ingest Knowledge Document
              </h2>
              <p className="mt-0.5 text-xs text-[#64748B]">
                Supports <span className="font-mono">.md</span>,{" "}
                <span className="font-mono">.txt</span>, and{" "}
                <span className="font-mono">.pdf</span> with overlapping chunks
              </p>
            </div>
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
                {uploading ? "Extracting & indexing chunks..." : "Click to upload a policy document"}
              </span>
              <span className="mt-1 text-[11px] text-[#64748B]">
                Empty files, unsupported extensions, or corrupt PDFs return HTTP 400; files over 10 MB return HTTP 413
              </span>
            </label>
          </div>

          {uploadSuccess && (
            <div className="mt-3 flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
              <span>{uploadSuccess}</span>
            </div>
          )}

          {uploadError && (
            <div className="mt-3 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
              <span>{uploadError}</span>
            </div>
          )}
        </section>

        {/* Indexed Documents List */}
        <section className="rounded-xl border border-[#E2E8F0] bg-white p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#0F172A]">
              Indexed Documents ({documents.length})
            </h2>
            <span className="rounded bg-[#EFF6FF] px-2 py-0.5 font-mono text-[11px] font-medium text-[#2563EB]">
              {totalChunks} total chunks
            </span>
          </div>

          <div className="mt-3 space-y-2">
            {loadingDocs ? (
              <div className="py-6 text-center text-xs text-[#64748B]">
                Loading indexed documents...
              </div>
            ) : documents.length === 0 ? (
              <div className="py-6 text-center text-xs text-[#64748B]">
                No documents indexed yet.
              </div>
            ) : (
              documents.map((doc) => (
                <div
                  key={doc.id}
                  className="flex items-center justify-between gap-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2.5"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <FileText className="h-4 w-4 shrink-0 text-[#2563EB]" />
                      <span className="truncate text-xs font-semibold text-[#0F172A]">
                        {doc.filename}
                      </span>
                    </div>
                    <div className="mt-0.5 font-mono text-[10px] text-[#64748B]">
                      {doc.id} • {formatBytes(doc.file_size)}
                    </div>
                  </div>
                  <span className="shrink-0 rounded border border-[#E2E8F0] bg-white px-2 py-0.5 font-mono text-[11px] font-semibold text-[#334155]">
                    {doc.chunk_count} chunks
                  </span>
                </div>
              ))
            )}
          </div>
        </section>
      </div>

      {/* Right Column: Semantic Search Tester */}
      <section className="rounded-xl border border-[#E2E8F0] bg-white p-5 lg:col-span-7">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-[#0F172A]">
              Semantic Search Tester
            </h2>
            <p className="mt-0.5 text-xs text-[#64748B]">
              Inspect top-K dense vector similarity scores, offsets, and evidence threshold directly
            </p>
          </div>
        </div>

        <form onSubmit={(e) => void handleSearch(e)} className="mt-4 flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Enter a semantic search query..."
            className="flex-1 rounded-lg border border-[#CBD5E1] px-3.5 py-2 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
          />
          <select
            value={topK}
            onChange={(e) => setTopK(Number(e.target.value))}
            aria-label="Top K chunks"
            className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 font-mono text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
          >
            <option value={3}>top_k = 3</option>
            <option value={5}>top_k = 5</option>
            <option value={8}>top_k = 8</option>
          </select>
          <button
            type="submit"
            disabled={searching || !query.trim()}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#2563EB] px-4 py-2 text-sm font-medium text-white transition hover:bg-[#1D4ED8] disabled:opacity-50"
          >
            {searching ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Search className="h-4 w-4" />
            )}
            Search
          </button>
        </form>

        {searchError && (
          <div className="mt-3 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">
            {searchError}
          </div>
        )}

        {searchResult && (
          <div className="mt-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-xs">
              <div className="font-mono text-[#334155]">
                threshold = <strong className="text-[#0F172A]">{searchResult.threshold}</strong> • returned{" "}
                <strong className="text-[#0F172A]">{searchResult.results.length}</strong> chunks
              </div>
              {searchResult.insufficient_evidence ? (
                <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-amber-800">
                  <AlertTriangle className="h-3.5 w-3.5" />
                  insufficient_evidence: true
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded bg-emerald-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-emerald-800">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  grounded match
                </span>
              )}
            </div>

            {searchResult.results.map((chunk, idx) => {
              const pct = Math.min(100, Math.round(chunk.score * 100));
              const passes = chunk.score >= searchResult.threshold;
              return (
                <div
                  key={`${chunk.doc_id}-${chunk.chunk_index}-${idx}`}
                  className="rounded-lg border border-[#E2E8F0] bg-white p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 font-mono text-xs">
                      <span className="rounded bg-[#0F172A] px-1.5 py-0.5 text-[10px] font-semibold text-white">
                        #{idx + 1}
                      </span>
                      <span className="font-semibold text-[#1E3A8A]">
                        {chunk.filename}
                      </span>
                      <span className="text-[#64748B]">
                        chunk #{chunk.chunk_index} ({chunk.char_start}–{chunk.char_end})
                      </span>
                    </div>
                    <span
                      className={`rounded px-2 py-0.5 font-mono text-xs font-semibold ${
                        passes
                          ? "bg-[#EFF6FF] text-[#2563EB]"
                          : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      score {chunk.score.toFixed(4)}
                    </span>
                  </div>
                  <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-[#E2E8F0]">
                    <div
                      className={`h-full rounded-full ${
                        passes ? "bg-[#2563EB]" : "bg-slate-400"
                      }`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                  <p className="mt-2.5 whitespace-pre-wrap text-xs leading-relaxed text-[#334155]">
                    {chunk.content}
                  </p>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
