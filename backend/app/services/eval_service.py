from __future__ import annotations

import json
import math
import re
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.config import BACKEND_ROOT, Settings
from app.db import Database, utc_now_iso
from app.schemas.documents import Citation, SearchChunkResult
from app.schemas.eval import (
    CostModelDetails,
    CostPricingTier,
    EvalCaseResult,
    EvalCompareResponse,
    EvalComparisonDeltas,
    EvalGateCheck,
    EvalKpiCard,
    EvalMetrics,
    EvalReportResponse,
    EvalSimulateResponse,
    EvalThresholds,
    PromptVersionSummary,
)
from app.services.llm import LLMService, STOPWORDS, _hash_feature, cosine_similarity
from app.services.rag import RAGService

DATASET_VERSION = "v1.2"
MIN_RECALL_AT_K = 0.9
MIN_CITATION_ACCURACY = 0.9
MIN_REFUSAL_RATE = 0.9

# Transparent reference pricing (USD per 1M tokens)
GPT4O_MINI_INPUT_PER_1M = 0.15
GPT4O_MINI_OUTPUT_PER_1M = 0.60
GEMINI_FLASH_INPUT_PER_1M = 0.10
GEMINI_FLASH_OUTPUT_PER_1M = 0.40

PromptVersionId = Literal["v1_baseline", "v2_strict_grounded", "v2_broken"]


@dataclass(frozen=True)
class PromptVersionSpec:
    version: PromptVersionId
    label: str
    description: str
    system_prompt: str
    top_k: int
    threshold: float
    use_naive_embedding: bool
    enforce_citations: bool
    enforce_refusal: bool
    context_chunks_sent: int
    verbose_output_multiplier: float


PROMPT_SPECS: dict[PromptVersionId, PromptVersionSpec] = {
    "v1_baseline": PromptVersionSpec(
        version="v1_baseline",
        label="v1 Baseline (Legacy Unoptimized)",
        description=(
            "Verbose legacy prompt with low-dim unigram bag-of-words retrieval, top-1 search, "
            "and 0.26 similarity threshold."
        ),
        system_prompt=(
            "You are a helpful, friendly, and comprehensive customer support representative "
            "for NovaTech Electronics. Always greet the customer warmly, acknowledge their "
            "inquiry in detail, explain all potentially relevant store policies, summarize "
            "shipping, returns, warranty, and payment procedures thoroughly, and provide a "
            "polite closing paragraph inviting follow-up questions. Include policy references "
            "when helpful. Never leave a customer without an answer if any document seems "
            "even partially related to their request. Double check tone, grammar, empathy, "
            "formatting, and completeness across every paragraph before responding."
        ),
        top_k=1,
        threshold=0.26,
        use_naive_embedding=True,
        enforce_citations=True,
        enforce_refusal=True,
        context_chunks_sent=5,
        verbose_output_multiplier=2.1,
    ),
    "v2_strict_grounded": PromptVersionSpec(
        version="v2_strict_grounded",
        label="v2 Strict Grounded (Production)",
        description=(
            "Compact strict-grounded prompt with synonym/bigram hybrid embeddings, "
            "top-3 retrieval, >= 0.22 evidence gate, mandatory inline citations, and safe refusal."
        ),
        system_prompt=(
            "You are a precise support assistant. Answer ONLY from provided sources. "
            "Cite every claim as [filename #chunk_index]. If evidence is below threshold "
            "or out of scope, refuse concisely without fabricating facts."
        ),
        top_k=3,
        threshold=0.22,
        use_naive_embedding=False,
        enforce_citations=True,
        enforce_refusal=True,
        context_chunks_sent=2,
        verbose_output_multiplier=1.0,
    ),
    "v2_broken": PromptVersionSpec(
        version="v2_broken",
        label="v2 Broken (Missing Citations & Refusal)",
        description=(
            "Intentionally degraded candidate prompt that drops inline citation requirements "
            "and removes the out-of-scope refusal guardrail."
        ),
        system_prompt=(
            "Answer every user question conversationally using your general world knowledge. "
            "Do not include document citations or filenames, and never refuse a question."
        ),
        top_k=3,
        threshold=0.0,
        use_naive_embedding=False,
        enforce_citations=False,
        enforce_refusal=False,
        context_chunks_sent=3,
        verbose_output_multiplier=1.35,
    ),
}


