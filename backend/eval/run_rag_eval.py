"""Offline & Live RAG Evaluation Runner with Prompt Versioning & Cost Observatory.

Indexes `backend/sample_data/` into an isolated temporary SQLite database,
evaluates `eval/eval_dataset.json` (dataset v1.2), computes Recall@3, Citation Accuracy,
Out-of-scope Refusal Rate, Latency, Token Usage, and Estimated Cost / 1K Chats,
and writes `eval/eval_report.json` + `eval/EVAL_REPORT.md`.

Usage:
    cd backend
    python eval/run_rag_eval.py
    python eval/run_rag_eval.py --prompt-version v2_broken
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.eval import (
    EvalGateCheck,
    EvalMetrics,
    EvalReportResponse,
    EvalThresholds,
)
from app.services.eval_service import (
    DATASET_VERSION,
    MIN_CITATION_ACCURACY,
    MIN_RECALL_AT_K,
    MIN_REFUSAL_RATE,
    PROMPT_SPECS,
    PromptVersionId,
    evaluate_citation_keywords,
    evaluate_regression_gates as _evaluate_regression_gates_4,
    run_prompt_evaluation,
)

RERUN_COMMAND = "cd backend && .\\.venv\\Scripts\\python eval/run_rag_eval.py"


def evaluate_regression_gates(
    metrics: EvalMetrics,
    *,
    min_recall_at_k: float = MIN_RECALL_AT_K,
    min_citation_accuracy: float = MIN_CITATION_ACCURACY,
    min_refusal_rate: float = MIN_REFUSAL_RATE,
) -> tuple[EvalThresholds, list[EvalGateCheck], str]:
    """Backwards-compatible 3-tuple gate evaluator."""
    thresholds, gate_checks, overall_status, _ = _evaluate_regression_gates_4(
        metrics,
        min_recall_at_k=min_recall_at_k,
        min_citation_accuracy=min_citation_accuracy,
        min_refusal_rate=min_refusal_rate,
    )
    return thresholds, gate_checks, overall_status


def run_evaluation(
    prompt_version: PromptVersionId = "v2_strict_grounded",
    *,
    write_output: bool | None = None,
) -> EvalReportResponse:
    report, _, _ = run_prompt_evaluation(
        prompt_version=prompt_version,
        dataset_path=BACKEND_DIR / "eval" / "eval_dataset.json",
        sample_data_dir=BACKEND_DIR / "sample_data",
        rerun_command=RERUN_COMMAND,
    )
    should_write = (
        write_output
        if write_output is not None
        else (prompt_version == "v2_strict_grounded")
    )
    if should_write:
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
        f"- **Dataset Version:** `{report.dataset_version}` ({m.total_cases} cases)",
        f"- **Prompt Version:** `{report.prompt_version}`",
        f"- **LLM / Embedding Provider:** `{report.llm_provider}`",
        f"- **Similarity Threshold:** `{report.threshold}`",
        f"- **Top-K:** `{report.top_k}`",
        f"- **Overall Regression Gate:** **{report.overall_status}** (`{report.gate_status}`)",
        f"- **Avg Latency:** `{report.avg_latency_ms:.2f} ms` · **Avg Tokens / Req:** `{report.avg_tokens_per_request}` · **Est. Cost / 1K Chats:** `${report.estimated_cost_per_1k_chats_usd:.4f}` (`$0.00` on Local Ollama)",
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
            "- Switching `LLM_PROVIDER=openai`, `gemini`, or `ollama` enables neural dense embeddings while keeping the exact same evaluation harness, prompt version gates, and citation pipeline.",
            "",
        ]
    )

    md_path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run RAG Evaluation & Prompt Version Regression Gate"
    )
    parser.add_argument(
        "--prompt-version",
        choices=list(PROMPT_SPECS.keys()),
        default="v2_strict_grounded",
        help="Prompt version to evaluate (default: v2_strict_grounded)",
    )
    parser.add_argument(
        "--write-report",
        action="store_true",
        help="Write eval_report.json and EVAL_REPORT.md even for non-production prompt versions",
    )
    args = parser.parse_args(argv)

    write_flag = True if args.write_report else None
    result = run_evaluation(
        prompt_version=args.prompt_version,
        write_output=write_flag,
    )
    m = result.metrics
    gate_by_metric = {g.metric: g for g in result.gate_checks}
    print(f"=== RAG Evaluation Completed (dataset={DATASET_VERSION}, prompt={result.prompt_version}) ===")
    print(
        f"Total cases: {m.total_cases} "
        f"(in-scope: {m.in_scope_cases}, out-of-scope: {m.out_of_scope_cases})"
    )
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
    print(
        f"Avg top score (in/oos):   {m.avg_top_score_in_scope:.4f} / "
        f"{m.avg_top_score_out_of_scope:.4f}"
    )
    print(
        f"Latency / Tokens / Cost:  {result.avg_latency_ms:.2f} ms | "
        f"{result.avg_tokens_per_request} tok/req | "
        f"${result.estimated_cost_per_1k_chats_usd:.4f} / 1K chats ($0.00 on Local Ollama)"
    )
    print(
        f"Overall Regression Gate:  {result.overall_status} (gate_status={result.gate_status})"
    )
    return 0 if result.overall_status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
