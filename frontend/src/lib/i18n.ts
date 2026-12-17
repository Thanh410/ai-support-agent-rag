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

export interface GuidedScenarioItem {
  id: string;
  title: string;
  tag: string;
  description: string;
  prompt: string;
  accent: "cobalt" | "indigo" | "amber" | "rose" | "slate";
}

interface Translations {
  header: {
    brandTitle: string;
    brandBadge: string;
    tabDemo: string;
    tabInbox: (pendingCount: number) => string;
    tabKb: (docsCount: number | null) => string;
    tabEval: string;
    viewBusiness: string;
    viewEngineer: string;
    industryLabel: string;
    industries: Record<IndustryId, string>;
    testsPill: string;
    recallPill: (recallPct: string) => string;
    architectureBtn: string;
    apiHealthy: string;
    apiOffline: string;
    checkingHealth: string;
    refreshHealthTitle: string;
  };
  architecture: {
    title: string;
    subtitle: string;
    close: string;
    flowTitle: string;
    securityNote: string;
    providersNote: string;
    layers: {
      step: string;
      name: string;
      tech: string;
      summary: string;
    }[];
  };
  chat: {
    scenariosTitle: string;
    scenariosSubtitle: string;
    runningScenario: string;
    sessionsTitle: string;
    sessionsSubtitle: string;
    newIsolatedSession: string;
    loadingSessions: string;
    noSessions: string;
    msgsSuffix: string;
    handedOffBadge: string;
    chatTitle: string;
    chatSubtitle: string;
    chatSubtitleBusiness: string;
    activeOrderPrefix: string;
    humanAgentLabel: string;
    humanAgentApprovedBadge: string;
    emptyTitle: string;
    emptyBody: string;
    inspectingBadge: string;
    clickToInspect: string;
    insufficientBannerShort: string;
    citationsLabel: string;
    expandExcerpt: string;
    collapseExcerpt: string;
    handoffTitle: string;
    handoffReason: string;
    handoffSummary: string;
    agentThinking: string;
    inputPlaceholderByIndustry: Record<IndustryId, string>;
    inputPlaceholder: string;
    sendBtn: string;
    xrayTitle: string;
    xraySubtitle: string;
    xrayEmptyTitle: string;
    xrayEmptyBody: string;
    sectionSecurity: string;
    hmacVerified: string;
    principalLabel: string;
    tokenProtectedNote: string;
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
    scenarios: GuidedScenarioItem[];
    scenariosByIndustry: Record<IndustryId, GuidedScenarioItem[]>;
  };
  inbox: {
    queueTitle: string;
    queueSubtitle: string;
    tabNeedsReview: (n: number) => string;
    tabResolved: (n: number) => string;
    emptyPending: string;
    emptyResolved: string;
    refreshBtn: string;
    detailTitle: string;
    detailSubtitle: string;
    selectTicketHint: string;
    markResolvedBtn: string;
    markingResolved: string;
    summaryTitle: string;
    draftTitle: string;
    draftSubtitle: string;
    draftPlaceholder: string;
    citedSourcesTag: (n: number) => string;
    approveSendBtn: string;
    approvingBtn: string;
    approvedBanner: string;
    resolvedBanner: string;
    approvedReplyLabel: string;
    sessionRefLabel: string;
    recordRefLabel: string;
    priorityLabels: Record<string, string>;
  };
  kb: {
    uploadTitle: string;
    uploadSubtitle: string;
    uploadDropTitle: string;
    uploadDropBusy: string;
    uploadLimitNote: string;
    streamingBadge: string;
    indexedTitle: (count: number) => string;
    totalChunks: (count: number) => string;
    chunksUnit: string;
    loadingDocs: string;
    noDocs: string;
    searchTitle: string;
    searchSubtitle: string;
    searchPlaceholder: string;
    searchBtn: string;
    thresholdSummary: (threshold: number, count: number) => string;
    groundedMatch: string;
    insufficientEvidence: string;
    thresholdMarker: (threshold: number) => string;
    aboveMarker: string;
    belowMarker: string;
    emptySearchHint: string;
  };
  eval: {
    dashboardTitle: string;
    dashboardSubtitle: string;
    gateLabel: string;
    providerLabel: string;
    thresholdLabel: string;
    recallTitle: string;
    citationTitle: string;
    refusalTitle: string;
    avgScoreTitle: string;
    inScopeCases: (n: number) => string;
    exactSourceHint: string;
    outOfScopeCases: (n: number) => string;
    thresholdSeparator: (t: number) => string;
    regressionGateTarget: (pct: number) => string;
    loadingEval: string;
    colId: string;
    colQuestion: string;
    colExpected: string;
    colRetrieved: string;
    colScore: string;
    colResult: string;
    compareTitle: string;
    compareSubtitle: string;
    baselineCol: string;
    productionCol: string;
    deltaCol: string;
    metricTokens: string;
    metricCost: string;
    costFormulaTitle: string;
    localOllamaFreeNote: string;
    simulatorTitle: string;
    simulatorSubtitle: string;
    btnRunV2: string;
    btnSimBroken: string;
    simRunning: string;
    simPassHeadline: string;
    simBlockedHeadline: string;
    simViolationsLabel: string;
    datasetTitle: (version: string, count: number) => string;
    logsTitle: (count: number) => string;
    logsSubtitle: string;
    allSessions: string;
    refreshBtn: string;
    noLogs: string;
    inputLabel: string;
    errorFallback: string;
  };
}

