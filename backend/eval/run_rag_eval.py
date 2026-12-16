"""Offline & Live RAG Evaluation Runner.

Indexes `backend/sample_data/` into an isolated temporary SQLite database,
evaluates `eval/eval_dataset.json`, computes Recall@3, Citation Accuracy,
and Out-of-scope Refusal Rate, and writes `eval/eval_report.json` + `eval/EVAL_REPORT.md`.

Usage:
    cd backend
    python eval/run_rag_eval.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings
from app.db import Database, utc_now_iso
from app.schemas.eval import (
    EvalCaseResult,
    EvalGateCheck,
    EvalMetrics,
    EvalReportResponse,
    EvalThresholds,
)
from app.services.llm import LLMService
from app.services.rag import RAGService

RERUN_COMMAND = "cd backend && .\\.venv\\Scripts\\python eval/run_rag_eval.py"

# Pre-declared regression thresholds (CI / review gates)
MIN_RECALL_AT_K = 0.9
MIN_CITATION_ACCURACY = 0.9
MIN_REFUSAL_RATE = 0.9


def evaluate_citation_keywords(
    citations: list,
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
) -> tuple[EvalThresholds, list[EvalGateCheck], str]:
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
    overall_status = "PASS" if all(g.status == "PASS" for g in gate_checks) else "FAIL"
    return thresholds, gate_checks, overall_status


def run_evaluation() -> EvalReportResponse:
    dataset_path = BACKEND_DIR / "eval" / "eval_dataset.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory(prefix="rag_eval_") as tmp_dir:
        settings = Settings(
            DATABASE_PATH=str(Path(tmp_dir) / "eval.db"),
            SAMPLE_DATA_DIR=str(BACKEND_DIR / "sample_data"),
        )
        db = Database(settings.resolved_db_path())
        llm = LLMService(settings)
        rag = RAGService(db=db, llm=llm, settings=settings)
        seeded = rag.seed_sample_documents_if_empty()
        if seeded == 0:
            raise RuntimeError("No sample documents found to evaluate.")

        case_results: list[EvalCaseResult] = []
        in_scope_scores: list[float] = []
        oos_scores: list[float] = []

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

            search_res = rag.search(query=question, top_k=3)
            query_res = rag.query(query=question, top_k=3)

            retrieved_sources = [c.filename for c in search_res.results]
            top_score = search_res.results[0].score if search_res.results else 0.0

            if expected_in_scope:
                in_scope_total += 1
                in_scope_scores.append(top_score)

                recall_hit = expected_source in retrieved_sources
                if recall_hit:
                    recall_hits += 1

                # Citation accurate if not falsely refused, top citation matches expected source,
                # and expected keywords are present ONLY in the cited chunks/excerpts (never answer).
                cited_files = [c.filename for c in query_res.citations]
                chunk_text_map = {
                    (chunk.doc_id, chunk.chunk_index): chunk.content
                    for chunk in search_res.results
                }
                kw_hits = evaluate_citation_keywords(
                    query_res.citations,
                    chunk_text_map,
                    expected_keywords,
                    expected_source=expected_source,
                )
                keyword_ok = (len(kw_hits) >= max(1, len(expected_keywords) // 2)) if expected_keywords else True
                citation_accurate = (
                    (not query_res.insufficient_evidence)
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
                        insufficient_evidence=query_res.insufficient_evidence,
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
                refusal_correct = query_res.insufficient_evidence and len(query_res.citations) == 0
                if refusal_correct:
                    oos_refusal_hits += 1
                notes = (
                    f"Correctly refused (top_score={top_score:.4f} < {settings.rag_similarity_threshold})"
                    if refusal_correct
                    else f"False positive answer (top_score={top_score:.4f} >= {settings.rag_similarity_threshold})"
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
                        insufficient_evidence=query_res.insufficient_evidence,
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

        thresholds, gate_checks, overall_status = evaluate_regression_gates(metrics)

        report = EvalReportResponse(
            generated_at=utc_now_iso(),
            llm_provider=settings.llm_provider,
            threshold=settings.rag_similarity_threshold,
            top_k=3,
            rerun_command=RERUN_COMMAND,
            overall_status=overall_status,
            thresholds=thresholds,
            gate_checks=gate_checks,
            metrics=metrics,
            cases=case_results,
        )

    write_reports(report)
    return report


def write_reports(report: EvalReportResponse) -> None:
    eval_dir = BACKEND_DIR / "eval"
    json_path = eval_dir / "eval_report.json"
    md_path = eval_dir / "EVAL_REPORT.md"

    json_path.write_text(
        json.dumps(report.model_dump(), indent=2), encoding="utf-8"
    )

    m = report.metrics
    gate_by_metric = {g.metric: g for g in report.gate_checks}
    recall_gate = gate_by_metric["recall_at_3"]
    citation_gate = gate_by_metric["citation_accuracy"]
    refusal_gate = gate_by_metric["out_of_scope_refusal_rate"]
    failed_cases = [c for c in report.cases if not c.passed]

    lines = [
        "# RAG Evaluation Report",
        "",
        f"- **Generated at:** `{report.generated_at}`",
        f"- **LLM / Embedding Provider:** `{report.llm_provider}`",
        f"- **Similarity Threshold:** `{report.threshold}`",
        f"- **Top-K:** `{report.top_k}`",
        f"- **Overall Regression Gate:** **{report.overall_status}**",
        f"- **Rerun Command:** `{report.rerun_command}`",
        "",
        "## Summary Metrics & Regression Thresholds",
        "",
        "| Metric | Score | Min Threshold | Status | Details |",
        "| --- | --- | --- | --- | --- |",
        f"| **Recall@3** | **{m.recall_at_3 * 100:.1f}%** | `>= {recall_gate.threshold * 100:.1f}%` | **{recall_gate.status}** | In-scope cases: {m.in_scope_cases} |",
        f"| **Citation Accuracy** | **{m.citation_accuracy * 100:.1f}%** | `>= {citation_gate.threshold * 100:.1f}%` | **{citation_gate.status}** | Expected keywords verified strictly on cited chunks (excluding answer text) |",
        f"| **Out-of-scope Refusal Rate** | **{m.out_of_scope_refusal_rate * 100:.1f}%** | `>= {refusal_gate.threshold * 100:.1f}%` | **{refusal_gate.status}** | Out-of-scope cases: {m.out_of_scope_cases} |",
        f"| **Avg Top Score (In-scope)** | `{m.avg_top_score_in_scope:.4f}` | `>= {report.threshold}` | **INFO** | Higher indicates stronger retrieval signal |",
        f"| **Avg Top Score (Out-of-scope)** | `{m.avg_top_score_out_of_scope:.4f}` | `< {report.threshold}` | **INFO** | Must stay below threshold `{report.threshold}` |",
        "",
        "## Per-Case Results",
        "",
        "| ID | Category | Expected Source | Top Retrieved | Top Score | Status | Notes |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]

    for c in report.cases:
        exp = c.expected_source or "`OUT_OF_SCOPE`"
        top_ret = c.retrieved_sources[0] if c.retrieved_sources else "none"
        badge = "PASS" if c.passed else "FAIL"
        lines.append(
            f"| {c.id} | {c.category} | {exp} | `{top_ret}` | `{c.top_score:.4f}` | **{badge}** | {c.notes} |"
        )

    lines.extend(["", "## Failed / Edge Cases", ""])
    if not failed_cases:
        lines.append(
            "No failed cases in this run. All in-scope questions matched expected sources and all out-of-scope questions triggered `insufficient_evidence: true`."
        )
    else:
        for fc in failed_cases:
            lines.append(
                f"- **{fc.id}** (`{fc.category}`): *{fc.question}* — {fc.notes}"
            )

    lines.extend(
        [
            "",
            "## Known Limitations & Calibration Notes",
            "",
            "- In `mock` mode, retrieval uses deterministic 512-dim signed feature-hashing embeddings (unigrams, bigrams, and character 4-grams) with cosine similarity. Highly abstract paraphrases that share zero domain vocabulary with indexed documents can score lower than neural embeddings.",
            "- Switching `LLM_PROVIDER=openai` or `LLM_PROVIDER=gemini` with an API key enables neural dense embeddings while keeping the exact same evaluation harness and citation pipeline.",
            "",
        ]
    )

    md_path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    result = run_evaluation()
    m = result.metrics
    gate_by_metric = {g.metric: g for g in result.gate_checks}
    print("=== RAG Evaluation Completed ===")
    print(f"Total cases: {m.total_cases} (in-scope: {m.in_scope_cases}, out-of-scope: {m.out_of_scope_cases})")
    print(
        f"Recall@3:                 {m.recall_at_3 * 100:.1f}% "
        f"(min >= {MIN_RECALL_AT_K * 100:.1f}%) [{gate_by_metric['recall_at_3'].status}]"
    )
    print(
        f"Citation Accuracy:        {m.citation_accuracy * 100:.1f}% "
        f"(min >= {MIN_CITATION_ACCURACY * 100:.1f}%) [{gate_by_metric['citation_accuracy'].status}]"
    )
    print(
        f"Out-of-scope Refusal:     {m.out_of_scope_refusal_rate * 100:.1f}% "
        f"(min >= {MIN_REFUSAL_RATE * 100:.1f}%) [{gate_by_metric['out_of_scope_refusal_rate'].status}]"
    )
    print(f"Avg top score (in/oos):   {m.avg_top_score_in_scope:.4f} / {m.avg_top_score_out_of_scope:.4f}")
    print(f"Overall Regression Gate:  {result.overall_status}")
    if result.overall_status != "PASS":
        sys.exit(1)
