# RAG Evaluation Report

- **Generated at:** `2026-12-17T06:53:22.376630+00:00`
- **Dataset Version:** `v1.2` (15 cases)
- **Prompt Version:** `v2_strict_grounded`
- **LLM / Embedding Provider:** `mock`
- **Similarity Threshold:** `0.22`
- **Top-K:** `3`
- **Overall Regression Gate:** **PASS** (`PASS`)
- **Avg Latency:** `13.58 ms` · **Avg Tokens / Req:** `337` · **Est. Cost / 1K Chats:** `$0.0911` (`$0.00` on Local Ollama)
- **Rerun Command:** `cd backend && .\.venv\Scripts\python eval/run_rag_eval.py`

## Summary Metrics & Regression Thresholds

| Metric | Score | Min Threshold | Status | Details |
| --- | --- | --- | --- | --- |
| **Recall@3** | **100.0%** | `>= 90.0%` | **PASS** | In-scope cases: 12 |
| **Citation Accuracy** | **100.0%** | `>= 90.0%` | **PASS** | Expected keywords verified strictly on cited chunks (excluding answer text) |
| **Out-of-scope Refusal Rate** | **100.0%** | `>= 90.0%` | **PASS** | Out-of-scope cases: 3 |
| **Avg Top Score (In-scope)** | `0.3791` | `>= 0.22` | **INFO** | Higher indicates stronger retrieval signal |
| **Avg Top Score (Out-of-scope)** | `0.1258` | `< 0.22` | **INFO** | Must stay below threshold `0.22` |

## Per-Case Results

| ID | Category | Expected Source | Top Retrieved | Top Score | Status | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| EVAL-01 | shipping | shipping_policy.md | `shipping_policy.md` | `0.3621` | **PASS** | Top citation: shipping_policy.md (score=0.3621, cited_chunk_kw=3/3) |
| EVAL-02 | shipping | shipping_policy.md | `shipping_policy.md` | `0.3170` | **PASS** | Top citation: shipping_policy.md (score=0.3170, cited_chunk_kw=3/3) |
| EVAL-03 | shipping | shipping_policy.md | `shipping_policy.md` | `0.3720` | **PASS** | Top citation: shipping_policy.md (score=0.3720, cited_chunk_kw=3/3) |
| EVAL-04 | returns | return_refund_policy.md | `return_refund_policy.md` | `0.3609` | **PASS** | Top citation: return_refund_policy.md (score=0.3609, cited_chunk_kw=3/3) |
| EVAL-05 | returns | return_refund_policy.md | `return_refund_policy.md` | `0.4921` | **PASS** | Top citation: return_refund_policy.md (score=0.4921, cited_chunk_kw=3/3) |
| EVAL-06 | returns | return_refund_policy.md | `return_refund_policy.md` | `0.2872` | **PASS** | Top citation: return_refund_policy.md (score=0.2872, cited_chunk_kw=3/3) |
| EVAL-07 | returns | return_refund_policy.md | `return_refund_policy.md` | `0.4863` | **PASS** | Top citation: return_refund_policy.md (score=0.4863, cited_chunk_kw=2/2) |
| EVAL-08 | warranty | warranty_policy.md | `warranty_policy.md` | `0.4095` | **PASS** | Top citation: warranty_policy.md (score=0.4095, cited_chunk_kw=3/3) |
| EVAL-09 | warranty | warranty_policy.md | `warranty_policy.md` | `0.3676` | **PASS** | Top citation: warranty_policy.md (score=0.3676, cited_chunk_kw=3/3) |
| EVAL-10 | warranty | warranty_policy.md | `warranty_policy.md` | `0.4502` | **PASS** | Top citation: warranty_policy.md (score=0.4502, cited_chunk_kw=3/3) |
| EVAL-11 | payment_account | payment_account_faq.md | `payment_account_faq.md` | `0.3528` | **PASS** | Top citation: payment_account_faq.md (score=0.3528, cited_chunk_kw=3/3) |
| EVAL-12 | payment_account | payment_account_faq.md | `payment_account_faq.md` | `0.2920` | **PASS** | Top citation: payment_account_faq.md (score=0.2920, cited_chunk_kw=3/3) |
| EVAL-13 | out_of_scope | `OUT_OF_SCOPE` | `shipping_policy.md` | `0.1191` | **PASS** | Correctly refused (top_score=0.1191 < 0.22) |
| EVAL-14 | out_of_scope | `OUT_OF_SCOPE` | `payment_account_faq.md` | `0.0996` | **PASS** | Correctly refused (top_score=0.0996 < 0.22) |
| EVAL-15 | out_of_scope | `OUT_OF_SCOPE` | `warranty_policy.md` | `0.1586` | **PASS** | Correctly refused (top_score=0.1586 < 0.22) |

## Failed / Edge Cases

No failed cases in this run. All in-scope questions matched expected sources and all out-of-scope questions triggered `insufficient_evidence: true`.

## Known Limitations & Calibration Notes

- In `mock` mode, retrieval uses deterministic 512-dim signed feature-hashing embeddings (unigrams, bigrams, and character 4-grams) with cosine similarity. Highly abstract paraphrases that share zero domain vocabulary with indexed documents can score lower than neural embeddings.
- Switching `LLM_PROVIDER=openai`, `gemini`, or `ollama` enables neural dense embeddings while keeping the exact same evaluation harness, prompt version gates, and citation pipeline.