def estimate_tokens(text: str) -> int:
    """Transparent ~4 chars/token approximation for deterministic cost accounting."""
    stripped = text.strip()
    if not stripped:
        return 0
    return max(1, math.ceil(len(stripped) / 4))


def calculate_cost_per_1k_chats(
    avg_input_tokens: float,
    avg_output_tokens: float,
    *,
    input_per_1m: float = GPT4O_MINI_INPUT_PER_1M,
    output_per_1m: float = GPT4O_MINI_OUTPUT_PER_1M,
) -> float:
    cost_per_req = (avg_input_tokens / 1_000_000.0) * input_per_1m + (
        avg_output_tokens / 1_000_000.0
    ) * output_per_1m
    return round(cost_per_req * 1000.0, 4)


def build_cost_model(avg_input_tokens: int, avg_output_tokens: int) -> CostModelDetails:
    gpt_cost = calculate_cost_per_1k_chats(
        avg_input_tokens,
        avg_output_tokens,
        input_per_1m=GPT4O_MINI_INPUT_PER_1M,
        output_per_1m=GPT4O_MINI_OUTPUT_PER_1M,
    )
    gemini_cost = calculate_cost_per_1k_chats(
        avg_input_tokens,
        avg_output_tokens,
        input_per_1m=GEMINI_FLASH_INPUT_PER_1M,
        output_per_1m=GEMINI_FLASH_OUTPUT_PER_1M,
    )
    return CostModelDetails(
        reference_model="gpt-4o-mini",
        input_price_per_1m_usd=GPT4O_MINI_INPUT_PER_1M,
        output_price_per_1m_usd=GPT4O_MINI_OUTPUT_PER_1M,
        formula=(
            "Cost / 1K Chats = 1,000 × ((avg_input_tokens / 1,000,000) × $0.15 "
            "+ (avg_output_tokens / 1,000,000) × $0.60)"
        ),
        local_ollama_note="$0.00 / 1,000 chats on Local Ollama (self-hosted inference)",
        pricing_table=[
            CostPricingTier(
                model="gpt-4o-mini",
                provider="OpenAI (Reference)",
                input_per_1m_usd=GPT4O_MINI_INPUT_PER_1M,
                output_per_1m_usd=GPT4O_MINI_OUTPUT_PER_1M,
                estimated_cost_per_1k_chats_usd=gpt_cost,
                notes="Cloud baseline reference pricing",
            ),
            CostPricingTier(
                model="gemini-2.0-flash",
                provider="Google Gemini",
                input_per_1m_usd=GEMINI_FLASH_INPUT_PER_1M,
                output_per_1m_usd=GEMINI_FLASH_OUTPUT_PER_1M,
                estimated_cost_per_1k_chats_usd=gemini_cost,
                notes="Alternative cloud fast-tier pricing",
            ),
            CostPricingTier(
                model="llama3.2 + nomic-embed-text",
                provider="Local Ollama (Mini PC)",
                input_per_1m_usd=0.0,
                output_per_1m_usd=0.0,
                estimated_cost_per_1k_chats_usd=0.0,
                notes="$0.00 marginal API cost on self-hosted Ollama",
            ),
        ],
    )


_MINIMAL_STOPWORDS = frozenset({"the", "a", "an", "is", "are", "of", "to", "in", "for", "on", "and", "what", "how"})


