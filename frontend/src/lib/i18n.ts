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
    historyBtn: string;
    historyTitle: string;
    historyEmpty: string;
    historyMessagesCount: (n: number) => string;
    historyNewSession: string;
    csatHelpfulAria: string;
    csatNotHelpfulAria: string;
    csatThanks: string;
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
    escalateToInboxCta: string;
    escalateToInboxPrompt: string;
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
    allFilter: (n: number) => string;
    pendingFilter: (n: number) => string;
    resolvedFilter: (n: number) => string;
    emptyAll: string;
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
    webhookBtn: string;
    webhookTitle: string;
    webhookSandboxHint: string;
    webhookUrlPlaceholder: string;
    webhookTargetLabel: string;
    webhookSendBtn: string;
    webhookSendingBtn: string;
    webhookSandboxBadge: string;
    webhookLiveBadge: string;
    webhookPayloadLabel: string;
    webhookCopyBtn: string;
    webhookCopiedBtn: string;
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
    viewChunksBtn: string;
    deleteDocBtn: string;
    deletingDocBtn: string;
    chunksModalTitle: (filename: string) => string;
    chunksLoading: string;
    chunksEmpty: string;
    chunksCloseBtn: string;
    chunksCharRange: (start: number, end: number) => string;
    deleteSuccess: (filename: string) => string;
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
    historyBtn: "History",
    historyTitle: "Recent Conversations",
    historyEmpty: "No previous conversations yet.",
    historyMessagesCount: (n) => `${n} ${n === 1 ? "msg" : "msgs"}`,
    historyNewSession: "Start new conversation",
    csatHelpfulAria: "Mark response as helpful",
    csatNotHelpfulAria: "Mark response as not helpful",
    csatThanks: "Thanks for your feedback!",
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
    escalateToInboxCta: "Create ticket & transfer to Inbox",
    escalateToInboxPrompt: "Create ticket and connect me to a human support specialist.",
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
    allFilter: (n) => `All (${n})`,
    pendingFilter: (n) => `Pending (${n})`,
    resolvedFilter: (n) => `Resolved (${n})`,
    emptyAll: "No support tickets yet.",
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
    webhookBtn: "Send Webhook",
    webhookTitle: "Export Ticket Webhook (n8n / CRM / Slack)",
    webhookSandboxHint:
      "Leave URL blank for safe Sandbox simulation, or enter a public HTTPS webhook URL (private/localhost/metadata IPs blocked).",
    webhookUrlPlaceholder: "https://hooks.example.com/webhook/... (optional)",
    webhookTargetLabel: "Target",
    webhookSendBtn: "Dispatch",
    webhookSendingBtn: "Sending…",
    webhookSandboxBadge: "Sandbox Simulated",
    webhookLiveBadge: "Live HTTPS",
    webhookPayloadLabel: "JSON Payload",
    webhookCopyBtn: "Copy JSON",
    webhookCopiedBtn: "Copied",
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
    viewChunksBtn: "View Chunks",
    deleteDocBtn: "Delete",
    deletingDocBtn: "Deleting…",
    chunksModalTitle: (filename) => `Chunks · ${filename}`,
    chunksLoading: "Loading chunks…",
    chunksEmpty: "No chunks available for this document.",
    chunksCloseBtn: "Close",
    chunksCharRange: (start, end) => `chars ${start}–${end}`,
    deleteSuccess: (filename) => `Deleted "${filename}" from your knowledge base.`,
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
    historyBtn: "Lịch sử chat",
    historyTitle: "Phiên hội thoại gần đây",
    historyEmpty: "Chưa có phiên hội thoại nào.",
    historyMessagesCount: (n) => `${n} tin nhắn`,
    historyNewSession: "Tạo phiên chat mới",
    csatHelpfulAria: "Đánh giá câu trả lời hữu ích",
    csatNotHelpfulAria: "Đánh giá câu trả lời chưa hữu ích",
    csatThanks: "Cảm ơn đánh giá của bạn!",
    activeRefPrefix: "Mã",
    guidedFlowBtn: "Thử 3 bước",
    guidedFlowStep1: "Hỏi AI khiếu nại / hoàn tiền",
    guidedFlowStep2: "Mở Hộp thư bấm Duyệt & Gửi",
    guidedFlowStep3: "Bật X-Ray xem trace",
    guidedFlowDismiss: "Ẩn hướng dẫn",
    guidedFlowPromptByIndustry: {
      ecommerce:
        "Đơn hàng ORD-1001 của tôi bị hư hỏng khi nhận và tôi cần hoàn tiền; vui lòng kết nối tôi với nhân viên hỗ trợ.",
      healthcare:
        "Tôi có khiếu nại về khoản phí đồng chi trả của lịch khám APT-2001 và cần hoàn tiền; vui lòng kết nối tôi với nhân viên hỗ trợ.",
      b2b_saas:
        "Chúng tôi có khiếu nại thanh toán cho hóa đơn INV-3001 và cần trao đổi với nhân viên phụ trách thanh toán.",
    },
    emptyTitle: "Chúng tôi có thể hỗ trợ gì hôm nay?",
    emptySubtitle: "Đặt câu hỏi bằng Tiếng Việt hoặc chọn nhanh một gợi ý bên dưới.",
    humanAgentLabel: "Chuyên viên Hỗ trợ",
    humanAgentApprovedBadge: "Đã duyệt",
    inspectingBadge: "Đang soi",
    clickToInspect: "Soi trace",
    insufficientBannerShort: "Thiếu bằng chứng — từ chối an toàn",
    citationsLabel: "Nguồn",
    handoffTitle: "Đã tạo Ticket hỗ trợ",
    handoffReason: "Lý do",
    handoffSummary: "Tóm tắt",
    escalateToInboxCta: "Tạo ticket chuyển nhân viên (Inbox)",
    escalateToInboxPrompt: "Tạo ticket chuyển nhân viên hỗ trợ trực tiếp giúp tôi.",
    agentThinking: "Đang xử lý…",
    inputPlaceholderByIndustry: {
      ecommerce: "Hỏi chính sách đổi trả, tra đơn ORD-1001, hoặc gặp nhân viên…",
      healthcare: "Tra lịch khám APT-2001, hỏi bảo hiểm y tế hoặc đổi lịch…",
      b2b_saas: "Tra hóa đơn INV-3001, hỏi cam kết SLA hoặc nâng cấp seat…",
    },
    sendBtn: "Gửi",
    sampleChipsByIndustry: {
      ecommerce: [
        {
          id: "ec-order",
          label: "Chính sách hoàn tiền & kiểm tra đơn #ORD-1001",
          prompt:
            "Kiểm tra trạng thái đơn hàng ORD-1001 và cho biết chính sách đổi trả hoàn tiền trong 30 ngày.",
        },
        {
          id: "ec-policy",
          label: "Phí vận chuyển & thời gian giao hàng",
          prompt:
            "Phí vận chuyển tiêu chuẩn là bao nhiêu và khi nào được miễn phí giao hàng?",
        },
        {
          id: "ec-handoff",
          label: "Hàng hư hỏng · Gặp nhân viên CSKH",
          prompt:
            "Đơn hàng của tôi bị hư hỏng khi nhận, vui lòng kết nối tôi với nhân viên hỗ trợ.",
        },
      ],
      healthcare: [
        {
          id: "hc-apt",
          label: "Đổi lịch khám #APT-2001",
          prompt:
            "Kiểm tra lịch khám APT-2001 và cho biết chính sách đổi lịch hoặc hủy lịch khám.",
        },
        {
          id: "hc-insurance",
          label: "Bảo hiểm y tế & phí đồng chi trả",
          prompt:
            "Phòng khám NovaCare chấp nhận những gói bảo hiểm y tế nào và phí đồng chi trả bao nhiêu?",
        },
        {
          id: "hc-handoff",
          label: "Khiếu nại phí khám · Gặp CSKH",
          prompt:
            "Tôi có khiếu nại về khoản phí đồng chi trả khám bệnh, vui lòng chuyển tôi gặp nhân viên hỗ trợ.",
        },
      ],
      b2b_saas: [
        {
          id: "saas-inv",
          label: "Tra cứu hóa đơn #INV-3001",
          prompt:
            "Tra cứu hóa đơn INV-3001 và giải thích thời gian ân hạn thanh toán quá hạn.",
        },
        {
          id: "saas-sla",
          label: "Cam kết SLA 99.95% & tín dụng dịch vụ",
          prompt:
            "Cam kết SLA uptime gói Enterprise là bao nhiêu và mức hoàn tín dụng dịch vụ như thế nào?",
        },
        {
          id: "saas-handoff",
          label: "Khiếu nại hóa đơn · Gặp bộ phận thanh toán",
          prompt:
            "Chúng tôi có khiếu nại về hóa đơn INV-3001 và cần trao đổi trực tiếp với nhân viên thanh toán.",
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
    allFilter: (n) => `Tất cả (${n})`,
    pendingFilter: (n) => `Chờ duyệt (${n})`,
    resolvedFilter: (n) => `Đã xử lý (${n})`,
    emptyAll: "Chưa có ticket hỗ trợ nào.",
    emptyPending: "Không có ticket chờ duyệt.",
    emptyResolved: "Chưa có ticket đã xử lý.",
    selectTicketHint: "Chọn một ticket để xem hội thoại và bản nháp AI.",
    conversationTitle: "Hội thoại",
    summaryFallbackTitle: "Tóm tắt ngữ cảnh",
    draftLabel: "Bản nháp AI đề xuất",
    approvedReplyLabel: "Phản hồi đã gửi",
    draftPlaceholder: "Chỉnh sửa nội dung trước khi gửi…",
    citedSourcesTag: (n) => `${n} nguồn`,
    approveSendBtn: "Duyệt & Gửi",
    approvingBtn: "Đang gửi…",
    resolveBtn: "Đánh dấu đã xử lý",
    resolvingBtn: "Đang xử lý…",
    approvedBanner: "Đã gửi phản hồi vào phiên chat khách hàng.",
    resolvedBanner: "Đã đóng ticket.",
    statusPending: "Chờ duyệt",
    statusResolved: "Đã xử lý",
    customerLabel: "Khách hàng",
    aiLabel: "Support Copilot",
    agentLabel: "Nhân viên",
    webhookBtn: "Gửi Webhook",
    webhookTitle: "Xuất Webhook Ticket (n8n / CRM / Slack)",
    webhookSandboxHint:
      "Để trống URL để chạy mô phỏng Sandbox an toàn, hoặc nhập URL HTTPS công khai (tự động chặn IP nội bộ/localhost/metadata).",
    webhookUrlPlaceholder: "https://hooks.example.com/webhook/... (tùy chọn)",
    webhookTargetLabel: "Đích nhận",
    webhookSendBtn: "Gửi Webhook",
    webhookSendingBtn: "Đang gửi…",
    webhookSandboxBadge: "Mô phỏng Sandbox",
    webhookLiveBadge: "HTTPS Thực tế",
    webhookPayloadLabel: "Payload JSON",
    webhookCopyBtn: "Sao chép JSON",
    webhookCopiedBtn: "Đã chép",
  },
  evalDocs: {
    evalTitle: "So sánh Prompt v1 vs v2",
    evalSubtitle: "Đo trên bộ 15 tình huống đánh giá",
    simulateBadBtn: "Mô phỏng Prompt lỗi",
    simulatingBtn: "Đang mô phỏng…",
    colPrompt: "Prompt",
    colLatency: "Độ trễ",
    colCost: "Chi phí / 1K",
    colGate: "Trạng thái Gate",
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
      `Đã nạp "${filename}" (${chunks} đoạn trích) — quay sang tab Chat để hỏi thử ngay.`,
    uploadSuccessCta: "Hỏi ngay ở Chat",
    uploadErrorType: "Chỉ hỗ trợ định dạng .txt, .md và .pdf.",
    uploadErrorSize: "Tệp vượt quá giới hạn tối đa 2 MB.",
    customDocBadge: "Đã tải lên",
    scopeIndustry: (label) => label,
    scopeAll: "Tất cả",
    chunksUnit: "đoạn",
    loadingDocs: "Đang tải tài liệu…",
    noDocs: "Chưa có tài liệu nào.",
    viewChunksBtn: "Xem đoạn trích",
    deleteDocBtn: "Xóa",
    deletingDocBtn: "Đang xóa…",
    chunksModalTitle: (filename) => `Đoạn trích · ${filename}`,
    chunksLoading: "Đang tải các đoạn trích…",
    chunksEmpty: "Tài liệu này chưa có đoạn trích nào.",
    chunksCloseBtn: "Đóng",
    chunksCharRange: (start, end) => `ký tự ${start}–${end}`,
    deleteSuccess: (filename) => `Đã xóa tài liệu "${filename}" khỏi kho tri thức của bạn.`,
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
let memoryLocale: Locale = "vi";

function readClientLocale(): Locale {
  if (typeof window === "undefined") {
    return "vi";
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
  return "vi";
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
