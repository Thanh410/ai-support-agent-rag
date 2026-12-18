from __future__ import annotations

import sqlite3
from pathlib import Path

from app.config import DEFAULT_MAX_UPLOAD_BYTES
from app.db import Database
from tests.test_rag import build_valid_pdf_bytes


def test_default_upload_limit_is_2mb_and_enforced(make_client):
    assert DEFAULT_MAX_UPLOAD_BYTES == 2 * 1024 * 1024

    client = make_client(auto_seed=True)
    # Slightly over 2 MB must be rejected with HTTP 413
    oversized_payload = b"A" * (DEFAULT_MAX_UPLOAD_BYTES + 128)
    resp = client.post(
        "/api/documents/upload",
        params={"industry": "ecommerce"},
        files={"file": ("oversized_policy.txt", oversized_payload, "text/plain")},
    )
    assert resp.status_code == 413
    assert "exceeds maximum allowed size" in resp.json()["detail"].lower()


def test_upload_industry_scoping_and_filename_sanitization_for_md_txt_pdf(client):
    # Upload .md into b2b_saas with traversal-like filename
    md_resp = client.post(
        "/api/documents/upload",
        params={"industry": "b2b_saas"},
        files={
            "file": (
                "../../secrets/custom_saas_addon.md",
                b"# HyperScale Add-on\n\nDedicated VPC peering costs $499 per month with 15-minute P1 paging.",
                "text/markdown",
            )
        },
    )
    assert md_resp.status_code == 200
    md_doc = md_resp.json()["document"]
    assert md_doc["filename"] == "custom_saas_addon.md"
    assert md_doc["industry"] == "b2b_saas"
    assert md_doc["is_custom"] is True
    assert md_doc["chunk_count"] >= 1

    # Upload .txt into healthcare with Windows-style traversal path
    txt_resp = client.post(
        "/api/documents/upload",
        params={"industry": "healthcare"},
        files={
            "file": (
                "..\\..\\dental_copay.txt",
                b"NovaCare Dental Preventive Cleaning is covered 100% twice per calendar year with zero deductible.",
                "text/plain",
            )
        },
    )
    assert txt_resp.status_code == 200
    txt_doc = txt_resp.json()["document"]
    assert txt_doc["filename"] == "dental_copay.txt"
    assert txt_doc["industry"] == "healthcare"
    assert txt_doc["is_custom"] is True

    # Upload .pdf into ecommerce
    pdf_bytes = build_valid_pdf_bytes(
        "NovaTech Platinum Drone Courier delivers replacement keyboards within 4 hours in Seattle."
    )
    pdf_resp = client.post(
        "/api/documents/upload",
        params={"industry": "ecommerce"},
        files={"file": ("drone_courier.pdf", pdf_bytes, "application/pdf")},
    )
    assert pdf_resp.status_code == 200
    pdf_doc = pdf_resp.json()["document"]
    assert pdf_doc["filename"] == "drone_courier.pdf"
    assert pdf_doc["industry"] == "ecommerce"
    assert pdf_doc["is_custom"] is True

    # Verify industry filtering in GET /api/documents
    saas_docs = client.get("/api/documents", params={"industry": "b2b_saas"}).json()
    saas_names = {d["filename"] for d in saas_docs["documents"]}
    assert "custom_saas_addon.md" in saas_names
    assert "dental_copay.txt" not in saas_names
    assert "drone_courier.pdf" not in saas_names

    hc_docs = client.get("/api/documents", params={"industry": "healthcare"}).json()
    hc_names = {d["filename"] for d in hc_docs["documents"]}
    assert "dental_copay.txt" in hc_names
    assert "custom_saas_addon.md" not in hc_names

    # Verify chat retrieves the uploaded healthcare .txt document when querying healthcare
    chat_resp = client.post(
        "/api/chat",
        json={
            "message": "Is NovaCare Dental Preventive Cleaning covered with zero deductible?",
            "industry": "healthcare",
        },
    )
    assert chat_resp.status_code == 200
    chat_body = chat_resp.json()
    assert chat_body["insufficient_evidence"] is False
    assert any(c["filename"] == "dental_copay.txt" for c in chat_body["citations"])
    assert "100%" in chat_body["reply"]


