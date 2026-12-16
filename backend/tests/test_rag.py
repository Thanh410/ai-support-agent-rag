from __future__ import annotations

import io
from pypdf import PdfWriter


def build_valid_pdf_bytes(text: str = "NovaTech VIP Lounge Policy: Gold tier members receive free overnight courier shipping.") -> bytes:
    """Create a minimal valid single-page PDF with extractable text using pure PDF syntax + pypdf."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
    pdf_parts = [
        b"%PDF-1.4\n",
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1")
        + stream
        + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    offsets = []
    out = bytearray()
    out.extend(pdf_parts[0])
    for part in pdf_parts[1:]:
        offsets.append(len(out))
        out.extend(part)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer << /Size {len(offsets) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "latin-1"
        )
    )
    return bytes(out)


def test_seeded_documents_and_semantic_search(client):
    resp = client.get("/api/documents")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_documents"] == 4
    assert data["total_chunks"] >= 8
    filenames = {d["filename"] for d in data["documents"]}
    assert filenames == {
        "shipping_policy.md",
        "return_refund_policy.md",
        "warranty_policy.md",
        "payment_account_faq.md",
    }

    search_resp = client.post(
        "/api/documents/search",
        json={"query": "How many days do I have to return hardware?", "top_k": 3},
    )
    assert search_resp.status_code == 200
    sdata = search_resp.json()
    assert sdata["insufficient_evidence"] is False
    assert len(sdata["results"]) == 3
    assert sdata["results"][0]["filename"] == "return_refund_policy.md"
    assert sdata["results"][0]["score"] >= sdata["threshold"]


def test_upload_valid_md_txt_and_pdf(client):
    md_resp = client.post(
        "/api/documents/upload",
        files={
            "file": (
                "enterprise_sla.md",
                b"# Enterprise SLA\n\nPlatinum enterprise accounts receive 99.95% uptime SLA and a 1-hour incident response guarantee.",
                "text/markdown",
            )
        },
    )
    assert md_resp.status_code == 200
    assert md_resp.json()["document"]["filename"] == "enterprise_sla.md"
    assert md_resp.json()["document"]["chunk_count"] >= 1

    txt_resp = client.post(
        "/api/documents/upload",
        files={
            "file": (
                "store_credits.txt",
                b"Store credits issued from promotional referrals expire 180 calendar days after issuance.",
                "text/plain",
            )
        },
    )
    assert txt_resp.status_code == 200
    assert txt_resp.json()["document"]["filename"] == "store_credits.txt"

    pdf_bytes = build_valid_pdf_bytes()
    pdf_resp = client.post(
        "/api/documents/upload",
        files={"file": ("vip_lounge.pdf", pdf_bytes, "application/pdf")},
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.json()["document"]["filename"] == "vip_lounge.pdf"

    # Query newly indexed PDF content and verify citation
    rag_resp = client.post(
        "/api/rag/query",
        json={"query": "What shipping benefit do Gold tier VIP lounge members receive?"},
    )
    assert rag_resp.status_code == 200
    rdata = rag_resp.json()
    assert rdata["insufficient_evidence"] is False
    assert any(c["filename"] == "vip_lounge.pdf" for c in rdata["citations"])
    assert "overnight" in rdata["answer"].lower()


def test_upload_validation_rejects_empty_invalid_ext_and_corrupt_pdf(client):
    empty_resp = client.post(
        "/api/documents/upload",
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty_resp.status_code == 400
    assert "empty" in empty_resp.json()["detail"].lower()

    whitespace_resp = client.post(
        "/api/documents/upload",
        files={"file": ("spaces.md", b"   \n\t  ", "text/markdown")},
    )
    assert whitespace_resp.status_code == 400

    bad_ext_resp = client.post(
        "/api/documents/upload",
        files={"file": ("script.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert bad_ext_resp.status_code == 400
    assert "unsupported" in bad_ext_resp.json()["detail"].lower()

    corrupt_pdf_resp = client.post(
        "/api/documents/upload",
        files={"file": ("broken.pdf", b"%PDF-1.4\nnot-a-valid-pdf-stream", "application/pdf")},
    )
    assert corrupt_pdf_resp.status_code == 400
    assert "pdf" in corrupt_pdf_resp.json()["detail"].lower()

    # Blank PDF with zero extractable text must also be rejected cleanly
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    blank_pdf_resp = client.post(
        "/api/documents/upload",
        files={"file": ("blank.pdf", buf.getvalue(), "application/pdf")},
    )
    assert blank_pdf_resp.status_code == 400


def test_rag_query_valid_citations_and_out_of_scope_refusal(client):
    in_scope = client.post(
        "/api/rag/query",
        json={"query": "How long is the warranty on refurbished products?"},
    )
    assert in_scope.status_code == 200
    body = in_scope.json()
    assert body["insufficient_evidence"] is False
    assert len(body["citations"]) >= 1
    assert body["citations"][0]["filename"] == "warranty_policy.md"
    assert isinstance(body["citations"][0]["chunk_index"], int)
    assert body["citations"][0]["char_end"] > body["citations"][0]["char_start"]
    assert "6-month" in body["answer"]

    oos = client.post(
        "/api/rag/query",
        json={"query": "What is the recipe for French onion soup with gruyere cheese?"},
    )
    assert oos.status_code == 200
    oos_body = oos.json()
    assert oos_body["insufficient_evidence"] is True
    assert oos_body["citations"] == []
    assert "insufficient evidence" in oos_body["answer"].lower()