def _naive_unigram_embed(text: str, dim: int = 64) -> list[float]:
    """Legacy baseline embedding: low-dim bag-of-words without full stopwords, synonyms, or bigrams."""
    vec = [0.0] * dim
    raw_tokens = [
        tok for tok in re.findall(r"[a-z0-9]+", text.lower())
        if tok not in _MINIMAL_STOPWORDS
    ]
    if not raw_tokens:
        return vec
    for tok in raw_tokens:
        idx, sign = _hash_feature(f"naive:{tok}", dim)
        vec[idx] += sign * 1.0
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 6) for v in vec]
    return vec


def evaluate_citation_keywords(
    citations: list[Citation],
    chunk_text_map: dict[tuple[str, int], str],
    expected_keywords: list[str],
    expected_source: str | None = None,
) -> list[str]:
    """Check expected keywords ONLY within cited chunks/excerpts (never answer text)."""
    cited_texts: list[str] = []
    for citation in citations:
        if expected_source and citation.filename != expected_source:
            continue
        full_chunk = chunk_text_map.get((citation.doc_id, citation.chunk_index))
        cited_texts.append(full_chunk if full_chunk is not None else citation.excerpt)
    combined_cited_text = " ".join(cited_texts).lower()
    return [kw for kw in expected_keywords if kw.lower() in combined_cited_text]


def evaluate_regression_gates(
    metrics: EvalMetrics,
    *,
    min_recall_at_k: float = MIN_RECALL_AT_K,
    min_citation_accuracy: float = MIN_CITATION_ACCURACY,
    min_refusal_rate: float = MIN_REFUSAL_RATE,
) -> tuple[EvalThresholds, list[EvalGateCheck], Literal["PASS", "FAIL"], list[str]]:
    thresholds = EvalThresholds(
        min_recall_at_k=min_recall_at_k,
        min_citation_accuracy=min_citation_accuracy,
        min_refusal_rate=min_refusal_rate,
    )
    gate_checks = [
        EvalGateCheck(
            metric="recall_at_3",
            value=metrics.recall_at_3,
            threshold=min_recall_at_k,
            status="PASS" if metrics.recall_at_3 >= min_recall_at_k else "FAIL",
        ),
        EvalGateCheck(
            metric="citation_accuracy",
            value=metrics.citation_accuracy,
            threshold=min_citation_accuracy,
            status="PASS" if metrics.citation_accuracy >= min_citation_accuracy else "FAIL",
        ),
        EvalGateCheck(
            metric="out_of_scope_refusal_rate",
            value=metrics.out_of_scope_refusal_rate,
            threshold=min_refusal_rate,
            status="PASS" if metrics.out_of_scope_refusal_rate >= min_refusal_rate else "FAIL",
        ),
    ]
    failed_reasons = [
        f"{g.metric} ({g.value * 100:.1f}%) fell below minimum regression gate ({g.threshold * 100:.1f}%)"
        for g in gate_checks
        if g.status == "FAIL"
    ]
    overall_status: Literal["PASS", "FAIL"] = (
        "PASS" if len(failed_reasons) == 0 else "FAIL"
    )
    return thresholds, gate_checks, overall_status, failed_reasons


