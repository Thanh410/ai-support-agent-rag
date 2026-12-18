"use client";

import {
  createContext,
  createElement,
  useCallback,
  useContext,
  useMemo,
  useSyncExternalStore,
  type ReactNode,
} from "react";

import type { IndustryId } from "@/types/api";

export type Locale = "en" | "vi";

const LOCALE_STORAGE_KEY = "novatech_ui_locale";

export interface SampleQuestionChip {
  id: string;
  label: string;
  prompt: string;
}

interface Translations {
  header: {
    brandTitle: string;
    industryLabel: string;
    industries: Record<IndustryId, string>;
    tabChat: string;
    tabInbox: string;
    tabEvalDocs: string;
    xrayLabel: string;
    widgetLabel: string;
  };
  chat: {
    newChatBtn: string;
    activeRefPrefix: string;
    guidedFlowBtn: string;
    guidedFlowStep1: string;
    guidedFlowStep2: string;
    guidedFlowStep3: string;
    guidedFlowDismiss: string;
    guidedFlowPromptByIndustry: Record<IndustryId, string>;
    emptyTitle: string;
    emptySubtitle: string;
    humanAgentLabel: string;
    humanAgentApprovedBadge: string;
    inspectingBadge: string;
    clickToInspect: string;
    insufficientBannerShort: string;
    citationsLabel: string;
    handoffTitle: string;
    handoffReason: string;
    handoffSummary: string;
    agentThinking: string;
    inputPlaceholderByIndustry: Record<IndustryId, string>;
    sendBtn: string;
    sampleChipsByIndustry: Record<IndustryId, SampleQuestionChip[]>;
    xrayTitle: string;
    xraySubtitle: string;
    xrayEmptyTitle: string;
    xrayEmptyBody: string;
    sectionSecurity: string;
    hmacVerified: string;
    principalLabel: string;
    tokenProtectedNote: string;
    sectionProvider: string;
    providerUsedLabel: string;
    fallbackBadge: string;
    fallbackFromLabel: string;
    sectionTools: string;
    noToolsExecuted: string;
    argsLabel: string;
    sanitizedPublicMsg: string;
    sectionRag: string;
    insufficientGuardrailTitle: string;
    insufficientGuardrailBody: string;
    noRagNeeded: string;
    thresholdLabel: string;
    aboveThreshold: string;
    belowThreshold: string;
    sectionGuardrails: string;
    guardrailGroundedPass: string;
    guardrailGroundedRefused: string;
    guardrailGroundedToolOnly: string;
    guardrailErrorSanitized: string;
    guardrailErrorSanitizedActive: string;
    guardrailHandoffTriggered: string;
    guardrailHandoffNotNeeded: string;
  };
  inbox: {
    title: string;
    pendingFilter: (n: number) => string;
    resolvedFilter: (n: number) => string;
    emptyPending: string;
    emptyResolved: string;
    selectTicketHint: string;
    conversationTitle: string;
    summaryFallbackTitle: string;
    draftLabel: string;
    approvedReplyLabel: string;
    draftPlaceholder: string;
    citedSourcesTag: (n: number) => string;
    approveSendBtn: string;
    approvingBtn: string;
    resolveBtn: string;
    resolvingBtn: string;
    approvedBanner: string;
    resolvedBanner: string;
    statusPending: string;
    statusResolved: string;
    customerLabel: string;
    aiLabel: string;
    agentLabel: string;
  };
  evalDocs: {
    evalTitle: string;
    evalSubtitle: string;
    simulateBadBtn: string;
    simulatingBtn: string;
    colPrompt: string;
    colLatency: string;
    colCost: string;
    colGate: string;
    promptV1: string;
    promptV2: string;
    promptBroken: string;
    gatePass: string;
    gateBlocked: string;
    blockedAlertTitle: string;
    loadingEval: string;
    docsTitle: string;
    uploadBtn: string;
    uploadingBtn: string;
    dropzoneTitle: string;
    dropzoneActive: string;
    dropzoneHint: (industryLabel: string) => string;
    uploadSuccessChunks: (filename: string, chunks: number) => string;
    uploadSuccessCta: string;
    uploadErrorType: string;
    uploadErrorSize: string;
    customDocBadge: string;
    scopeIndustry: (label: string) => string;
    scopeAll: string;
    chunksUnit: string;
    loadingDocs: string;
    noDocs: string;
  };
  widget: {
    previewTag: string;
    onlineLabel: string;
    greeting: string;
    inputPlaceholder: string;
    footerNote: string;
    launcherAria: string;
    openWidgetLabel: string;
    minimizeAria: string;
    closePreviewAria: string;
  };
}