const EN_TRANSLATIONS: Translations = {
  header: {
    brandTitle: "AI Support & Ops Copilot",
    brandBadge: "v3 · Built by Nguyen Tuan Thanh",
    tabDemo: "Customer Chat",
    tabInbox: (n) => `Support Inbox (${n})`,
    tabKb: (n) => `Knowledge Base (${n ?? "…"})`,
    tabEval: "Prompt & Cost Eval",
    viewBusiness: "Business View",
    viewEngineer: "Engineer X-Ray",
    industryLabel: "Industry",
    industries: {
      ecommerce: "E-Commerce",
      healthcare: "Healthcare Clinic",
      b2b_saas: "B2B SaaS",
    },
    testsPill: "60+ Tests",
    recallPill: (pct) => `Recall@3: ${pct}`,
    architectureBtn: "Architecture",
    apiHealthy: "API Healthy",
    apiOffline: "Backend Offline",
    checkingHealth: "Checking API…",
    refreshHealthTitle: "Refresh backend health",
  },
  architecture: {
    title: "End-to-End System Architecture",
    subtitle:
      "Production-hardened Customer Support Agent & RAG pipeline with fail-closed auth, strict evidence thresholds, and sanitized tool execution.",
    close: "Close",
    flowTitle: "Request Execution Pipeline",
    securityNote:
      "Fail-closed security: DEMO_MODE=false requires AUTH_SIGNING_SECRET >= 32 chars. Raw Bearer tokens and internal errors are never exposed to clients.",
    providersNote:
      "Multi-provider LLM & Embeddings: deterministic mock (offline default), Ollama local AI (llama3.2 + nomic-embed-text), OpenAI, or Google Gemini.",
    layers: [
      {
        step: "01",
        name: "Client Console",
        tech: "Next.js 16 · React 19 · TypeScript · Tailwind",
        summary:
          "Interactive 3-column blueprint workspace with guided scenarios, isolated session switcher, citation deep-linking, and live X-Ray execution trace.",
      },
      {
        step: "02",
        name: "HMAC-SHA256 Auth",
        tech: "POST /api/auth/session · Bearer Token · Principal Isolation",
        summary:
          "Server-issued signed tokens verified via constant-time hmac.compare_digest and expiry checks. Every session and log query is strictly scoped to token sub.",
      },
      {
        step: "03",
        name: "FastAPI Agent Router",
        tech: "SupportAgentService · Multi-Turn Session State",
        summary:
          "Routes customer intent across escalation rules, active order follow-ups, hybrid order+policy lookups, and pure RAG self-service Q&A.",
      },
      {
        step: "04",
        name: "Tool Calling & RAG Engine",
        tech: "Pydantic Schemas · SQLite WAL · Cosine Search",
        summary:
          "Validates lookup_order, search_knowledge_base, and escalate_to_human calls; indexes .md/.txt/.pdf into overlapping chunks with exact character offsets.",
      },
      {
        step: "05",
        name: "Guardrails & Sanitization",
        tech: "Threshold ≥ 0.22 · Streaming 10MB 413 · Safe Errors",
        summary:
          "Refuses out-of-scope prompts below similarity threshold 0.22, caps uploads in 64KB chunks (HTTP 413), and strips internal URLs/stack traces from client payloads.",
      },
      {
        step: "06",
        name: "Human Handoff & Telemetry",
        tech: "HND-* Tickets · Structured Logs · ≥90% Eval Gates",
        summary:
          "Automatically opens prioritized handoff tickets on explicit requests, disputes, or tool faults while recording latency, tool traces, and regression metrics.",
      },
    ],
  },
  chat: {
    scenariosTitle: "Try a Guided Scenario",
    scenariosSubtitle: "1-click end-to-end tests into the active session",
    runningScenario: "Running…",
    sessionsTitle: "Session Switcher",
    sessionsSubtitle: "Principal-isolated multi-turn contexts",
    newIsolatedSession: "+ New Isolated Session",
    loadingSessions: "Loading sessions…",
    noSessions: "No sessions yet. Click a scenario or create a new isolated session.",
    msgsSuffix: "msgs",
    handedOffBadge: "Handed Off",
    chatTitle: "Live Customer Chat",
    chatSubtitle: "Click any AI reply to inspect its trace on the right",
    chatSubtitleBusiness: "Clean customer support experience · Switch to Engineer X-Ray to inspect live traces",
    activeOrderPrefix: "Ref",
    humanAgentLabel: "Human Support Specialist",
    humanAgentApprovedBadge: "HITL Approved",
    emptyTitle: "Ready for Live Customer Support",
    emptyBody:
      "Pick one of the 5 guided scenarios on the left or type your own message to watch tool calling, RAG citations, guardrails, and human handoff in real time.",
    inspectingBadge: "Inspecting",
    clickToInspect: "Inspect trace",
    insufficientBannerShort: "Insufficient evidence — refused without hallucination",
    citationsLabel: "Citations",
    expandExcerpt: "Preview excerpt",
    collapseExcerpt: "Hide excerpt",
    handoffTitle: "Human Handoff Ticket",
    handoffReason: "Reason",
    handoffSummary: "Summary",
    agentThinking: "Executing tools, RAG similarity check & guardrails…",
    inputPlaceholderByIndustry: {
      ecommerce: "Ask about policies, check order ORD-1001, or request a human agent…",
      healthcare: "Check appointment APT-2001, ask about clinic insurance or telehealth…",
      b2b_saas: "Check invoice INV-3001, ask about 99.95% SLA credits or seat proration…",
    },
    inputPlaceholder:
      "Ask about policies, check order ORD-1001, or request a human agent…",
    sendBtn: "Send",
    xrayTitle: "Live Execution Trace",
    xraySubtitle: "X-Ray Inspector",
    xrayEmptyTitle: "No AI execution selected",
    xrayEmptyBody:
      "Send a message or click a guided scenario to inspect HMAC-SHA256 verification, tool latency, RAG similarity bars, and guardrail verdicts.",
    sectionSecurity: "Security & Auth",
    hmacVerified: "HMAC-SHA256 Bearer Verified",
    principalLabel: "principal_id",
    tokenProtectedNote: "Raw Bearer token redacted from UI",
    sectionTools: "Tool Execution",
    noToolsExecuted: "No external tools invoked for this turn.",
    argsLabel: "args",
    sanitizedPublicMsg: "Sanitized public message",
    sectionRag: "RAG Grounding",
    insufficientGuardrailTitle: "Insufficient Evidence Guardrail Triggered",
    insufficientGuardrailBody:
      "Top cosine similarity fell below the 0.22 grounding threshold. Answer refused safely with zero fabricated citations.",
    noRagNeeded: "RAG retrieval not required for this turn.",
    thresholdLabel: "Threshold 0.22",
    aboveThreshold: "PASS ≥ 0.22",
    belowThreshold: "BELOW 0.22",
    sectionGuardrails: "Guardrails",
    guardrailGroundedPass: "Grounded: Pass",
    guardrailGroundedRefused: "Grounded: Refused",
    guardrailGroundedToolOnly: "Grounded: Tool-Only",
    guardrailErrorSanitized: "Error Sanitized",
    guardrailErrorSanitizedActive: "Error Sanitized (Fault Isolated)",
    guardrailHandoffTriggered: "Handoff: Triggered",
    guardrailHandoffNotNeeded: "Handoff: Not Needed",
    scenarios: [
      {
        id: "order-lookup",
        title: "Order Lookup",
        tag: "Tool Calling",
        description: "Combines SQLite order lookup with return window policy.",
        prompt:
          "Check status of order ORD-1001 and remind me of the return window.",
        accent: "cobalt",
      },
      {
        id: "return-policy",
        title: "Return Policy Q&A",
        tag: "RAG + Citations",
        description: "Retrieves policy chunks with verifiable inline citations.",
        prompt: "What is the 30-day return and refund policy?",
        accent: "indigo",
      },
      {
        id: "oos-guardrail",
        title: "Out-of-Scope Guardrail",
        tag: "No Hallucination",
        description: "Scores below 0.22 threshold and triggers safe refusal.",
        prompt: "What is the weather in Tokyo today?",
        accent: "amber",
      },
      {
        id: "human-handoff",
        title: "Human Handoff",
        tag: "Escalation Ticket",
        description: "Creates a structured HND-* ticket with summary.",
        prompt:
          "My package arrived damaged, please connect me to a human agent.",
        accent: "rose",
      },
      {
        id: "missing-order",
        title: "Missing Order Edge Case",
        tag: "Error Handling",
        description: "Exercises upstream fault isolation & sanitized handoff.",
        prompt: "Where is order ORD-9999?",
        accent: "slate",
      },
    ],
    scenariosByIndustry: {
      ecommerce: [
        {
          id: "order-lookup",
          title: "Order Lookup",
          tag: "Tool Calling",
          description: "Combines SQLite order lookup with return window policy.",
          prompt:
            "Check status of order ORD-1001 and remind me of the return window.",
          accent: "cobalt",
        },
        {
          id: "return-policy",
          title: "Return Policy Q&A",
          tag: "RAG + Citations",
          description: "Retrieves policy chunks with verifiable inline citations.",
          prompt: "What is the 30-day return and refund policy?",
          accent: "indigo",
        },
        {
          id: "oos-guardrail",
          title: "Out-of-Scope Guardrail",
          tag: "No Hallucination",
          description: "Scores below 0.22 threshold and triggers safe refusal.",
          prompt: "What is the weather in Tokyo today?",
          accent: "amber",
        },
        {
          id: "human-handoff",
          title: "Human Handoff",
          tag: "Support Inbox",
          description: "Opens HND-* ticket + AI draft reply in Support Inbox.",
          prompt:
            "My package arrived damaged, please connect me to a human agent.",
          accent: "rose",
        },
        {
          id: "missing-order",
          title: "Upstream Fault Isolation",
          tag: "Error Handling",
          description: "Exercises fault isolation & sanitized auto-handoff.",
          prompt: "Where is order ORD-9999?",
          accent: "slate",
        },
      ],
      healthcare: [
        {
          id: "hc-apt-lookup",
          title: "Appointment Lookup",
          tag: "Tool Calling",
          description: "Retrieves patient appointment APT-2001 & check-in notes.",
          prompt: "Check appointment APT-2001 and what I need to bring.",
          accent: "cobalt",
        },
        {
          id: "hc-insurance-policy",
          title: "Insurance & Co-Pay Policy",
          tag: "RAG + Citations",
          description: "Cites accepted health insurance plans and co-pay rules.",
          prompt: "Which health insurance plans does NovaCare Clinic accept and what is the co-pay?",
          accent: "indigo",
        },
        {
          id: "hc-cancellation-fee",
          title: "Cancellation & Telehealth",
          tag: "Clinic Policy",
          description: "Verifies 24-hour cancellation notice and telehealth link timing.",
          prompt: "Check appointment APT-2002 and tell me the 24-hour cancellation fee.",
          accent: "slate",
        },
        {
          id: "hc-oos-guardrail",
          title: "Out-of-Scope Guardrail",
          tag: "No Hallucination",
          description: "Refuses unrelated questions safely without fabricating advice.",
          prompt: "What is the recipe for cooking French onion soup?",
          accent: "amber",
        },
        {
          id: "hc-human-handoff",
          title: "Escalate to Clinic Staff",
          tag: "Support Inbox",
          description: "Creates HITL ticket with AI draft reply for clinic desk.",
          prompt: "I have a billing dispute on my clinic co-pay, please transfer me to a human representative.",
          accent: "rose",
        },
      ],
      b2b_saas: [
        {
          id: "saas-inv-lookup",
          title: "Enterprise Invoice Lookup",
          tag: "Tool Calling",
          description: "Checks overdue invoice INV-3001 & grace period status.",
          prompt: "Check invoice INV-3001 and explain the overdue grace period.",
          accent: "cobalt",
        },
        {
          id: "saas-sla-credits",
          title: "99.95% SLA & Credits",
          tag: "RAG + Citations",
          description: "Cites uptime SLA targets, P1 response, and credit tiers.",
          prompt: "What is the Enterprise uptime SLA guarantee and service credit tier?",
          accent: "indigo",
        },
        {
          id: "saas-seat-proration",
          title: "Seat Upgrades & Proration",
          tag: "Billing Policy",
          description: "Checks paid invoice INV-3002 and mid-cycle seat billing.",
          prompt: "Check invoice INV-3002 and explain how pro-rated seat upgrades work.",
          accent: "slate",
        },
        {
          id: "saas-oos-guardrail",
          title: "Out-of-Scope Guardrail",
          tag: "No Hallucination",
          description: "Blocks off-topic queries below 0.22 grounding threshold.",
          prompt: "Who won the 2022 FIFA World Cup final?",
          accent: "amber",
        },
        {
          id: "saas-human-handoff",
          title: "Escalate to Account Manager",
          tag: "Support Inbox",
          description: "Routes enterprise billing escalation with AI draft reply.",
          prompt: "We have a billing dispute on INV-3001 and need to talk to a human billing manager.",
          accent: "rose",
        },
      ],
    },
  },
  inbox: {
    queueTitle: "Escalated Handoff Queue",
    queueSubtitle: "Human-in-the-Loop review desk for AI escalations",
    tabNeedsReview: (n) => `Needs Review (${n})`,
    tabResolved: (n) => `Resolved (${n})`,
    emptyPending:
      "No pending handoff tickets. Trigger a Human Handoff scenario in Customer Chat to populate the queue.",
    emptyResolved: "No resolved tickets yet.",
    refreshBtn: "Refresh",
    detailTitle: "Ticket Detail & AI Draft Copilot",
    detailSubtitle: "Review AI summary, edit draft reply, and publish straight to customer chat",
    selectTicketHint: "Select an escalated ticket on the left to inspect its AI summary and draft reply.",
    markResolvedBtn: "Mark Resolved",
    markingResolved: "Resolving…",
    summaryTitle: "AI Conversation Summary",
    draftTitle: "AI Draft Reply (Human-in-the-Loop)",
    draftSubtitle: "Edit the AI-generated draft below before approving and sending to the customer session.",
    draftPlaceholder: "Write or refine the specialist reply…",
    citedSourcesTag: (n) => `${n} cited ${n === 1 ? "source" : "sources"}`,
    approveSendBtn: "Approve & Send Reply",
    approvingBtn: "Sending…",
    approvedBanner: "Reply approved & sent directly to the customer chat session!",
    resolvedBanner: "Ticket marked as resolved.",
    approvedReplyLabel: "Sent Specialist Reply",
    sessionRefLabel: "Session",
    recordRefLabel: "Ref",
    priorityLabels: {
      urgent: "URGENT",
      high: "HIGH",
      medium: "MEDIUM",
      normal: "MEDIUM",
      low: "LOW",
    },
  },
  kb: {
    uploadTitle: "Ingest Knowledge Document",
    uploadSubtitle:
      "Index .md, .txt, or .pdf files into overlapping chunks with exact character offsets.",
    uploadDropTitle: "Click to upload a policy document",
    uploadDropBusy: "Streaming, extracting & indexing chunks…",
    uploadLimitNote:
      "Invalid extensions, empty files, or corrupt PDFs return HTTP 400. Streaming reader enforces 10 MB max (HTTP 413 Payload Too Large).",
    streamingBadge: "Streaming Cap: 10 MB (HTTP 413)",
    indexedTitle: (count) => `Indexed Documents (${count})`,
    totalChunks: (count) => `${count} chunks`,
    chunksUnit: "chunks",
    loadingDocs: "Loading indexed documents…",
    noDocs: "No documents indexed yet.",
    searchTitle: "Semantic Search Tester",
    searchSubtitle:
      "Inspect dense vector cosine similarity against the 0.22 evidence threshold.",
    searchPlaceholder: "Enter a semantic search query…",
    searchBtn: "Search",
    thresholdSummary: (t, n) => `threshold = ${t} · returned ${n} chunks`,
    groundedMatch: "Grounded Match",
    insufficientEvidence: "insufficient_evidence: true",
    thresholdMarker: (t) => `Threshold ${t}`,
    aboveMarker: "Above threshold",
    belowMarker: "Below threshold",
    emptySearchHint:
      "Run a search query above to compare chunk similarity scores against the 0.22 guardrail threshold.",
  },
  eval: {
    dashboardTitle: "RAG Evaluation & Regression Gates",
    dashboardSubtitle:
      "Reproducible 15-case benchmark against backend/eval/eval_dataset.json served live via GET /api/eval/report",
    gateLabel: "gate",
    providerLabel: "provider",
    thresholdLabel: "threshold",
    recallTitle: "Recall@3",
    citationTitle: "Citation Accuracy",
    refusalTitle: "Out-of-Scope Refusal",
    avgScoreTitle: "Avg Top Score (In / OOS)",
    inScopeCases: (n) => `${n} in-scope cases`,
    exactSourceHint: "Verified strictly within cited chunks",
    outOfScopeCases: (n) => `${n} out-of-scope cases`,
    thresholdSeparator: (t) => `Threshold separator: ${t}`,
    regressionGateTarget: (pct) => `Gate ≥ ${pct}%`,
    loadingEval: "Loading evaluation metrics…",
    colId: "ID",
    colQuestion: "Question & Notes",
    colExpected: "Expected",
    colRetrieved: "Top Retrieved",
    colScore: "Score",
    colResult: "Result",
    compareTitle: "Prompt Version Comparison: v1 Baseline vs v2 Strict Grounded",
    compareSubtitle:
      "Measured on versioned dataset v1.2 (15 cases) comparing legacy unoptimized prompt against strict-grounded production.",
    baselineCol: "v1 Baseline",
    productionCol: "v2 Strict Grounded",
    deltaCol: "Delta",
    metricTokens: "Avg Tokens / Request",
    metricCost: "Est. Cost / 1K Chats (gpt-4o-mini)",
    costFormulaTitle: "Transparent Cost Observatory & Pricing Table",
    localOllamaFreeNote: "$0.00 on Local Ollama",
    simulatorTitle: "Regression Guardrail Simulator (Live API)",
    simulatorSubtitle:
      "Execute real dataset v1.2 evaluation via POST /api/eval/simulate to prove CI/CD blocks broken prompt regressions.",
    btnRunV2: "Run Eval Suite (v2)",
    btnSimBroken: "Simulate Bad Prompt (v2-broken)",
    simRunning: "Evaluating 15 cases…",
    simPassHeadline: "PASS — All gates ≥ 90%",
    simBlockedHeadline: "REGRESSION DETECTED · Deployment Blocked",
    simViolationsLabel: "Gate Violations Detected",
    datasetTitle: (ver, n) => `Versioned Dataset Cases (${ver} · ${n} Cases)`,
    logsTitle: (n) => `Live Request Telemetry Logs (${n})`,
    logsSubtitle:
      "Structured per-request trace of tool executions, sanitized error codes, handoff tickets, and end-to-end latency.",
    allSessions: "All sessions",
    refreshBtn: "Refresh",
    noLogs:
      "No request logs recorded yet. Run any guided scenario in Interactive Demo to inspect live traces.",
    inputLabel: "Input",
    errorFallback: "Request encountered a sanitized error.",
  },
};

