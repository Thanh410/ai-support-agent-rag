"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  FileText,
  Loader2,
  Upload,
  XCircle,
} from "lucide-react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type {
  DocumentInfo,
  EvalCompareResponse,
  EvalSimulateResponse,
  IndustryId,
} from "@/types/api";

interface EvalAndDocsTabProps {
  industry: IndustryId;
  onOpenChat?: () => void;
}

const MAX_UPLOAD_BYTES = 2 * 1024 * 1024;
const ALLOWED_UPLOAD_EXTENSIONS = [".txt", ".md", ".pdf"];

function GateBadge({
  status,
  passLabel,
  blockedLabel,
}: {
  status: "PASS" | "BLOCKED";
  passLabel: string;
  blockedLabel: string;
}) {
  const isPass = status === "PASS";
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-mono text-[11px] font-semibold ${
        isPass
          ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
          : "bg-rose-50 text-rose-700 ring-1 ring-rose-200"
      }`}
    >
      {isPass ? (
        <CheckCircle2 className="h-3 w-3 text-emerald-600" />
      ) : (
        <XCircle className="h-3 w-3 text-rose-600" />
      )}
      {isPass ? passLabel : blockedLabel}
    </span>
  );
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  return `${(bytes / 1024).toFixed(1)} KB`;
}

export function EvalAndDocsTab({
  industry,
  onOpenChat,
}: EvalAndDocsTabProps) {
  const { t } = useI18n();

  const [compare, setCompare] = useState<EvalCompareResponse | null>(null);
  const [compareError, setCompareError] = useState<string | null>(null);
  const [simResult, setSimResult] = useState<EvalSimulateResponse | null>(null);
  const [simulating, setSimulating] = useState(false);
  const [simError, setSimError] = useState<string | null>(null);

  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [showAllIndustries, setShowAllIndustries] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadingFilename, setUploadingFilename] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const activeScope: IndustryId | "all" = showAllIndustries ? "all" : industry;

  const loadDocuments = useCallback(async () => {
    setLoadingDocs(true);
    try {
      const res = await api.listDocuments(activeScope);
      setDocuments(res.documents);
      setUploadError(null);
    } catch (err) {
      setUploadError(
        err instanceof Error ? err.message : "Failed to load documents"
      );
    } finally {
      setLoadingDocs(false);
    }
  }, [activeScope]);

  useEffect(() => {
    let cancelled = false;

    const loadEval = async () => {
      try {
        const cmp = await api.getEvalCompare();
        if (!cancelled) {
          setCompare(cmp);
          setCompareError(null);
        }
      } catch (err) {
        if (!cancelled) {
          setCompareError(
            err instanceof Error
              ? err.message
              : "Evaluation data unavailable"
          );
        }
      }
    };

    void loadEval();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;

    const fetchDocs = async () => {
      try {
        const res = await api.listDocuments(activeScope);
        if (!cancelled) {
          setDocuments(res.documents);
          setUploadError(null);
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

    void fetchDocs();
    return () => {
      cancelled = true;
    };
  }, [activeScope]);

  const handleSimulateBadPrompt = async () => {
    if (simulating) return;
    setSimulating(true);
    setSimError(null);
    try {
      const res = await api.simulateEval("v2_broken");
      setSimResult(res);
    } catch (err) {
      setSimError(
        err instanceof Error ? err.message : "Failed to simulate bad prompt"
      );
    } finally {
      setSimulating(false);
    }
  };

  const handleFileSelected = async (file: File | undefined) => {
    if (!file || uploading) return;
    setUploadSuccess(null);
    setUploadError(null);

    const lowerName = file.name.toLowerCase();
    const hasValidExt = ALLOWED_UPLOAD_EXTENSIONS.some((ext) =>
      lowerName.endsWith(ext)
    );
    if (!hasValidExt) {
      setUploadError(t.evalDocs.uploadErrorType);
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      setUploadError(t.evalDocs.uploadErrorSize);
      return;
    }

    setUploading(true);
    setUploadingFilename(file.name);
    try {
      const res = await api.uploadDocument(file, industry);
      setUploadSuccess(
        t.evalDocs.uploadSuccessChunks(
          res.document.filename,
          res.document.chunk_count
        )
      );
      await loadDocuments();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      setUploadingFilename(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
    const droppedFile = e.dataTransfer.files?.[0];
    void handleFileSelected(droppedFile);
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      {/* Section 1: Prompt v1 vs v2 Comparison + Simulate Bad Prompt */}
      <section className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              {t.evalDocs.evalTitle}
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              {t.evalDocs.evalSubtitle}
            </p>
          </div>

          <button
            type="button"
            disabled={simulating}
            onClick={() => void handleSimulateBadPrompt()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-700 transition hover:bg-rose-100 disabled:opacity-50"
          >
            {simulating ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <AlertTriangle className="h-3.5 w-3.5" />
            )}
            <span>
              {simulating
                ? t.evalDocs.simulatingBtn
                : t.evalDocs.simulateBadBtn}
            </span>
          </button>
        </div>

        {compareError ? (
          <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
            {compareError}
          </div>
        ) : !compare ? (
          <div className="py-8 text-center text-xs text-slate-500">
            {t.evalDocs.loadingEval}
          </div>
        ) : (
          <div className="mt-4 overflow-x-auto rounded-xl border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-[11px] font-medium text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">{t.evalDocs.colPrompt}</th>
                  <th className="px-4 py-2.5">{t.evalDocs.colLatency}</th>
                  <th className="px-4 py-2.5">{t.evalDocs.colCost}</th>
                  <th className="px-4 py-2.5">{t.evalDocs.colGate}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                <tr className="hover:bg-slate-50/70">
                  <td className="px-4 py-3 font-medium text-slate-700">
                    {t.evalDocs.promptV1}
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-600">
                    {compare.baseline.avg_latency_ms.toFixed(2)} ms
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-600">
                    ${compare.baseline.estimated_cost_per_1k_chats_usd.toFixed(4)}
                  </td>
                  <td className="px-4 py-3">
                    <GateBadge
                      status={compare.baseline.gate_status}
                      passLabel={t.evalDocs.gatePass}
                      blockedLabel={t.evalDocs.gateBlocked}
                    />
                  </td>
                </tr>

                <tr className="hover:bg-slate-50/70">
                  <td className="px-4 py-3 font-semibold text-slate-900">
                    {t.evalDocs.promptV2}
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-900">
                    {compare.production.avg_latency_ms.toFixed(2)} ms
                  </td>
                  <td className="px-4 py-3 font-mono text-emerald-700">
                    ${compare.production.estimated_cost_per_1k_chats_usd.toFixed(4)}
                  </td>
                  <td className="px-4 py-3">
                    <GateBadge
                      status={compare.production.gate_status}
                      passLabel={t.evalDocs.gatePass}
                      blockedLabel={t.evalDocs.gateBlocked}
                    />
                  </td>
                </tr>

                {simResult && (
                  <tr className="bg-rose-50/40">
                    <td className="px-4 py-3 font-semibold text-rose-900">
                      {t.evalDocs.promptBroken}
                    </td>
                    <td className="px-4 py-3 font-mono text-rose-900">
                      {simResult.avg_latency_ms.toFixed(2)} ms
                    </td>
                    <td className="px-4 py-3 font-mono text-rose-900">
                      ${simResult.estimated_cost_per_1k_chats_usd.toFixed(4)}
                    </td>
                    <td className="px-4 py-3">
                      <GateBadge
                        status={simResult.gate_status}
                        passLabel={t.evalDocs.gatePass}
                        blockedLabel={t.evalDocs.gateBlocked}
                      />
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}

        {simError && (
          <div className="mt-3 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700">
            {simError}
          </div>
        )}

        {simResult && simResult.failed_reasons.length > 0 && (
          <div className="mt-3 rounded-xl border border-rose-200 bg-rose-50/70 p-3.5 text-xs text-rose-900">
            <div className="font-semibold">
              {t.evalDocs.blockedAlertTitle}
            </div>
            <ul className="mt-1.5 list-disc space-y-0.5 pl-4 font-mono text-[11px] text-rose-800">
              {simResult.failed_reasons.map((reason, idx) => (
                <li key={idx}>{reason}</li>
              ))}
            </ul>
          </div>
        )}
      </section>

      {/* Section 2: Clean Knowledge Base Document List */}
      <section className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <h2 className="text-sm font-semibold text-slate-900">
              {t.evalDocs.docsTitle}
            </h2>
            <button
              type="button"
              onClick={() => {
                setLoadingDocs(true);
                setShowAllIndustries((prev) => !prev);
              }}
              className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-[11px] font-medium text-slate-600 transition hover:border-slate-300 hover:text-slate-900"
            >
              {showAllIndustries
                ? t.evalDocs.scopeAll
                : t.evalDocs.scopeIndustry(t.header.industries[industry])}
            </button>
          </div>

          <button
            type="button"
            disabled={uploading}
            onClick={() => fileInputRef.current?.click()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
          >
            {uploading ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-600" />
            ) : (
              <Upload className="h-3.5 w-3.5 text-slate-500" />
            )}
            <span>
              {uploading ? t.evalDocs.uploadingBtn : t.evalDocs.uploadBtn}
            </span>
          </button>
        </div>

        {/* Minimal Drag-and-Drop Document Upload Zone */}
        <div
          role="button"
          tabIndex={0}
          onClick={() => {
            if (!uploading) fileInputRef.current?.click();
          }}
          onKeyDown={(e) => {
            if (!uploading && (e.key === "Enter" || e.key === " ")) {
              e.preventDefault();
              fileInputRef.current?.click();
            }
          }}
          onDragEnter={(e) => {
            e.preventDefault();
            e.stopPropagation();
            if (!uploading) setIsDragging(true);
          }}
          onDragOver={(e) => {
            e.preventDefault();
            e.stopPropagation();
            if (!uploading) setIsDragging(true);
          }}
          onDragLeave={(e) => {
            e.preventDefault();
            e.stopPropagation();
            setIsDragging(false);
          }}
          onDrop={handleDrop}
          className={`mt-4 flex cursor-pointer items-center justify-between gap-4 rounded-xl border border-dashed px-4 py-3.5 transition ${
            isDragging
              ? "border-blue-500 bg-blue-50/70"
              : "border-slate-200 bg-slate-50/50 hover:border-blue-300 hover:bg-blue-50/30"
          } ${uploading ? "pointer-events-none opacity-75" : ""}`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".md,.txt,.pdf"
            disabled={uploading}
            onChange={(e) => void handleFileSelected(e.target.files?.[0])}
            className="hidden"
          />
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-slate-200 bg-white text-blue-600">
              {uploading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Upload className="h-4 w-4" />
              )}
            </div>
            <div className="min-w-0">
              <div className="truncate text-xs font-medium text-slate-900">
                {uploading && uploadingFilename
                  ? `${t.evalDocs.uploadingBtn} ${uploadingFilename}`
                  : isDragging
                  ? t.evalDocs.dropzoneActive
                  : t.evalDocs.dropzoneTitle}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">
                {t.evalDocs.dropzoneHint(t.header.industries[industry])}
              </div>
            </div>
          </div>
          <span className="hidden shrink-0 rounded-lg border border-slate-200 bg-white px-2.5 py-1 font-mono text-[10px] font-medium text-slate-600 sm:inline-flex">
            .txt · .md · .pdf
          </span>
        </div>

        {uploadSuccess && (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-emerald-800">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
              <span>{uploadSuccess}</span>
            </div>
            {onOpenChat && (
              <button
                type="button"
                onClick={onOpenChat}
                className="inline-flex items-center gap-1 rounded-lg bg-emerald-700 px-2.5 py-1 text-[11px] font-medium text-white transition hover:bg-emerald-800"
              >
                <span>{t.evalDocs.uploadSuccessCta}</span>
                <ArrowRight className="h-3 w-3" />
              </button>
            )}
          </div>
        )}

        {uploadError && (
          <div className="mt-3 flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            <AlertCircle className="h-4 w-4 shrink-0 text-red-600" />
            <span>{uploadError}</span>
          </div>
        )}

        <div className="mt-4 divide-y divide-slate-100 rounded-xl border border-slate-200">
          {loadingDocs ? (
            <div className="py-8 text-center text-xs text-slate-500">
              {t.evalDocs.loadingDocs}
            </div>
          ) : documents.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-500">
              {t.evalDocs.noDocs}
            </div>
          ) : (
            documents.map((doc) => (
              <div
                key={doc.id}
                className="flex items-center justify-between gap-3 px-4 py-3 text-xs hover:bg-slate-50/70"
              >
                <div className="flex min-w-0 items-center gap-2.5">
                  <FileText className="h-4 w-4 shrink-0 text-blue-600" />
                  <span className="truncate font-medium text-slate-900">
                    {doc.filename}
                  </span>
                  {doc.is_custom && (
                    <span className="rounded bg-blue-50 px-1.5 py-0.5 text-[10px] font-medium text-blue-700 ring-1 ring-blue-200/80">
                      {t.evalDocs.customDocBadge}
                    </span>
                  )}
                  {showAllIndustries && doc.industry && (
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                      {t.header.industries[doc.industry as IndustryId] ??
                        doc.industry}
                    </span>
                  )}
                </div>
                <div className="flex shrink-0 items-center gap-3 font-mono text-[11px] text-slate-500">
                  <span>{formatBytes(doc.file_size)}</span>
                  <span className="rounded-md bg-slate-100 px-2 py-0.5 text-slate-700">
                    {doc.chunk_count} {t.evalDocs.chunksUnit}
                  </span>
                </div>
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  );
}