const EN_TRANSLATIONS: Translations = {
  header: {
    brandTitle: "Support Copilot",
    industryLabel: "Industry",
    industries: {
      ecommerce: "E-Commerce",
      healthcare: "Healthcare",
      b2b_saas: "B2B SaaS",
    },
    tabChat: "Chat",
    tabInbox: "Inbox",
    tabEvalDocs: "Eval & Docs",
    xrayLabel: "X-Ray",
    widgetLabel: "Widget",
  },
  chat: {
    newChatBtn: "New chat",
    activeRefPrefix: "Ref",
    guidedFlowBtn: "Try 3-Step Flow",
    guidedFlowStep1: "Ask refund / complaint",
    guidedFlowStep2: "Open Inbox → Approve & Send",
    guidedFlowStep3: "Toggle X-Ray trace",
    guidedFlowDismiss: "Hide guide",
    guidedFlowPromptByIndustry: {
      ecommerce:
        "My order ORD-1001 arrived damaged and I need a refund; please connect me to a human agent.",
      healthcare:
        "I have a billing dispute on appointment APT-2001 co-pay and need a refund; please connect me to a human representative.",
      b2b_saas:
        "We have a billing dispute on invoice INV-3001 and need a refund review with a human billing manager.",
    },
    emptyTitle: "How can we help today?",
    emptySubtitle: "Ask a question or pick a sample prompt below.",
    humanAgentLabel: "Support Specialist",
    humanAgentApprovedBadge: "Approved",
    inspectingBadge: "Inspecting",
    clickToInspect: "Inspect",
    insufficientBannerShort: "Insufficient evidence — safely refused",
    citationsLabel: "Sources",
    handoffTitle: "Support Ticket Created",
    handoffReason: "Reason",
    handoffSummary: "Summary",
    agentThinking: "Thinking…",
    inputPlaceholderByIndustry: {
      ecommerce: "Ask about policies, check order ORD-1001, or request an agent…",
      healthcare: "Check appointment APT-2001, ask about insurance or telehealth…",
      b2b_saas: "Check invoice INV-3001, ask about SLA credits or seat proration…",
    },
    sendBtn: "Send",
    sampleChipsByIndustry: {
      ecommerce: [
        {
          id: "ec-order",
          label: "Check order ORD-1001",
          prompt: "Check status of order ORD-1001 and remind me of the return window.",
        },
        {
          id: "ec-policy",
          label: "30-day return policy",
          prompt: "What is the 30-day return and refund policy?",
        },
        {
          id: "ec-handoff",
          label: "Damaged package handoff",
          prompt: "My package arrived damaged, please connect me to a human agent.",
        },
      ],
      healthcare: [
        {
          id: "hc-apt",
          label: "Check appointment APT-2001",
          prompt: "Check appointment APT-2001 and what I need to bring.",
        },
        {
          id: "hc-insurance",
          label: "Insurance & co-pay",
          prompt: "Which health insurance plans does NovaCare Clinic accept and what is the co-pay?",
        },
        {
          id: "hc-handoff",
          label: "Co-pay billing dispute",
          prompt: "I have a billing dispute on my clinic co-pay, please transfer me to a human representative.",
        },
      ],
      b2b_saas: [
        {
          id: "saas-inv",
          label: "Check invoice INV-3001",
          prompt: "Check invoice INV-3001 and explain the overdue grace period.",
        },
        {
          id: "saas-sla",
          label: "99.95% SLA & credits",
          prompt: "What is the Enterprise uptime SLA guarantee and service credit tier?",
        },
        {
          id: "saas-handoff",
          label: "Escalate billing dispute",
          prompt: "We have a billing dispute on INV-3001 and need to talk to a human billing manager.",
        },
      ],
    },
    xrayTitle: "Live Execution Trace",
    xraySubtitle: "X-Ray",
    xrayEmptyTitle: "No turn selected",
    xrayEmptyBody:
      "Send a message to inspect HMAC-SHA256 verification, tool latency, RAG scores, and guardrails.",
    sectionSecurity: "Security & Auth",
    hmacVerified: "HMAC-SHA256 Verified",
    principalLabel: "principal_id",
    tokenProtectedNote: "Bearer token redacted from UI",
    sectionProvider: "AI Provider & Fallback",
    providerUsedLabel: "Active provider",
    fallbackBadge: "Auto-Fallback",
    fallbackFromLabel: "Recovered from",
    sectionTools: "Tool Execution",
    noToolsExecuted: "No tools invoked.",
    argsLabel: "args",
    sanitizedPublicMsg: "Sanitized message",
    sectionRag: "RAG Grounding",
    insufficientGuardrailTitle: "Insufficient Evidence Guardrail",
    insufficientGuardrailBody:
      "Top cosine similarity fell below 0.22. Refused safely without fabrication.",
    noRagNeeded: "RAG retrieval not used for this turn.",
    thresholdLabel: "Threshold 0.22",
    aboveThreshold: "PASS ≥ 0.22",
    belowThreshold: "BELOW 0.22",
    sectionGuardrails: "Guardrails",
    guardrailGroundedPass: "Grounded: Pass",
    guardrailGroundedRefused: "Grounded: Refused",
    guardrailGroundedToolOnly: "Grounded: Tool-Only",
    guardrailErrorSanitized: "Error Sanitized",
    guardrailErrorSanitizedActive: "Error Sanitized (Isolated)",
    guardrailHandoffTriggered: "Handoff: Triggered",
    guardrailHandoffNotNeeded: "Handoff: None",
  },
  inbox: {
    title: "Inbox",
    pendingFilter: (n) => `Pending (${n})`,
    resolvedFilter: (n) => `Resolved (${n})`,
    emptyPending: "No pending tickets.",
    emptyResolved: "No resolved tickets.",
    selectTicketHint: "Select a ticket to view the conversation and draft reply.",
    conversationTitle: "Conversation",
    summaryFallbackTitle: "Context Summary",
    draftLabel: "AI Draft Reply",
    approvedReplyLabel: "Sent Reply",
    draftPlaceholder: "Edit the reply before sending…",
    citedSourcesTag: (n) => `${n} ${n === 1 ? "source" : "sources"}`,
    approveSendBtn: "Approve & Send",
    approvingBtn: "Sending…",
    resolveBtn: "Resolve",
    resolvingBtn: "Resolving…",
    approvedBanner: "Reply sent to customer chat.",
    resolvedBanner: "Ticket resolved.",
    statusPending: "Pending",
    statusResolved: "Resolved",
    customerLabel: "Customer",
    aiLabel: "Support Copilot",
    agentLabel: "Agent",
  },
  evalDocs: {
    evalTitle: "Prompt v1 vs v2 Comparison",
    evalSubtitle: "Measured across the 15-case evaluation dataset",
    simulateBadBtn: "Simulate Bad Prompt",
    simulatingBtn: "Simulating…",
    colPrompt: "Prompt",
    colLatency: "Latency",
    colCost: "Cost / 1K",
    colGate: "Gate Status",
    promptV1: "v1 Baseline",
    promptV2: "v2 Strict Grounded",
    promptBroken: "v2 Broken (Simulated)",
    gatePass: "PASS",
    gateBlocked: "BLOCKED",
    blockedAlertTitle: "Regression Gate Blocked Deployment",
    loadingEval: "Loading evaluation metrics…",
    docsTitle: "Knowledge Base",
    uploadBtn: "Upload",
    uploadingBtn: "Uploading…",
    dropzoneTitle: "Drop .txt, .md, or .pdf here, or click to upload",
    dropzoneActive: "Drop file to index into knowledge base",
    dropzoneHint: (industryLabel) =>
      `Max 2 MB · Indexed into ${industryLabel} (isolated to your session)`,
    uploadSuccessChunks: (filename, chunks) =>
      `Indexed "${filename}" (${chunks} ${chunks === 1 ? "chunk" : "chunks"}) — ready to query in Chat.`,
    uploadSuccessCta: "Ask in Chat",
    uploadErrorType: "Unsupported file type. Please upload .txt, .md, or .pdf.",
    uploadErrorSize: "File exceeds the 2 MB upload limit.",
    customDocBadge: "Uploaded",
    scopeIndustry: (label) => label,
    scopeAll: "All",
    chunksUnit: "chunks",
    loadingDocs: "Loading documents…",
    noDocs: "No documents indexed yet.",
  },
  widget: {
    previewTag: "Website Preview",
    onlineLabel: "Online",
    greeting: "Hi! Ask about orders, policies, or request a specialist.",
    inputPlaceholder: "Type a message…",
    footerNote: "Embedded widget preview · Live session API",
    launcherAria: "Toggle website chat widget preview",
    openWidgetLabel: "Chat with us",
    minimizeAria: "Minimize widget",
    closePreviewAria: "Exit widget preview",
  },
};