def test_upload_rejects_binary_non_utf8_and_unsupported_types(client):
    # Unsupported JSON extension
    bad_ext = client.post(
        "/api/documents/upload",
        files={"file": ("config.json", b'{"secret": true}', "application/json")},
    )
    assert bad_ext.status_code == 400
    assert "unsupported" in bad_ext.json()["detail"].lower()

    # NUL byte binary payload disguised as .txt
    nul_txt = client.post(
        "/api/documents/upload",
        files={"file": ("fake.txt", b"hello\x00world", "text/plain")},
    )
    assert nul_txt.status_code == 400
    assert "binary" in nul_txt.json()["detail"].lower()

    # Invalid UTF-8 byte sequence disguised as .md
    bad_utf8 = client.post(
        "/api/documents/upload",
        files={"file": ("broken_utf8.md", b"\xff\xfe\xfd\x80", "text/markdown")},
    )
    assert bad_utf8.status_code == 400
    assert "utf-8" in bad_utf8.json()["detail"].lower()


def test_uploaded_documents_are_strictly_isolated_across_principals(make_client):
    anon = make_client(authenticate=False)
    auth_a = anon.post("/api/auth/session").json()
    auth_b = anon.post("/api/auth/session").json()

    headers_a = {"Authorization": f"Bearer {auth_a['token']}"}
    headers_b_spoofed = {
        "Authorization": f"Bearer {auth_b['token']}",
        "X-Client-Id": auth_a["principal_id"],
    }

    # Unauthenticated upload must fail with 401
    unauth = anon.post(
        "/api/documents/upload",
        files={"file": ("unauth.txt", b"should never index", "text/plain")},
    )
    assert unauth.status_code == 401

    # Principal A uploads a confidential PDF + TXT policy
    secret_phrase = "ZephyrQuantumOverride9911 grants instant $7500 executive refund waiver."
    upload_txt = anon.post(
        "/api/documents/upload",
        params={"industry": "ecommerce"},
        headers=headers_a,
        files={
            "file": (
                "principal_a_secret.txt",
                secret_phrase.encode("utf-8"),
                "text/plain",
            )
        },
    )
    assert upload_txt.status_code == 200
    assert upload_txt.json()["document"]["is_custom"] is True

    secret_pdf = build_valid_pdf_bytes(
        "OrionApexVault8822 approves private jet courier replacements for Principal A."
    )
    upload_pdf = anon.post(
        "/api/documents/upload",
        params={"industry": "ecommerce"},
        headers=headers_a,
        files={"file": ("principal_a_vault.pdf", secret_pdf, "application/pdf")},
    )
    assert upload_pdf.status_code == 200

    # Principal A sees both uploaded docs in /api/documents and retrieves them in search, rag/query, and chat
    docs_a = anon.get(
        "/api/documents", params={"industry": "all"}, headers=headers_a
    ).json()
    names_a = {d["filename"] for d in docs_a["documents"]}
    assert "principal_a_secret.txt" in names_a
    assert "principal_a_vault.pdf" in names_a

    rag_a = anon.post(
        "/api/rag/query",
        headers=headers_a,
        json={"query": "What does ZephyrQuantumOverride9911 grant?", "industry": "ecommerce"},
    ).json()
    assert rag_a["insufficient_evidence"] is False
    assert any(c["filename"] == "principal_a_secret.txt" for c in rag_a["citations"])

    chat_a = anon.post(
        "/api/chat",
        headers=headers_a,
        json={"message": "Explain OrionApexVault8822 courier replacement.", "industry": "ecommerce"},
    ).json()
    assert chat_a["insufficient_evidence"] is False
    assert any(c["filename"] == "principal_a_vault.pdf" for c in chat_a["citations"])

    # Principal B (even with spoofed X-Client-Id) MUST NOT see Principal A's uploads anywhere
    docs_b = anon.get(
        "/api/documents", params={"industry": "all"}, headers=headers_b_spoofed
    ).json()
    names_b = {d["filename"] for d in docs_b["documents"]}
    assert "principal_a_secret.txt" not in names_b
    assert "principal_a_vault.pdf" not in names_b
    assert all(d["is_custom"] is False for d in docs_b["documents"])

    search_b = anon.post(
        "/api/documents/search",
        headers=headers_b_spoofed,
        json={"query": "ZephyrQuantumOverride9911 executive refund waiver", "industry": "all"},
    ).json()
    assert all(
        r["filename"] not in {"principal_a_secret.txt", "principal_a_vault.pdf"}
        for r in search_b["results"]
    )

    rag_b = anon.post(
        "/api/rag/query",
        headers=headers_b_spoofed,
        json={"query": "What does ZephyrQuantumOverride9911 grant?"},
    ).json()
    assert rag_b["insufficient_evidence"] is True
    assert rag_b["citations"] == []
    assert "7500" not in rag_b["answer"]

    chat_b = anon.post(
        "/api/chat",
        headers=headers_b_spoofed,
        json={"message": "Explain OrionApexVault8822 courier replacement.", "industry": "ecommerce"},
    ).json()
    assert chat_b["insufficient_evidence"] is True
    assert chat_b["citations"] == []
    assert "private jet" not in chat_b["reply"].lower()

    # Principal B's handoff draft citations also must never leak Principal A's uploads
    handoff_b = anon.post(
        "/api/chat",
        headers=headers_b_spoofed,
        json={
            "message": "ZephyrQuantumOverride9911 billing dispute, connect me to a human agent.",
            "industry": "ecommerce",
        },
    ).json()
    draft_cites = handoff_b["handoff"]["draft_citations"]
    assert all(
        c["filename"] not in {"principal_a_secret.txt", "principal_a_vault.pdf"}
        for c in draft_cites
    )
    assert "7500" not in handoff_b["handoff"]["ai_draft_reply"]

    # Public /health only counts system documents (never leaks custom upload counts)
    health = anon.get("/health").json()
    assert health["document_count"] == 4


