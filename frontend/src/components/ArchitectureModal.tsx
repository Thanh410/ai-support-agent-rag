"use client";

import { useEffect } from "react";
import {
  ArrowRight,
  Cpu,
  Headphones,
  Layers,
  Lock,
  Monitor,
  ShieldCheck,
  Wrench,
  X,
} from "lucide-react";
import { useI18n } from "@/lib/i18n";

interface ArchitectureModalProps {
  open: boolean;
  onClose: () => void;
}

const LAYER_ICONS = [
  Monitor,
  Lock,
  Cpu,
  Wrench,
  ShieldCheck,
  Headphones,
];

const LAYER_ACCENTS = [
  "border-[#BFDBFE] bg-[#EFF6FF] text-[#2563EB]",
  "border-emerald-200 bg-emerald-50 text-emerald-700",
  "border-indigo-200 bg-indigo-50 text-[#4F46E5]",
  "border-[#BFDBFE] bg-[#EFF6FF] text-[#2563EB]",
  "border-amber-200 bg-amber-50 text-amber-700",
  "border-emerald-200 bg-emerald-50 text-emerald-700",
];

export function ArchitectureModal({ open, onClose }: ArchitectureModalProps) {
  const { t } = useI18n();

  useEffect(() => {
    if (!open) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="architecture-modal-title"
      onClick={onClose}
    >
      <div
        className="relative flex max-h-[90vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-[#E2E8F0] bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="flex items-start justify-between gap-4 border-b border-[#E2E8F0] bg-[#F8FAFC] px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#BFDBFE] bg-[#EFF6FF] text-[#2563EB]">
              <Layers className="h-5 w-5" />
            </div>
            <div>
              <h2
                id="architecture-modal-title"
                className="text-base font-semibold tracking-tight text-[#0F172A]"
              >
                {t.architecture.title}
              </h2>
              <p className="mt-0.5 text-xs text-[#64748B]">
                {t.architecture.subtitle}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={t.architecture.close}
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[#E2E8F0] bg-white text-[#475569] transition hover:border-[#CBD5E1] hover:bg-[#F1F5F9] hover:text-[#0F172A]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Modal Body */}
        <div className="thin-scrollbar overflow-y-auto p-6">
          {/* End-to-End Visual Pipeline */}
          <div className="blueprint-grid rounded-xl border border-[#E2E8F0] p-4 sm:p-5">
            <div className="mb-3 flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#475569]">
                {t.architecture.flowTitle}
              </span>
              <span className="rounded-full border border-[#BFDBFE] bg-white px-2.5 py-0.5 font-mono text-[10px] font-medium text-[#2563EB]">
                Client → Auth → Router → Tools/RAG → Guardrails → Handoff
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2 lg:flex-nowrap lg:justify-between">
              {t.architecture.layers.map((layer, index) => {
                const Icon = LAYER_ICONS[index] ?? Layers;
                const accent = LAYER_ACCENTS[index] ?? LAYER_ACCENTS[0];
                const isLast = index === t.architecture.layers.length - 1;
                return (
                  <div
                    key={layer.step}
                    className="flex items-center gap-2 lg:min-w-0 lg:flex-1"
                  >
                    <div className="flex w-full min-w-[132px] flex-col rounded-xl border border-[#E2E8F0] bg-white p-3 shadow-sm">
                      <div className="flex items-center justify-between gap-1.5">
                        <span
                          className={`inline-flex h-7 w-7 items-center justify-center rounded-lg border ${accent}`}
                        >
                          <Icon className="h-3.5 w-3.5" />
                        </span>
                        <span className="font-mono text-[10px] font-semibold text-[#94A3B8]">
                          {layer.step}
                        </span>
                      </div>
                      <div className="mt-2 text-xs font-semibold leading-snug text-[#0F172A]">
                        {layer.name}
                      </div>
                    </div>
                    {!isLast && (
                      <ArrowRight className="hidden h-4 w-4 shrink-0 text-[#2563EB] lg:block" />
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {/* Layer Cards */}
          <div className="mt-5 grid grid-cols-1 gap-3.5 md:grid-cols-2">
            {t.architecture.layers.map((layer, index) => {
              const Icon = LAYER_ICONS[index] ?? Layers;
              const accent = LAYER_ACCENTS[index] ?? LAYER_ACCENTS[0];
              return (
                <div
                  key={layer.step}
                  className="rounded-xl border border-[#E2E8F0] bg-white p-4 transition hover:border-[#CBD5E1]"
                >
                  <div className="flex items-start gap-3">
                    <div
                      className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border ${accent}`}
                    >
                      <Icon className="h-4 w-4" />
                    </div>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-[10px] font-semibold text-[#64748B]">
                          STEP {layer.step}
                        </span>
                        <h3 className="text-sm font-semibold text-[#0F172A]">
                          {layer.name}
                        </h3>
                      </div>
                      <div className="mt-1 font-mono text-[11px] font-medium text-[#4F46E5]">
                        {layer.tech}
                      </div>
                      <p className="mt-1.5 text-xs leading-relaxed text-[#475569]">
                        {layer.summary}
                      </p>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Security & Provider Callouts */}
          <div className="mt-5 grid grid-cols-1 gap-3 md:grid-cols-2">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3.5 text-xs leading-relaxed text-emerald-900">
              <div className="flex items-center gap-1.5 font-semibold text-emerald-800">
                <ShieldCheck className="h-4 w-4 text-[#10B981]" />
                <span>HMAC-SHA256 &amp; Fail-Closed Security</span>
              </div>
              <p className="mt-1 text-emerald-800/90">
                {t.architecture.securityNote}
              </p>
            </div>
            <div className="rounded-xl border border-[#BFDBFE] bg-[#EFF6FF]/70 p-3.5 text-xs leading-relaxed text-[#1E3A8A]">
              <div className="flex items-center gap-1.5 font-semibold text-[#1D4ED8]">
                <Cpu className="h-4 w-4 text-[#2563EB]" />
                <span>Pluggable Local &amp; Cloud AI</span>
              </div>
              <p className="mt-1 text-[#1E3A8A]/90">
                {t.architecture.providersNote}
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