const VI_TRANSLATIONS: Translations = {
  header: {
    brandTitle: "Support Copilot",
    industryLabel: "Ngành",
    industries: {
      ecommerce: "E-Commerce",
      healthcare: "Healthcare",
      b2b_saas: "B2B SaaS",
    },
    tabChat: "Chat",
    tabInbox: "Hộp thư",
    tabEvalDocs: "Eval & Tài liệu",
    xrayLabel: "X-Ray",
    widgetLabel: "Widget",
  },
  chat: {
    newChatBtn: "Phiên mới",
    activeRefPrefix: "Mã",
    guidedFlowBtn: "Thử 3 bước",
    guidedFlowStep1: "Hỏi AI khiếu nại / hoàn tiền",
    guidedFlowStep2: "Mở Inbox bấm Approve & Send",
    guidedFlowStep3: "Bật X-Ray xem trace",
    guidedFlowDismiss: "Ẩn hướng dẫn",
    guidedFlowPromptByIndustry: {
      ecommerce:
        "My order ORD-1001 arrived damaged and I need a refund; please connect me to a human agent.",
      healthcare:
        "I have a billing dispute on appointment APT-2001 co-pay and need a refund; please connect me to a human representative.",
      b2b_saas:
        "We have a billing dispute on invoice INV-3001 and need a refund review with a human billing manager.",
    },
    emptyTitle: "Chúng tôi có thể hỗ trợ gì hôm nay?",
    emptySubtitle: "Đặt câu hỏi hoặc chọn nhanh một gợi ý bên dưới.",
    humanAgentLabel: "Chuyên viên Hỗ trợ",
    humanAgentApprovedBadge: "Đã duyệt",
    inspectingBadge: "Đang soi",
    clickToInspect: "Soi trace",
    insufficientBannerShort: "Thiếu bằng chứng — từ chối an toàn",
    citationsLabel: "Nguồn",
    handoffTitle: "Đã tạo Ticket hỗ trợ",
    handoffReason: "Lý do",
    handoffSummary: "Tóm tắt",
    agentThinking: "Đang xử lý…",
    inputPlaceholderByIndustry: {
      ecommerce: "Hỏi chính sách, tra đơn ORD-1001, hoặc gặp nhân viên…",
      healthcare: "Tra lịch APT-2001, hỏi bảo hiểm y tế hoặc khám từ xa…",
      b2b_saas: "Tra hóa đơn INV-3001, hỏi SLA credits hoặc nâng cấp seat…",
    },
    sendBtn: "Gửi",
    sampleChipsByIndustry: {
      ecommerce: [
        {
          id: "ec-order",
          label: "Tra đơn ORD-1001",
          prompt: "Check status of order ORD-1001 and remind me of the return window.",
        },
        {
          id: "ec-policy",
          label: "Chính sách đổi trả 30 ngày",
          prompt: "What is the 30-day return and refund policy?",
        },
        {
          id: "ec-handoff",
          label: "Hàng hư hỏng · Gặp CSKH",
          prompt: "My package arrived damaged, please connect me to a human agent.",
        },
      ],
      healthcare: [
        {
          id: "hc-apt",
          label: "Tra lịch khám APT-2001",
          prompt: "Check appointment APT-2001 and what I need to bring.",
        },
        {
          id: "hc-insurance",
          label: "Bảo hiểm & đồng chi trả",
          prompt: "Which health insurance plans does NovaCare Clinic accept and what is the co-pay?",
        },
        {
          id: "hc-handoff",
          label: "Khiếu nại phí co-pay",
          prompt: "I have a billing dispute on my clinic co-pay, please transfer me to a human representative.",
        },
      ],
      b2b_saas: [
        {
          id: "saas-inv",
          label: "Tra hóa đơn INV-3001",
          prompt: "Check invoice INV-3001 and explain the overdue grace period.",
        },
        {
          id: "saas-sla",
          label: "Cam kết SLA 99.95%",
          prompt: "What is the Enterprise uptime SLA guarantee and service credit tier?",
        },
        {
          id: "saas-handoff",
          label: "Chuyển bộ phận thanh toán",
          prompt: "We have a billing dispute on INV-3001 and need to talk to a human billing manager.",
        },
      ],
    },
    xrayTitle: "Dấu vết thực thi",
    xraySubtitle: "X-Ray",
    xrayEmptyTitle: "Chưa chọn lượt trả lời",
    xrayEmptyBody:
      "Gửi tin nhắn để xem xác thực HMAC-SHA256, độ trễ tool, điểm RAG và guardrails.",
    sectionSecurity: "Bảo mật & Xác thực",
    hmacVerified: "HMAC-SHA256 Verified",
    principalLabel: "principal_id",
    tokenProtectedNote: "Bearer token được ẩn khỏi UI",
    sectionProvider: "Nhà cung cấp AI & Fallback",
    providerUsedLabel: "Provider đang dùng",
    fallbackBadge: "Auto-Fallback",
    fallbackFromLabel: "Chuyển từ",
    sectionTools: "Thực thi Tool",
    noToolsExecuted: "Không gọi tool ngoài.",
    argsLabel: "tham số",
    sanitizedPublicMsg: "Thông báo đã làm sạch",
    sectionRag: "Cơ sở RAG",
    insufficientGuardrailTitle: "Guardrail thiếu bằng chứng",
    insufficientGuardrailBody:
      "Điểm similarity cao nhất dưới ngưỡng 0.22. Hệ thống từ chối an toàn.",
    noRagNeeded: "Lượt này không truy xuất RAG.",
    thresholdLabel: "Ngưỡng 0.22",
    aboveThreshold: "ĐẠT ≥ 0.22",
    belowThreshold: "DƯỚI 0.22",
    sectionGuardrails: "Guardrails",
    guardrailGroundedPass: "Grounded: Đạt",
    guardrailGroundedRefused: "Grounded: Từ chối",
    guardrailGroundedToolOnly: "Grounded: Tool-Only",
    guardrailErrorSanitized: "Lỗi đã làm sạch",
    guardrailErrorSanitizedActive: "Lỗi đã làm sạch (Cô lập)",
    guardrailHandoffTriggered: "Handoff: Đã mở",
    guardrailHandoffNotNeeded: "Handoff: Không cần",
  },
  inbox: {
    title: "Hộp thư",
    pendingFilter: (n) => `Chờ xử lý (${n})`,
    resolvedFilter: (n) => `Đã xong (${n})`,
    emptyPending: "Không có ticket chờ xử lý.",
    emptyResolved: "Chưa có ticket đã xử lý.",
    selectTicketHint: "Chọn một ticket để xem hội thoại và bản nháp AI.",
    conversationTitle: "Hội thoại",
    summaryFallbackTitle: "Tóm tắt ngữ cảnh",
    draftLabel: "AI Draft Reply",
    approvedReplyLabel: "Phản hồi đã gửi",
    draftPlaceholder: "Chỉnh sửa nội dung trước khi gửi…",
    citedSourcesTag: (n) => `${n} nguồn`,
    approveSendBtn: "Approve & Send",
    approvingBtn: "Đang gửi…",
    resolveBtn: "Resolve",
    resolvingBtn: "Đang xử lý…",
    approvedBanner: "Đã gửi phản hồi vào phiên chat khách hàng.",
    resolvedBanner: "Đã đóng ticket.",
    statusPending: "Chờ xử lý",
    statusResolved: "Đã xử lý",
    customerLabel: "Khách hàng",
    aiLabel: "Support Copilot",
    agentLabel: "Nhân viên",
  },
  evalDocs: {
    evalTitle: "So sánh Prompt v1 vs v2",
    evalSubtitle: "Đo trên bộ 15 tình huống đánh giá",
    simulateBadBtn: "Simulate Bad Prompt",
    simulatingBtn: "Đang mô phỏng…",
    colPrompt: "Prompt",
    colLatency: "Latency",
    colCost: "Cost / 1K",
    colGate: "Gate Status",
    promptV1: "v1 Baseline",
    promptV2: "v2 Strict Grounded",
    promptBroken: "v2 Broken (Mô phỏng)",
    gatePass: "PASS",
    gateBlocked: "BLOCKED",
    blockedAlertTitle: "Cổng Regression đã chặn Deploy",
    loadingEval: "Đang tải dữ liệu đánh giá…",
    docsTitle: "Kho tri thức",
    uploadBtn: "Tải lên",
    uploadingBtn: "Đang tải…",
    dropzoneTitle: "Kéo thả tệp .txt, .md, .pdf vào đây hoặc bấm để chọn",
    dropzoneActive: "Thả tệp để nạp ngay vào kho tri thức",
    dropzoneHint: (industryLabel) =>
      `Tối đa 2 MB · Nạp vào ngành ${industryLabel} (cô lập theo phiên của bạn)`,
    uploadSuccessChunks: (filename, chunks) =>
      `Đã nạp "${filename}" (${chunks} chunks) — quay sang tab Chat để hỏi thử ngay.`,
    uploadSuccessCta: "Hỏi ngay ở Chat",
    uploadErrorType: "Chỉ hỗ trợ định dạng .txt, .md và .pdf.",
    uploadErrorSize: "Tệp vượt quá giới hạn tối đa 2 MB.",
    customDocBadge: "Đã tải lên",
    scopeIndustry: (label) => label,
    scopeAll: "Tất cả",
    chunksUnit: "chunks",
    loadingDocs: "Đang tải tài liệu…",
    noDocs: "Chưa có tài liệu nào.",
  },
  widget: {
    previewTag: "Xem trước nhúng",
    onlineLabel: "Trực tuyến",
    greeting: "Xin chào! Hỏi về đơn hàng, chính sách hoặc kết nối chuyên viên.",
    inputPlaceholder: "Nhập tin nhắn…",
    footerNote: "Xem trước bong bóng chat nhúng · Cùng Session API",
    launcherAria: "Bật/tắt xem trước bong bóng chat nhúng website",
    openWidgetLabel: "Chat hỗ trợ",
    minimizeAria: "Thu gọn",
    closePreviewAria: "Tắt xem trước Widget",
  },
};