def test_legacy_sqlite_documents_schema_migrates_owner_id_to_system(tmp_path: Path):
    db_path = tmp_path / "legacy_docs.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE documents (
            id TEXT PRIMARY KEY,
            filename TEXT NOT NULL,
            content_type TEXT NOT NULL,
            file_size INTEGER NOT NULL,
            chunk_count INTEGER NOT NULL,
            content_hash TEXT NOT NULL,
            industry TEXT NOT NULL DEFAULT 'ecommerce',
            created_at TEXT NOT NULL
        );
        CREATE TABLE chunks (
            id TEXT PRIMARY KEY,
            doc_id TEXT NOT NULL,
            filename TEXT NOT NULL,
            chunk_index INTEGER NOT NULL,
            char_start INTEGER NOT NULL,
            char_end INTEGER NOT NULL,
            content TEXT NOT NULL,
            embedding_json TEXT NOT NULL,
            industry TEXT NOT NULL DEFAULT 'ecommerce',
            created_at TEXT NOT NULL
        );
        """
    )
    conn.commit()
    conn.close()

    db = Database(db_path)
    with db.connection() as check_conn:
        doc_cols = {
            r["name"] for r in check_conn.execute("PRAGMA table_info(documents)").fetchall()
        }
        chunk_cols = {
            r["name"] for r in check_conn.execute("PRAGMA table_info(chunks)").fetchall()
        }
    assert "owner_id" in doc_cols
    assert "owner_id" in chunk_cols