const VI_TRANSLATIONS: Translations = {
  header: {
    brandTitle: "AI Support & Ops Copilot",
    brandBadge: "v3 · Xây dựng bởi Nguyen Tuan Thanh",
    tabDemo: "Chat Khách hàng",
    tabInbox: (n) => `Hộp thư CSKH (${n})`,
    tabKb: (n) => `Kho tri thức (${n ?? "…"})`,
    tabEval: "Prompt & Chi phí Eval",
    viewBusiness: "Góc nhìn Kinh doanh",
    viewEngineer: "Engineer X-Ray",
    industryLabel: "Ngành",
    industries: {
      ecommerce: "E-Commerce",
      healthcare: "Phòng khám Y tế",
      b2b_saas: "B2B SaaS",
    },
    testsPill: "60+ Tests",
    recallPill: (pct) => `Recall@3: ${pct}`,
    architectureBtn: "Kiến trúc",
    apiHealthy: "API Sẵn sàng",
    apiOffline: "Mất kết nối API",
    checkingHealth: "Đang kiểm tra…",
    refreshHealthTitle: "Làm mới trạng thái backend",
  },
  architecture: {
    title: "Kiến trúc hệ thống End-to-End",
    subtitle:
      "Hệ thống AI CSKH & RAG chuẩn production với xác thực fail-closed, ngưỡng bằng chứng chặt chẽ và cô lập lỗi tool an toàn.",
    close: "Đóng",
    flowTitle: "Luồng xử lý yêu cầu (Execution Pipeline)",
    securityNote:
      "Bảo mật fail-closed: DEMO_MODE=false bắt buộc AUTH_SIGNING_SECRET >= 32 ký tự. Raw Bearer token và lỗi nội bộ tuyệt đối không lộ ra client.",
    providersNote:
      "Hỗ trợ đa provider LLM & Embeddings: mock offline (mặc định), Local AI với Ollama (llama3.2 + nomic-embed-text), OpenAI hoặc Google Gemini.",
    layers: [
      {
        step: "01",
        name: "Giao diện Client",
        tech: "Next.js 16 · React 19 · TypeScript · Tailwind",
        summary:
          "Không gian làm việc 3 cột theo phong cách Technical Blueprint với 5 kịch bản 1-click, chuyển phiên cô lập, trích dẫn tương tác và X-Ray Inspector.",
      },
      {
        step: "02",
        name: "Xác thực HMAC-SHA256",
        tech: "POST /api/auth/session · Bearer Token · Cô lập Principal",
        summary:
          "Token do server ký bằng HMAC-SHA256, xác minh bằng hmac.compare_digest chống timing attack và kiểm tra hết hạn. Phiên & log cô lập theo sub.",
      },
      {
        step: "03",
        name: "FastAPI Agent Router",
        tech: "SupportAgentService · Bộ nhớ phiên đa lượt",
        summary:
          "Điều phối ý định khách hàng qua quy tắc escalation, tra cứu đơn hàng theo ngữ cảnh phiên, kết hợp đơn hàng + chính sách và hỏi đáp RAG.",
      },
      {
        step: "04",
        name: "Tool Calling & RAG Engine",
        tech: "Pydantic Schemas · SQLite WAL · Cosine Search",
        summary:
          "Xác thực schema cho lookup_order, search_knowledge_base và escalate_to_human; tách chunk có overlap kèm vị trí ký tự chính xác cho .md/.txt/.pdf.",
      },
      {
        step: "05",
        name: "Guardrails & Làm sạch lỗi",
        tech: "Ngưỡng ≥ 0.22 · Upload Stream 10MB 413 · Safe Errors",
        summary:
          "Từ chối câu hỏi ngoài phạm vi dưới ngưỡng 0.22, đọc file upload theo luồng 64KB (HTTP 413) và ẩn toàn bộ URL nội bộ / stack trace khỏi phản hồi.",
      },
      {
        step: "06",
        name: "Chuyển nhân viên & Telemetry",
        tech: "Ticket HND-* · Structured Logs · Cổng Eval ≥90%",
        summary:
          "Tự động mở ticket ưu tiên khi khách yêu cầu, tranh chấp nhạy cảm hoặc tool lỗi; đồng thời ghi nhận latency, tool trace và chỉ số regression.",
      },
    ],
  },
  chat: {
    scenariosTitle: "Thử kịch bản mẫu",
    scenariosSubtitle: "Bấm 1 lần để chạy kiểm thử vào phiên hiện tại",
    runningScenario: "Đang chạy…",
    sessionsTitle: "Chuyển đổi phiên",
    sessionsSubtitle: "Ngữ cảnh đa lượt cô lập theo principal",
    newIsolatedSession: "+ Phiên cô lập mới",
    loadingSessions: "Đang tải danh sách phiên…",
    noSessions: "Chưa có phiên nào. Chọn một kịch bản hoặc tạo phiên cô lập mới.",
    msgsSuffix: "tin",
    handedOffBadge: "Đã chuyển NV",
    chatTitle: "Khung chat CSKH trực tiếp",
    chatSubtitle: "Bấm vào bất kỳ câu trả lời AI nào để xem X-Ray Trace bên phải",
    chatSubtitleBusiness: "Trải nghiệm CSKH gọn gàng · Chuyển sang Engineer X-Ray để soi dấu vết kỹ thuật",
    activeOrderPrefix: "Mã",
    humanAgentLabel: "Chuyên viên Hỗ trợ",
    humanAgentApprovedBadge: "Đã duyệt HITL",
    emptyTitle: "Sẵn sàng hỗ trợ khách hàng trực tiếp",
    emptyBody:
      "Chọn 1 trong 5 kịch bản bên trái hoặc nhập câu hỏi bất kỳ để quan sát tool calling, trích dẫn RAG, guardrails và human handoff theo thời gian thực.",
    inspectingBadge: "Đang soi trace",
    clickToInspect: "Xem trace",
    insufficientBannerShort: "Thiếu bằng chứng — từ chối an toàn, không bịa đặt",
    citationsLabel: "Nguồn trích dẫn",
    expandExcerpt: "Xem nguyên văn",
    collapseExcerpt: "Thu gọn",
    handoffTitle: "Ticket chuyển nhân viên",
    handoffReason: "Lý do",
    handoffSummary: "Tóm tắt",
    agentThinking: "Đang chạy tool, chấm điểm RAG & kiểm tra guardrails…",
    inputPlaceholderByIndustry: {
      ecommerce: "Hỏi chính sách, tra đơn ORD-1001, hoặc yêu cầu gặp nhân viên…",
      healthcare: "Tra lịch khám APT-2001, hỏi bảo hiểm y tế hoặc khám từ xa…",
      b2b_saas: "Tra hóa đơn INV-3001, hỏi SLA 99.95% hoặc tính phí thêm seat…",
    },
    inputPlaceholder:
      "Hỏi về chính sách, tra đơn ORD-1001, hoặc yêu cầu gặp nhân viên…",
    sendBtn: "Gửi",
    xrayTitle: "Dấu vết thực thi trực tiếp",
    xraySubtitle: "X-Ray Inspector",
    xrayEmptyTitle: "Chưa chọn lượt thực thi AI",
    xrayEmptyBody:
      "Gửi tin nhắn hoặc bấm một kịch bản mẫu để kiểm tra xác thực HMAC-SHA256, độ trễ tool, điểm similarity RAG và trạng thái guardrails.",
    sectionSecurity: "Bảo mật & Xác thực",
    hmacVerified: "HMAC-SHA256 Bearer Verified",
    principalLabel: "principal_id",
    tokenProtectedNote: "Raw Bearer token được ẩn hoàn toàn khỏi UI",
    sectionTools: "Thực thi Tool",
    noToolsExecuted: "Lượt này không gọi tool ngoài.",
    argsLabel: "tham số",
    sanitizedPublicMsg: "Thông báo an toàn đã làm sạch",
    sectionRag: "Cơ sở RAG (Grounding)",
    insufficientGuardrailTitle: "Đã kích hoạt Guardrail thiếu bằng chứng",
    insufficientGuardrailBody:
      "Điểm cosine similarity cao nhất thấp hơn ngưỡng 0.22. Hệ thống từ chối trả lời an toàn và không bịa nguồn trích dẫn.",
    noRagNeeded: "Lượt này không cần truy xuất kho tri thức RAG.",
    thresholdLabel: "Ngưỡng 0.22",
    aboveThreshold: "ĐẠT ≥ 0.22",
    belowThreshold: "DƯỚI 0.22",
    sectionGuardrails: "Trạng thái Guardrails",
    guardrailGroundedPass: "Grounded: Đạt",
    guardrailGroundedRefused: "Grounded: Từ chối an toàn",
    guardrailGroundedToolOnly: "Grounded: Chỉ dùng Tool",
    guardrailErrorSanitized: "Lỗi đã làm sạch",
    guardrailErrorSanitizedActive: "Lỗi đã làm sạch (Cô lập sự cố)",
    guardrailHandoffTriggered: "Handoff: Đã kích hoạt",
    guardrailHandoffNotNeeded: "Handoff: Không cần thiết",
    scenarios: [
      {
        id: "order-lookup",
        title: "Tra cứu đơn hàng",
        tag: "Tool Calling",
        description: "Kết hợp tra cứu đơn SQLite và chính sách đổi trả.",
        prompt:
          "Check status of order ORD-1001 and remind me of the return window.",
        accent: "cobalt",
      },
      {
        id: "return-policy",
        title: "Hỏi đáp chính sách đổi trả",
        tag: "RAG + Citations",
        description: "Truy xuất tài liệu chính sách kèm trích dẫn kiểm chứng.",
        prompt: "What is the 30-day return and refund policy?",
        accent: "indigo",
      },
      {
        id: "oos-guardrail",
        title: "Chặn câu hỏi ngoài phạm vi",
        tag: "No Hallucination",
        description: "Điểm dưới ngưỡng 0.22, kích hoạt từ chối an toàn.",
        prompt: "What is the weather in Tokyo today?",
        accent: "amber",
      },
      {
        id: "human-handoff",
        title: "Chuyển nhân viên hỗ trợ",
        tag: "Escalation Ticket",
        description: "Tạo ticket HND-* có cấu trúc kèm tóm tắt hội thoại.",
        prompt:
          "My package arrived damaged, please connect me to a human agent.",
        accent: "rose",
      },
      {
        id: "missing-order",
        title: "Ngoại lệ đơn hàng lỗi/thiếu",
        tag: "Error Handling",
        description: "Kiểm thử cô lập lỗi upstream, làm sạch lỗi & handoff.",
        prompt: "Where is order ORD-9999?",
        accent: "slate",
      },
    ],
    scenariosByIndustry: {
      ecommerce: [
        {
          id: "order-lookup",
          title: "Tra cứu đơn hàng",
          tag: "Tool Calling",
          description: "Kết hợp tra cứu đơn SQLite và chính sách đổi trả.",
          prompt:
            "Check status of order ORD-1001 and remind me of the return window.",
          accent: "cobalt",
        },
        {
          id: "return-policy",
          title: "Hỏi đáp chính sách đổi trả",
          tag: "RAG + Citations",
          description: "Truy xuất tài liệu chính sách kèm trích dẫn kiểm chứng.",
          prompt: "What is the 30-day return and refund policy?",
          accent: "indigo",
        },
        {
          id: "oos-guardrail",
          title: "Chặn câu hỏi ngoài phạm vi",
          tag: "No Hallucination",
          description: "Điểm dưới ngưỡng 0.22, kích hoạt từ chối an toàn.",
          prompt: "What is the weather in Tokyo today?",
          accent: "amber",
        },
        {
          id: "human-handoff",
          title: "Chuyển nhân viên (HITL)",
          tag: "Hộp thư CSKH",
          description: "Tạo ticket HND-* kèm AI Draft Reply trong Hộp thư CSKH.",
          prompt:
            "My package arrived damaged, please connect me to a human agent.",
          accent: "rose",
        },
        {
          id: "missing-order",
          title: "Cô lập lỗi dịch vụ đơn hàng",
          tag: "Error Handling",
          description: "Kiểm thử cô lập lỗi upstream, làm sạch lỗi & handoff.",
          prompt: "Where is order ORD-9999?",
          accent: "slate",
        },
      ],
      healthcare: [
        {
          id: "hc-apt-lookup",
          title: "Tra cứu lịch khám bệnh",
          tag: "Tool Calling",
          description: "Tra lịch hẹn APT-2001, bác sĩ phụ trách & hướng dẫn check-in.",
          prompt: "Check appointment APT-2001 and what I need to bring.",
          accent: "cobalt",
        },
        {
          id: "hc-insurance-policy",
          title: "Bảo hiểm & Đồng chi trả",
          tag: "RAG + Citations",
          description: "Trích dẫn danh sách bảo hiểm chấp nhận & mức co-pay.",
          prompt: "Which health insurance plans does NovaCare Clinic accept and what is the co-pay?",
          accent: "indigo",
        },
        {
          id: "hc-cancellation-fee",
          title: "Hủy lịch 24h & Telehealth",
          tag: "Chính sách khám",
          description: "Tra lịch APT-2002 kèm quy định phí hủy trễ $35.",
          prompt: "Check appointment APT-2002 and tell me the 24-hour cancellation fee.",
          accent: "slate",
        },
        {
          id: "hc-oos-guardrail",
          title: "Chặn câu hỏi ngoài phạm vi",
          tag: "No Hallucination",
          description: "Từ chối an toàn câu hỏi ngoài kho tri thức phòng khám.",
          prompt: "What is the recipe for cooking French onion soup?",
          accent: "amber",
        },
        {
          id: "hc-human-handoff",
          title: "Chuyển điều phối phòng khám",
          tag: "Hộp thư CSKH",
          description: "Tạo ticket HITL + bản nháp trả lời AI cho lễ tân y tế.",
          prompt: "I have a billing dispute on my clinic co-pay, please transfer me to a human representative.",
          accent: "rose",
        },
      ],
      b2b_saas: [
        {
          id: "saas-inv-lookup",
          title: "Tra cứu hóa đơn Enterprise",
          tag: "Tool Calling",
          description: "Kiểm tra hóa đơn quá hạn INV-3001 & thời gian ân hạn.",
          prompt: "Check invoice INV-3001 and explain the overdue grace period.",
          accent: "cobalt",
        },
        {
          id: "saas-sla-credits",
          title: "Cam kết SLA 99.95% & Credit",
          tag: "RAG + Citations",
          description: "Trích dẫn SLA uptime, phản hồi P1 và mức hoàn credit.",
          prompt: "What is the Enterprise uptime SLA guarantee and service credit tier?",
          accent: "indigo",
        },
        {
          id: "saas-seat-proration",
          title: "Nâng cấp Seat & Proration",
          tag: "Chính sách cước",
          description: "Tra hóa đơn INV-3002 & quy tắc tính phí thêm user giữa kỳ.",
          prompt: "Check invoice INV-3002 and explain how pro-rated seat upgrades work.",
          accent: "slate",
        },
        {
          id: "saas-oos-guardrail",
          title: "Chặn câu hỏi ngoài phạm vi",
          tag: "No Hallucination",
          description: "Từ chối câu hỏi ngoài tài liệu SaaS dưới ngưỡng 0.22.",
          prompt: "Who won the 2022 FIFA World Cup final?",
          accent: "amber",
        },
        {
          id: "saas-human-handoff",
          title: "Chuyển Account Manager",
          tag: "Hộp thư CSKH",
          description: "Mở ticket tranh chấp hóa đơn kèm AI Draft Reply.",
          prompt: "We have a billing dispute on INV-3001 and need to talk to a human billing manager.",
          accent: "rose",
        },
      ],
    },
  },
  inbox: {
    queueTitle: "Hàng đợi Chuyển nhân viên",
    queueSubtitle: "Bàn duyệt Human-in-the-Loop cho các ca AI chuyển tiếp",
    tabNeedsReview: (n) => `Cần duyệt (${n})`,
    tabResolved: (n) => `Đã xử lý (${n})`,
    emptyPending:
      "Chưa có ticket chờ duyệt. Hãy chạy kịch bản Chuyển nhân viên trong tab Chat Khách hàng.",
    emptyResolved: "Chưa có ticket nào được xử lý.",
    refreshBtn: "Làm mới",
    detailTitle: "Chi tiết Ticket & AI Draft Copilot",
    detailSubtitle: "Xem tóm tắt AI, chỉnh sửa câu trả lời nháp và gửi thẳng vào phiên chat khách",
    selectTicketHint: "Chọn một ticket bên trái để xem tóm tắt hội thoại và bản nháp AI.",
    markResolvedBtn: "Đánh dấu Đã xử lý",
    markingResolved: "Đang xử lý…",
    summaryTitle: "Tóm tắt Hội thoại từ AI",
    draftTitle: "Bản nháp Trả lời AI (Human-in-the-Loop)",
    draftSubtitle: "Chỉnh sửa nội dung bên dưới rồi bấm Duyệt & Gửi để đẩy thẳng vào khung chat khách hàng.",
    draftPlaceholder: "Nhập hoặc chỉnh sửa phản hồi của chuyên viên…",
    citedSourcesTag: (n) => `${n} nguồn trích dẫn`,
    approveSendBtn: "Duyệt & Gửi phản hồi",
    approvingBtn: "Đang gửi…",
    approvedBanner: "Đã duyệt và gửi phản hồi trực tiếp vào phiên chat của khách hàng!",
    resolvedBanner: "Đã đánh dấu ticket hoàn tất.",
    approvedReplyLabel: "Phản hồi Chuyên viên đã gửi",
    sessionRefLabel: "Phiên",
    recordRefLabel: "Mã",
    priorityLabels: {
      urgent: "KHẨN CẤP",
      high: "CAO",
      medium: "TRUNG BÌNH",
      normal: "TRUNG BÌNH",
      low: "THẤP",
    },
  },
  kb: {
    uploadTitle: "Nạp tài liệu kho tri thức",
    uploadSubtitle:
      "Tải lên .md, .txt hoặc .pdf để tách chunk có overlap kèm vị trí ký tự chính xác.",
    uploadDropTitle: "Bấm để tải lên tài liệu chính sách",
    uploadDropBusy: "Đang đọc luồng, trích xuất & lập chỉ mục…",
    uploadLimitNote:
      "Định dạng sai, file rỗng hoặc PDF lỗi trả về HTTP 400. Cơ chế đọc streaming giới hạn tối đa 10 MB (HTTP 413 Payload Too Large).",
    streamingBadge: "Giới hạn Streaming: 10 MB (HTTP 413)",
    indexedTitle: (count) => `Tài liệu đã lập chỉ mục (${count})`,
    totalChunks: (count) => `${count} chunks`,
    chunksUnit: "chunks",
    loadingDocs: "Đang tải danh sách tài liệu…",
    noDocs: "Chưa có tài liệu nào được lập chỉ mục.",
    searchTitle: "Kiểm thử tìm kiếm ngữ nghĩa (Semantic Search)",
    searchSubtitle:
      "Quan sát điểm cosine similarity của từng đoạn trích so với ngưỡng bằng chứng 0.22.",
    searchPlaceholder: "Nhập truy vấn tìm kiếm ngữ nghĩa…",
    searchBtn: "Tìm kiếm",
    thresholdSummary: (t, n) => `ngưỡng = ${t} · trả về ${n} chunks`,
    groundedMatch: "Khớp có căn cứ",
    insufficientEvidence: "insufficient_evidence: true",
    thresholdMarker: (t) => `Ngưỡng ${t}`,
    aboveMarker: "Đạt ngưỡng",
    belowMarker: "Dưới ngưỡng",
    emptySearchHint:
      "Nhập truy vấn và bấm Tìm kiếm để xem thanh điểm similarity so với ngưỡng 0.22.",
  },
  eval: {
    dashboardTitle: "Đánh giá RAG & Cổng kiểm soát Regression",
    dashboardSubtitle:
      "Bộ benchmark 15 tình huống từ backend/eval/eval_dataset.json phục vụ trực tiếp qua GET /api/eval/report",
    gateLabel: "cổng kiểm định",
    providerLabel: "provider",
    thresholdLabel: "ngưỡng",
    recallTitle: "Recall@3",
    citationTitle: "Độ chính xác trích dẫn",
    refusalTitle: "Tỷ lệ từ chối ngoài phạm vi",
    avgScoreTitle: "Điểm TB cao nhất (Trong / Ngoài)",
    inScopeCases: (n) => `${n} câu hỏi trong phạm vi`,
    exactSourceHint: "Kiểm chứng chặt trên đúng đoạn trích dẫn",
    outOfScopeCases: (n) => `${n} câu hỏi ngoài phạm vi`,
    thresholdSeparator: (t) => `Ngưỡng phân tách: ${t}`,
    regressionGateTarget: (pct) => `Ngưỡng đạt ≥ ${pct}%`,
    loadingEval: "Đang tải dữ liệu đánh giá…",
    colId: "Mã",
    colQuestion: "Câu hỏi & Ghi chú",
    colExpected: "Kỳ vọng",
    colRetrieved: "Truy xuất top-1",
    colScore: "Điểm",
    colResult: "Kết quả",
    compareTitle: "So sánh Phiên bản Prompt: v1 Baseline vs v2 Strict Grounded",
    compareSubtitle:
      "Đo trên bộ dữ liệu phiên bản v1.2 (15 tình huống) so sánh prompt cũ chưa tối ưu với bản production strict-grounded.",
    baselineCol: "v1 Baseline",
    productionCol: "v2 Strict Grounded",
    deltaCol: "Cải thiện",
    metricTokens: "Số Token TB / Request",
    metricCost: "Chi phí ước tính / 1K Chat (gpt-4o-mini)",
    costFormulaTitle: "Công thức Chi phí Minh bạch & Bảng giá tham chiếu",
    localOllamaFreeNote: "$0.00 trên Local Ollama",
    simulatorTitle: "Trình mô phỏng Regression Guardrail (Live API)",
    simulatorSubtitle:
      "Chạy đánh giá thật trên bộ dataset v1.2 qua POST /api/eval/simulate để chứng minh CI/CD chặn prompt lỗi.",
    btnRunV2: "Chạy bộ Eval (v2)",
    btnSimBroken: "Mô phỏng Prompt lỗi (v2-broken)",
    simRunning: "Đang chạy đánh giá 15 tình huống…",
    simPassHeadline: "PASS — Toàn bộ cổng kiểm định ≥ 90%",
    simBlockedHeadline: "PHÁT HIỆN REGRESSION · Đã chặn Deploy",
    simViolationsLabel: "Các vi phạm ngưỡng kiểm định",
    datasetTitle: (ver, n) => `Bộ dữ liệu Đánh giá (${ver} · ${n} Tình huống)`,
    logsTitle: (n) => `Log Request Trực tiếp (${n})`,
    logsSubtitle:
      "Dấu vết chi tiết từng request: tool đã chạy, mã lỗi đã làm sạch, ticket handoff và độ trễ xử lý.",
    allSessions: "Tất cả phiên",
    refreshBtn: "Làm mới",
    noLogs:
      "Chưa có log request nào. Hãy chạy thử kịch bản ở tab Demo tương tác để xem dấu vết trực tiếp.",
    inputLabel: "Đầu vào",
    errorFallback: "Yêu cầu gặp lỗi đã được làm sạch.",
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