const DICTIONARIES: Record<Locale, Translations> = {
  en: EN_TRANSLATIONS,
  vi: VI_TRANSLATIONS,
};

interface LocaleContextValue {
  locale: Locale;
  setLocale: (next: Locale) => void;
  t: Translations;
}

const LocaleContext = createContext<LocaleContextValue | null>(null);

const localeListeners = new Set<() => void>();
let memoryLocale: Locale = "en";

function readClientLocale(): Locale {
  if (typeof window === "undefined") {
    return "en";
  }
  try {
    const saved = window.localStorage.getItem(LOCALE_STORAGE_KEY);
    if (saved === "en" || saved === "vi") {
      memoryLocale = saved;
      return saved;
    }
  } catch {
    // Fallback to in-memory locale when localStorage is unavailable.
  }
  return memoryLocale;
}

function subscribeLocale(listener: () => void): () => void {
  localeListeners.add(listener);
  if (typeof window !== "undefined") {
    const onStorage = (event: StorageEvent) => {
      if (event.key === LOCALE_STORAGE_KEY) {
        listener();
      }
    };
    window.addEventListener("storage", onStorage);
    return () => {
      localeListeners.delete(listener);
      window.removeEventListener("storage", onStorage);
    };
  }
  return () => {
    localeListeners.delete(listener);
  };
}

function getServerLocale(): Locale {
  return "en";
}

export function LocaleProvider({ children }: { children: ReactNode }) {
  const locale = useSyncExternalStore(
    subscribeLocale,
    readClientLocale,
    getServerLocale
  );

  const setLocale = useCallback((next: Locale) => {
    memoryLocale = next;
    if (typeof window !== "undefined") {
      try {
        window.localStorage.setItem(LOCALE_STORAGE_KEY, next);
      } catch {
        // Ignore storage errors.
      }
    }
    localeListeners.forEach((listener) => listener());
  }, []);

  const value = useMemo<LocaleContextValue>(
    () => ({
      locale,
      setLocale,
      t: DICTIONARIES[locale],
    }),
    [locale, setLocale]
  );

  return createElement(LocaleContext.Provider, { value }, children);
}

export function useI18n(): LocaleContextValue {
  const ctx = useContext(LocaleContext);
  if (!ctx) {
    throw new Error("useI18n must be used within a LocaleProvider");
  }
  return ctx;
}