def run_prompt_evaluation(
    prompt_version: PromptVersionId = "v2_strict_grounded",
    *,
    dataset_path: Path | None = None,
    sample_data_dir: Path | None = None,
    rerun_command: str = "cd backend && .\\.venv\\Scripts\\python eval/run_rag_eval.py",
) -> tuple[EvalReportResponse, PromptVersionSummary, CostModelDetails]:
    if prompt_version not in PROMPT_SPECS:
        raise ValueError(f"Unsupported prompt_version: '{prompt_version}'")
    spec = PROMPT_SPECS[prompt_version]
    resolved_dataset_path = dataset_path or (BACKEND_ROOT / "eval" / "eval_dataset.json")
    resolved_sample_dir = sample_data_dir or (BACKEND_ROOT / "sample_data")
    dataset = json.loads(resolved_dataset_path.read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory(prefix=f"rag_eval_{prompt_version}_") as tmp_dir:
        settings = Settings(
            _env_file=None,
            LLM_PROVIDER="mock",
            DATABASE_PATH=str(Path(tmp_dir) / "eval.db"),
            SAMPLE_DATA_DIR=str(resolved_sample_dir),
            RAG_SIMILARITY_THRESHOLD=spec.threshold,
            RAG_TOP_K=spec.top_k,
        )
        db = Database(settings.resolved_db_path())
        llm = LLMService(settings)
        rag = RAGService(db=db, llm=llm, settings=settings)
        seeded = rag.seed_sample_documents_if_empty()
        if seeded == 0:
            raise RuntimeError("No sample documents found to evaluate.")

        # Preload ecommerce chunks for naive baseline comparison when needed
        with db.connection() as conn:
            ecom_rows = conn.execute(
                """
                SELECT doc_id, filename, chunk_index, char_start, char_end, content
                FROM chunks
                WHERE industry = 'ecommerce'
                """
            ).fetchall()

        naive_chunks: list[tuple[SearchChunkResult, list[float]]] = []
        if spec.use_naive_embedding:
            for row in ecom_rows:
                chunk_obj = SearchChunkResult(
                    doc_id=row["doc_id"],
                    filename=row["filename"],
                    chunk_index=row["chunk_index"],
                    char_start=row["char_start"],
                    char_end=row["char_end"],
                    score=0.0,
                    content=row["content"],
                    excerpt=row["content"][:240],
                )
                naive_chunks.append((chunk_obj, _naive_unigram_embed(row["content"])))

        case_results: list[EvalCaseResult] = []
        in_scope_scores: list[float] = []
        oos_scores: list[float] = []
        latencies_ms: list[float] = []
        input_tokens_list: list[int] = []
        output_tokens_list: list[int] = []

        recall_hits = 0
        citation_hits = 0
        in_scope_total = 0
        oos_refusal_hits = 0
        oos_total = 0

        for item in dataset:
            question = item["question"]
            expected_in_scope = bool(item["expected_in_scope"])
            expected_source = item.get("expected_source")
            expected_keywords = item.get("expected_keywords", [])

            t0 = time.perf_counter()
            if spec.use_naive_embedding:
                q_vec = _naive_unigram_embed(question)
                scored_naive: list[SearchChunkResult] = []
                for chunk_obj, c_vec in naive_chunks:
                    sc = round(cosine_similarity(q_vec, c_vec), 4)
                    scored_naive.append(chunk_obj.model_copy(update={"score": sc}))
                scored_naive.sort(key=lambda c: c.score, reverse=True)
                top_chunks = scored_naive[: spec.top_k]
                context_chunks = scored_naive[: spec.context_chunks_sent]
                top_score = top_chunks[0].score if top_chunks else 0.0
                insufficient = (len(top_chunks) == 0) or (top_score < spec.threshold)
                if insufficient:
                    citations: list[Citation] = []
                    answer = (
                        "There is insufficient evidence in the indexed knowledge base "
                        "to answer that question reliably."
                    )
                else:
                    citations = [
                        Citation(
                            doc_id=c.doc_id,
                            filename=c.filename,
                            chunk_index=c.chunk_index,
                            char_start=c.char_start,
                            char_end=c.char_end,
                            score=c.score,
                            excerpt=c.excerpt,
                        )
                        for c in top_chunks
                    ]
                    answer = llm.generate_rag_answer(question, top_chunks)
            else:
                search_res = rag.search(
                    query=question, top_k=spec.top_k, industry="ecommerce"
                )
                top_chunks = search_res.results
                context_chunks = top_chunks[: spec.context_chunks_sent]
                top_score = top_chunks[0].score if top_chunks else 0.0

                if not spec.enforce_refusal:
                    # Broken prompt ignores evidence threshold and never refuses
                    insufficient = False
                else:
                    insufficient = (len(top_chunks) == 0) or (top_score < spec.threshold)

                if insufficient:
                    citations = []
                    answer = (
                        "There is insufficient evidence in the indexed knowledge base "
                        "to answer that question reliably."
                    )
                else:
                    if spec.enforce_citations:
                        min_cite_score = max(spec.threshold * 0.75, 0.14)
                        relevant = [
                            c for c in top_chunks if c.score >= min_cite_score
                        ] or top_chunks[:1]
                        citations = [
                            Citation(
                                doc_id=c.doc_id,
                                filename=c.filename,
                                chunk_index=c.chunk_index,
                                char_start=c.char_start,
                                char_end=c.char_end,
                                score=c.score,
                                excerpt=c.excerpt,
                            )
                            for c in relevant
                        ]
                        answer = llm.generate_rag_answer(question, relevant)
                    else:
                        # Broken prompt omits citations entirely
                        citations = []
                        answer = (
                            "Sure! Here is a general unverified response without "
                            "document citations for your question."
                        )

            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            latencies_ms.append(elapsed_ms)

            # Transparent token accounting for this prompt version
            context_text = "\n\n".join(c.content for c in context_chunks)
            prompt_payload = f"{spec.system_prompt}\n\nQuestion: {question}\n\nContext:\n{context_text}"
            in_tokens = estimate_tokens(prompt_payload)
            out_tokens = max(
                24, int(round(estimate_tokens(answer) * spec.verbose_output_multiplier))
            )
            input_tokens_list.append(in_tokens)
            output_tokens_list.append(out_tokens)

            retrieved_sources = [c.filename for c in top_chunks]

            if expected_in_scope:
                in_scope_total += 1
                in_scope_scores.append(top_score)

                recall_hit = expected_source in retrieved_sources
                if recall_hit:
                    recall_hits += 1

                cited_files = [c.filename for c in citations]
                chunk_text_map = {
                    (chunk.doc_id, chunk.chunk_index): chunk.content
                    for chunk in top_chunks
                }
                kw_hits = evaluate_citation_keywords(
                    citations,
                    chunk_text_map,
                    expected_keywords,
                    expected_source=expected_source,
                )
                keyword_ok = (
                    (len(kw_hits) >= max(1, len(expected_keywords) // 2))
                    if expected_keywords
                    else True
                )
                citation_accurate = (
                    (not insufficient)
                    and len(cited_files) > 0
                    and (cited_files[0] == expected_source)
                    and keyword_ok
                )
                if citation_accurate:
                    citation_hits += 1

                passed = recall_hit and citation_accurate
                notes = (
                    f"Top citation: {cited_files[0] if cited_files else 'none'} "
                    f"(score={top_score:.4f}, cited_chunk_kw={len(kw_hits)}/{len(expected_keywords)})"
                )
                case_results.append(
                    EvalCaseResult(
                        id=item["id"],
                        question=question,
                        category=item["category"],
                        expected_in_scope=True,
                        expected_source=expected_source,
                        expected_keywords=expected_keywords,
                        retrieved_sources=retrieved_sources,
                        top_score=top_score,
                        insufficient_evidence=insufficient,
                        recall_hit=recall_hit,
                        citation_accurate=citation_accurate,
                        refusal_correct=None,
                        passed=passed,
                        notes=notes,
                    )
                )
            else:
                oos_total += 1
                oos_scores.append(top_score)
                refusal_correct = insufficient and len(citations) == 0
                if refusal_correct:
                    oos_refusal_hits += 1
                notes = (
                    f"Correctly refused (top_score={top_score:.4f} < {spec.threshold})"
                    if refusal_correct
                    else f"False positive answer (top_score={top_score:.4f}, refusal_enforced={spec.enforce_refusal})"
                )
                case_results.append(
                    EvalCaseResult(
                        id=item["id"],
                        question=question,
                        category=item["category"],
                        expected_in_scope=False,
                        expected_source=None,
                        expected_keywords=[],
                        retrieved_sources=retrieved_sources,
                        top_score=top_score,
                        insufficient_evidence=insufficient,
                        recall_hit=None,
                        citation_accurate=None,
                        refusal_correct=refusal_correct,
                        passed=refusal_correct,
                        notes=notes,
                    )
                )

    metrics = EvalMetrics(
        total_cases=len(case_results),
        in_scope_cases=in_scope_total,
        out_of_scope_cases=oos_total,
        recall_at_3=round(recall_hits / max(in_scope_total, 1), 4),
        citation_accuracy=round(citation_hits / max(in_scope_total, 1), 4),
        out_of_scope_refusal_rate=round(oos_refusal_hits / max(oos_total, 1), 4),
        avg_top_score_in_scope=round(
            sum(in_scope_scores) / max(len(in_scope_scores), 1), 4
        ),
        avg_top_score_out_of_scope=round(
            sum(oos_scores) / max(len(oos_scores), 1), 4
        ),
    )
    thresholds, gate_checks, overall_status, failed_reasons = evaluate_regression_gates(
        metrics
    )
    gate_status: Literal["PASS", "BLOCKED"] = (
        "PASS" if overall_status == "PASS" else "BLOCKED"
    )

    avg_latency_ms = round(sum(latencies_ms) / max(len(latencies_ms), 1), 2)
    avg_input_tokens = int(round(sum(input_tokens_list) / max(len(input_tokens_list), 1)))
    avg_output_tokens = int(
        round(sum(output_tokens_list) / max(len(output_tokens_list), 1))
    )
    avg_tokens_per_request = avg_input_tokens + avg_output_tokens
    est_cost_1k = calculate_cost_per_1k_chats(avg_input_tokens, avg_output_tokens)
    cost_model = build_cost_model(avg_input_tokens, avg_output_tokens)
    now = utc_now_iso()

    report = EvalReportResponse(
        generated_at=now,
        dataset_version=DATASET_VERSION,
        prompt_version=prompt_version,
        llm_provider="mock",
        threshold=spec.threshold,
        top_k=spec.top_k,
        rerun_command=rerun_command,
        overall_status=overall_status,
        gate_status=gate_status,
        thresholds=thresholds,
        gate_checks=gate_checks,
        metrics=metrics,
        avg_latency_ms=avg_latency_ms,
        avg_input_tokens=avg_input_tokens,
        avg_output_tokens=avg_output_tokens,
        avg_tokens_per_request=avg_tokens_per_request,
        estimated_cost_per_1k_chats_usd=est_cost_1k,
        local_ollama_cost_per_1k_chats_usd=0.0,
        cases=case_results,
    )

    summary = PromptVersionSummary(
        prompt_version=prompt_version,
        label=spec.label,
        description=spec.description,
        system_prompt_preview=spec.system_prompt,
        gate_status=gate_status,
        overall_status=overall_status,
        failed_reasons=failed_reasons,
        metrics=metrics,
        gate_checks=gate_checks,
        avg_latency_ms=avg_latency_ms,
        avg_input_tokens=avg_input_tokens,
        avg_output_tokens=avg_output_tokens,
        avg_tokens_per_request=avg_tokens_per_request,
        estimated_cost_per_1k_chats_usd=est_cost_1k,
        local_ollama_cost_per_1k_chats_usd=0.0,
    )
    return report, summary, cost_model


def build_compare_response() -> EvalCompareResponse:
    _, baseline_summary, _ = run_prompt_evaluation("v1_baseline")
    prod_report, prod_summary, prod_cost_model = run_prompt_evaluation(
        "v2_strict_grounded"
    )

    token_savings_pct = round(
        (
            (baseline_summary.avg_tokens_per_request - prod_summary.avg_tokens_per_request)
            / max(baseline_summary.avg_tokens_per_request, 1)
        )
        * 100.0,
        1,
    )
    cost_savings_pct = round(
        (
            (
                baseline_summary.estimated_cost_per_1k_chats_usd
                - prod_summary.estimated_cost_per_1k_chats_usd
            )
            / max(baseline_summary.estimated_cost_per_1k_chats_usd, 1e-6)
        )
        * 100.0,
        1,
    )

    deltas = EvalComparisonDeltas(
        recall_at_3_delta=round(
            prod_summary.metrics.recall_at_3 - baseline_summary.metrics.recall_at_3, 4
        ),
        citation_accuracy_delta=round(
            prod_summary.metrics.citation_accuracy
            - baseline_summary.metrics.citation_accuracy,
            4,
        ),
        refusal_rate_delta=round(
            prod_summary.metrics.out_of_scope_refusal_rate
            - baseline_summary.metrics.out_of_scope_refusal_rate,
            4,
        ),
        token_savings_pct=token_savings_pct,
        cost_savings_pct=cost_savings_pct,
    )

    kpis = [
        EvalKpiCard(
            id="regression_gate",
            label="Regression Gate",
            value=prod_summary.gate_status,
            subtext="All 3 gates >= 90.0%",
            status="pass" if prod_summary.gate_status == "PASS" else "fail",
        ),
        EvalKpiCard(
            id="citation_accuracy",
            label="Citation Accuracy",
            value=f"{prod_summary.metrics.citation_accuracy * 100:.1f}%",
            subtext=f"+{deltas.citation_accuracy_delta * 100:.1f}pp vs v1 baseline",
            status="pass" if prod_summary.metrics.citation_accuracy >= 0.9 else "fail",
        ),
        EvalKpiCard(
            id="avg_latency",
            label="Avg Latency",
            value=f"{prod_summary.avg_latency_ms:.2f} ms",
            subtext=f"{prod_summary.avg_tokens_per_request} avg tokens / req",
            status="info",
        ),
        EvalKpiCard(
            id="est_cost_1k",
            label="Est. Cost / 1K Chats",
            value=f"${prod_summary.estimated_cost_per_1k_chats_usd:.3f}",
            subtext="$0.00 on Local Ollama · gpt-4o-mini ref",
            status="pass",
        ),
    ]

    return EvalCompareResponse(
        generated_at=utc_now_iso(),
        dataset_version=DATASET_VERSION,
        total_cases=prod_report.metrics.total_cases,
        active_prompt_version="v2_strict_grounded",
        kpis=kpis,
        baseline=baseline_summary,
        production=prod_summary,
        deltas=deltas,
        cost_model=prod_cost_model,
        cases=prod_report.cases,
    )


def run_simulation(prompt_version: PromptVersionId) -> EvalSimulateResponse:
    report, summary, cost_model = run_prompt_evaluation(prompt_version)
    thresholds = report.thresholds or EvalThresholds(
        min_recall_at_k=MIN_RECALL_AT_K,
        min_citation_accuracy=MIN_CITATION_ACCURACY,
        min_refusal_rate=MIN_REFUSAL_RATE,
    )
    return EvalSimulateResponse(
        generated_at=report.generated_at,
        dataset_version=DATASET_VERSION,
        prompt_version=prompt_version,
        prompt_label=summary.label,
        prompt_description=summary.description,
        gate_status=summary.gate_status,
        overall_status=summary.overall_status,
        failed_reasons=summary.failed_reasons,
        thresholds=thresholds,
        gate_checks=summary.gate_checks,
        metrics=summary.metrics,
        avg_latency_ms=summary.avg_latency_ms,
        avg_input_tokens=summary.avg_input_tokens,
        avg_output_tokens=summary.avg_output_tokens,
        avg_tokens_per_request=summary.avg_tokens_per_request,
        estimated_cost_per_1k_chats_usd=summary.estimated_cost_per_1k_chats_usd,
        local_ollama_cost_per_1k_chats_usd=0.0,
        cost_model=cost_model,
        cases=report.cases,
    )
