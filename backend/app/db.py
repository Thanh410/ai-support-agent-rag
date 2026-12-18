from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


SAMPLE_ORDERS: list[dict[str, Any]] = [
    {
        "order_id": "ORD-1001",
        "customer_name": "Minh Nguyen",
        "customer_email": "minh.nguyen@example.com",
        "status": "delivered",
        "items": [
            {"sku": "NT-ANC-01", "name": "NovaTech ANC Wireless Headphones", "qty": 1, "unit_price": 249.00}
        ],
        "total_amount": 249.00,
        "currency": "USD",
        "carrier": "FedEx",
        "tracking_number": "FDX-994102883",
        "estimated_delivery": "2026-12-10",
        "last_update": "2026-12-10T14:22:00Z",
        "notes": "Delivered to front porch and signed by recipient.",
    },
    {
        "order_id": "ORD-1002",
        "customer_name": "Elena Tran",
        "customer_email": "elena.tran@example.com",
        "status": "in_transit",
        "items": [
            {"sku": "NT-KB-PRO", "name": "NovaTech Mechanical Keyboard Pro", "qty": 1, "unit_price": 149.00},
            {"sku": "NT-CBL-USBC", "name": "Braided USB-C Cable 2m", "qty": 1, "unit_price": 19.50},
        ],
        "total_amount": 168.50,
        "currency": "USD",
        "carrier": "UPS",
        "tracking_number": "1Z999AA10123456784",
        "estimated_delivery": "2026-12-19",
        "last_update": "2026-12-16T09:15:00Z",
        "notes": "Departed regional sort facility in Newark, NJ.",
    },
    {
        "order_id": "ORD-1003",
        "customer_name": "David Park",
        "customer_email": "david.park@example.com",
        "status": "processing",
        "items": [
            {"sku": "NT-MON-27", "name": "NovaTech UltraSharp 27-inch 4K USB-C Monitor", "qty": 1, "unit_price": 429.00}
        ],
        "total_amount": 429.00,
        "currency": "USD",
        "carrier": "FedEx",
        "tracking_number": None,
        "estimated_delivery": "2026-12-22",
        "last_update": "2026-12-16T08:05:00Z",
        "notes": "Packing at warehouse; shipping address updates are still allowed before pickup.",
    },
    {
        "order_id": "ORD-1004",
        "customer_name": "Sarah Lin",
        "customer_email": "sarah.lin@example.com",
        "status": "cancelled",
        "items": [
            {"sku": "NT-MS-ERG", "name": "NovaTech Ergonomic Vertical Mouse", "qty": 1, "unit_price": 79.00}
        ],
        "total_amount": 79.00,
        "currency": "USD",
        "carrier": None,
        "tracking_number": None,
        "estimated_delivery": None,
        "last_update": "2026-12-14T16:40:00Z",
        "notes": "Cancelled at customer request prior to shipment. Full refund initiated (3-5 business days).",
    },
    {
        "order_id": "ORD-1005",
        "customer_name": "Lukas Weber",
        "customer_email": "lukas.weber@example.com",
        "status": "delayed",
        "items": [
            {"sku": "NT-HUB-G3", "name": "NovaTech Smart Home Hub Gen 3", "qty": 1, "unit_price": 129.00}
        ],
        "total_amount": 129.00,
        "currency": "USD",
        "carrier": "DHL Express",
        "tracking_number": "DHL-774820195",
        "estimated_delivery": "2026-12-24",
        "last_update": "2026-12-15T21:30:00Z",
        "notes": "Delayed due to severe winter weather at regional transit hub. Revised ETA provided.",
    },
]

SAMPLE_APPOINTMENTS: list[dict[str, Any]] = [
    {
        "appointment_id": "APT-2001",
        "patient_name": "Linh Pham",
        "patient_email": "linh.pham@example.com",
        "doctor_name": "Dr. Hannah Morales",
        "department": "Cardiology",
        "visit_type": "in_person",
        "scheduled_at": "2026-12-20T10:30:00Z",
        "location": "NovaCare Downtown Medical Center — Suite 402",
        "status": "confirmed",
        "insurance_plan": "BlueCross BlueShield PPO",
        "copay_amount": 30.00,
        "notes": "Please arrive 15 minutes early with photo ID and insurance card. Fasting is not required.",
    },
    {
        "appointment_id": "APT-2002",
        "patient_name": "Marcus Chen",
        "patient_email": "marcus.chen@example.com",
        "doctor_name": "Dr. Kevin Patel",
        "department": "Dermatology",
        "visit_type": "telehealth",
        "scheduled_at": "2026-12-21T14:00:00Z",
        "location": "NovaCare Virtual Telehealth Clinic",
        "status": "reschedule_requested",
        "insurance_plan": "Aetna HMO",
        "copay_amount": 25.00,
        "notes": "HIPAA video link will be emailed 30 minutes prior to visit. Patient asked to confirm afternoon slot.",
    },
]

SAMPLE_INVOICES: list[dict[str, Any]] = [
    {
        "invoice_id": "INV-3001",
        "account_name": "Acme Robotics Inc.",
        "billing_email": "ap@acmerobotics.example.com",
        "plan_name": "Enterprise Annual",
        "seat_count": 120,
        "amount": 14400.00,
        "currency": "USD",
        "status": "overdue",
        "due_date": "2026-12-10",
        "payment_terms": "Net-30 ACH / Wire Transfer",
        "account_manager": "claire.wu@novacloud.io",
        "notes": "Invoice is 7 days past due. 15-day grace period is active through 2026-12-25 with zero service interruption.",
    },
    {
        "invoice_id": "INV-3002",
        "account_name": "BrightPath Logistics",
        "billing_email": "finance@brightpath.example.com",
        "plan_name": "Pro Monthly",
        "seat_count": 35,
        "amount": 2450.00,
        "currency": "USD",
        "status": "paid",
        "due_date": "2026-12-01",
        "payment_terms": "Auto-Pay Corporate Visa",
        "account_manager": "daniel.cho@novacloud.io",
        "notes": "Paid in full on 2026-12-01. Workspace is eligible for pro-rated mid-cycle seat upgrades anytime.",
    },
]


class Database:
    """Parameterized SQLite database wrapper for documents, chunks, orders, sessions, and logs."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    content_type TEXT NOT NULL,
                    file_size INTEGER NOT NULL,
                    chunk_count INTEGER NOT NULL,
                    content_hash TEXT NOT NULL,
                    industry TEXT NOT NULL DEFAULT 'ecommerce',
                    owner_id TEXT NOT NULL DEFAULT 'system',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chunks (
                    id TEXT PRIMARY KEY,
                    doc_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    filename TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    char_start INTEGER NOT NULL,
                    char_end INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    embedding_json TEXT NOT NULL,
                    industry TEXT NOT NULL DEFAULT 'ecommerce',
                    owner_id TEXT NOT NULL DEFAULT 'system',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_chunks_doc_id ON chunks(doc_id);

                CREATE TABLE IF NOT EXISTS orders (
                    order_id TEXT PRIMARY KEY,
                    customer_name TEXT NOT NULL,
                    customer_email TEXT NOT NULL,
                    status TEXT NOT NULL,
                    items_json TEXT NOT NULL,
                    total_amount REAL NOT NULL,
                    currency TEXT NOT NULL,
                    carrier TEXT,
                    tracking_number TEXT,
                    estimated_delivery TEXT,
                    last_update TEXT NOT NULL,
                    notes TEXT
                );

                CREATE TABLE IF NOT EXISTS appointments (
                    appointment_id TEXT PRIMARY KEY,
                    patient_name TEXT NOT NULL,
                    patient_email TEXT NOT NULL,
                    doctor_name TEXT NOT NULL,
                    department TEXT NOT NULL,
                    visit_type TEXT NOT NULL,
                    scheduled_at TEXT NOT NULL,
                    location TEXT NOT NULL,
                    status TEXT NOT NULL,
                    insurance_plan TEXT NOT NULL,
                    copay_amount REAL NOT NULL,
                    notes TEXT
                );

                CREATE TABLE IF NOT EXISTS invoices (
                    invoice_id TEXT PRIMARY KEY,
                    account_name TEXT NOT NULL,
                    billing_email TEXT NOT NULL,
                    plan_name TEXT NOT NULL,
                    seat_count INTEGER NOT NULL,
                    amount REAL NOT NULL,
                    currency TEXT NOT NULL,
                    status TEXT NOT NULL,
                    due_date TEXT NOT NULL,
                    payment_terms TEXT NOT NULL,
                    account_manager TEXT NOT NULL,
                    notes TEXT
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL DEFAULT 'anonymous',
                    title TEXT NOT NULL,
                    active_order_id TEXT,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    citations_json TEXT NOT NULL DEFAULT '[]',
                    tool_calls_json TEXT NOT NULL DEFAULT '[]',
                    insufficient_evidence INTEGER NOT NULL DEFAULT 0,
                    handoff_json TEXT,
                    request_id TEXT,
                    xray_trace_json TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_messages_session_id ON messages(session_id);

                CREATE TABLE IF NOT EXISTS handoff_tickets (
                    ticket_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
                    reason TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    priority TEXT NOT NULL DEFAULT 'medium',
                    ai_draft_reply TEXT NOT NULL DEFAULT '',
                    draft_citations_json TEXT NOT NULL DEFAULT '[]',
                    approved_reply TEXT,
                    resolved_at TEXT,
                    order_ref TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_handoff_session_id ON handoff_tickets(session_id);

                CREATE TABLE IF NOT EXISTS request_logs (
                    id TEXT PRIMARY KEY,
                    request_id TEXT NOT NULL,
                    session_id TEXT,
                    owner_id TEXT NOT NULL DEFAULT 'anonymous',
                    endpoint TEXT NOT NULL,
                    input_message TEXT,
                    tool_calls_json TEXT NOT NULL DEFAULT '[]',
                    handoff_triggered INTEGER NOT NULL DEFAULT 0,
                    handoff_ticket_id TEXT,
                    insufficient_evidence INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL,
                    error_code TEXT,
                    public_message TEXT,
                    error_message TEXT,
                    latency_ms REAL NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_logs_session_id ON request_logs(session_id);
                CREATE INDEX IF NOT EXISTS idx_logs_created_at ON request_logs(created_at DESC);

                CREATE TABLE IF NOT EXISTS session_feedback (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
                    owner_id TEXT NOT NULL,
                    message_id TEXT,
                    rating TEXT NOT NULL CHECK (rating IN ('up', 'down')),
                    comment TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_feedback_session_id ON session_feedback(session_id);
                CREATE INDEX IF NOT EXISTS idx_feedback_owner_id ON session_feedback(owner_id);
                """
            )
            self._ensure_column(
                conn,
                "sessions",
                "owner_id",
                "TEXT NOT NULL DEFAULT 'anonymous'",
            )
            self._ensure_column(
                conn,
                "request_logs",
                "owner_id",
                "TEXT NOT NULL DEFAULT 'anonymous'",
            )
            self._ensure_column(conn, "request_logs", "error_code", "TEXT")
            self._ensure_column(conn, "request_logs", "public_message", "TEXT")
            self._ensure_column(
                conn,
                "documents",
                "industry",
                "TEXT NOT NULL DEFAULT 'ecommerce'",
            )
            self._ensure_column(
                conn,
                "chunks",
                "industry",
                "TEXT NOT NULL DEFAULT 'ecommerce'",
            )
            self._ensure_column(
                conn,
                "documents",
                "owner_id",
                "TEXT NOT NULL DEFAULT 'system'",
            )
            self._ensure_column(
                conn,
                "chunks",
                "owner_id",
                "TEXT NOT NULL DEFAULT 'system'",
            )
            self._ensure_column(
                conn,
                "handoff_tickets",
                "ai_draft_reply",
                "TEXT NOT NULL DEFAULT ''",
            )
            self._ensure_column(
                conn,
                "handoff_tickets",
                "draft_citations_json",
                "TEXT NOT NULL DEFAULT '[]'",
            )
            self._ensure_column(conn, "handoff_tickets", "approved_reply", "TEXT")
            self._ensure_column(conn, "handoff_tickets", "resolved_at", "TEXT")
            self._ensure_column(conn, "handoff_tickets", "order_ref", "TEXT")
            self._ensure_column(conn, "messages", "xray_trace_json", "TEXT")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_sessions_owner_id ON sessions(owner_id);"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_logs_owner_id ON request_logs(owner_id);"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_documents_industry ON documents(industry);"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_chunks_industry ON chunks(industry);"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_documents_owner_id ON documents(owner_id);"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_chunks_owner_id ON chunks(owner_id);"
            )

    @staticmethod
    def _ensure_column(
        conn: sqlite3.Connection, table: str, column: str, definition: str
    ) -> None:
        cols = {
            row["name"]
            for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
        }
        if column not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def seed_orders_if_empty(self) -> int:
        with self.connection() as conn:
            count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
            if count > 0:
                return 0
            for order in SAMPLE_ORDERS:
                conn.execute(
                    """
                    INSERT INTO orders (
                        order_id, customer_name, customer_email, status, items_json,
                        total_amount, currency, carrier, tracking_number,
                        estimated_delivery, last_update, notes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        order["order_id"],
                        order["customer_name"],
                        order["customer_email"],
                        order["status"],
                        json.dumps(order["items"]),
                        order["total_amount"],
                        order["currency"],
                        order["carrier"],
                        order["tracking_number"],
                        order["estimated_delivery"],
                        order["last_update"],
                        order["notes"],
                    ),
                )
            return len(SAMPLE_ORDERS)

    def seed_industry_records_if_empty(self) -> dict[str, int]:
        seeded = {"appointments": 0, "invoices": 0}
        with self.connection() as conn:
            apt_count = conn.execute("SELECT COUNT(*) FROM appointments").fetchone()[0]
            if apt_count == 0:
                for apt in SAMPLE_APPOINTMENTS:
                    conn.execute(
                        """
                        INSERT INTO appointments (
                            appointment_id, patient_name, patient_email, doctor_name,
                            department, visit_type, scheduled_at, location, status,
                            insurance_plan, copay_amount, notes
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            apt["appointment_id"],
                            apt["patient_name"],
                            apt["patient_email"],
                            apt["doctor_name"],
                            apt["department"],
                            apt["visit_type"],
                            apt["scheduled_at"],
                            apt["location"],
                            apt["status"],
                            apt["insurance_plan"],
                            apt["copay_amount"],
                            apt["notes"],
                        ),
                    )
                seeded["appointments"] = len(SAMPLE_APPOINTMENTS)

            inv_count = conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0]
            if inv_count == 0:
                for inv in SAMPLE_INVOICES:
                    conn.execute(
                        """
                        INSERT INTO invoices (
                            invoice_id, account_name, billing_email, plan_name,
                            seat_count, amount, currency, status, due_date,
                            payment_terms, account_manager, notes
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            inv["invoice_id"],
                            inv["account_name"],
                            inv["billing_email"],
                            inv["plan_name"],
                            inv["seat_count"],
                            inv["amount"],
                            inv["currency"],
                            inv["status"],
                            inv["due_date"],
                            inv["payment_terms"],
                            inv["account_manager"],
                            inv["notes"],
                        ),
                    )
                seeded["invoices"] = len(SAMPLE_INVOICES)
        return seeded

    def health_stats(self) -> dict[str, Any]:
        with self.connection() as conn:
            conn.execute("SELECT 1").fetchone()
            doc_count = conn.execute(
                "SELECT COUNT(*) FROM documents WHERE industry = 'ecommerce' AND owner_id = 'system'"
            ).fetchone()[0]
            total_doc_count = conn.execute(
                "SELECT COUNT(*) FROM documents WHERE owner_id = 'system'"
            ).fetchone()[0]
            chunk_count = conn.execute(
                "SELECT COUNT(*) FROM chunks WHERE owner_id = 'system'"
            ).fetchone()[0]
            order_count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
            appointment_count = conn.execute("SELECT COUNT(*) FROM appointments").fetchone()[0]
            invoice_count = conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0]
            session_count = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
            ind_rows = conn.execute(
                "SELECT industry, COUNT(*) AS cnt FROM documents WHERE owner_id = 'system' GROUP BY industry"
            ).fetchall()
        industry_counts = {row["industry"]: int(row["cnt"]) for row in ind_rows}
        return {
            "database": "connected",
            "document_count": int(doc_count),
            "total_document_count": int(total_doc_count),
            "industry_document_counts": industry_counts,
            "chunk_count": int(chunk_count),
            "order_count": int(order_count),
            "appointment_count": int(appointment_count),
            "invoice_count": int(invoice_count),
            "session_count": int(session_count),
        }

    def get_order(self, order_id: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM orders WHERE UPPER(order_id) = UPPER(?)",
                (order_id.strip(),),
            ).fetchone()
            if row is None:
                return None
            return {
                "order_id": row["order_id"],
                "customer_name": row["customer_name"],
                "customer_email": row["customer_email"],
                "status": row["status"],
                "items": json.loads(row["items_json"]),
                "total_amount": row["total_amount"],
                "currency": row["currency"],
                "carrier": row["carrier"],
                "tracking_number": row["tracking_number"],
                "estimated_delivery": row["estimated_delivery"],
                "last_update": row["last_update"],
                "notes": row["notes"],
            }

    def list_orders(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute("SELECT * FROM orders ORDER BY order_id ASC").fetchall()
            return [
                {
                    "order_id": row["order_id"],
                    "customer_name": row["customer_name"],
                    "customer_email": row["customer_email"],
                    "status": row["status"],
                    "items": json.loads(row["items_json"]),
                    "total_amount": row["total_amount"],
                    "currency": row["currency"],
                    "carrier": row["carrier"],
                    "tracking_number": row["tracking_number"],
                    "estimated_delivery": row["estimated_delivery"],
                    "last_update": row["last_update"],
                    "notes": row["notes"],
                }
                for row in rows
            ]

    def get_appointment(self, appointment_id: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM appointments WHERE UPPER(appointment_id) = UPPER(?)",
                (appointment_id.strip(),),
            ).fetchone()
            if row is None:
                return None
            return {
                "record_type": "appointment",
                "appointment_id": row["appointment_id"],
                "patient_name": row["patient_name"],
                "patient_email": row["patient_email"],
                "doctor_name": row["doctor_name"],
                "department": row["department"],
                "visit_type": row["visit_type"],
                "scheduled_at": row["scheduled_at"],
                "location": row["location"],
                "status": row["status"],
                "insurance_plan": row["insurance_plan"],
                "copay_amount": row["copay_amount"],
                "notes": row["notes"],
            }

    def list_appointments(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM appointments ORDER BY appointment_id ASC"
            ).fetchall()
            return [
                {
                    "record_type": "appointment",
                    "appointment_id": row["appointment_id"],
                    "patient_name": row["patient_name"],
                    "patient_email": row["patient_email"],
                    "doctor_name": row["doctor_name"],
                    "department": row["department"],
                    "visit_type": row["visit_type"],
                    "scheduled_at": row["scheduled_at"],
                    "location": row["location"],
                    "status": row["status"],
                    "insurance_plan": row["insurance_plan"],
                    "copay_amount": row["copay_amount"],
                    "notes": row["notes"],
                }
                for row in rows
            ]

    def get_invoice(self, invoice_id: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM invoices WHERE UPPER(invoice_id) = UPPER(?)",
                (invoice_id.strip(),),
            ).fetchone()
            if row is None:
                return None
            return {
                "record_type": "invoice",
                "invoice_id": row["invoice_id"],
                "account_name": row["account_name"],
                "billing_email": row["billing_email"],
                "plan_name": row["plan_name"],
                "seat_count": row["seat_count"],
                "amount": row["amount"],
                "currency": row["currency"],
                "status": row["status"],
                "due_date": row["due_date"],
                "payment_terms": row["payment_terms"],
                "account_manager": row["account_manager"],
                "notes": row["notes"],
            }

    def list_invoices(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM invoices ORDER BY invoice_id ASC"
            ).fetchall()
            return [
                {
                    "record_type": "invoice",
                    "invoice_id": row["invoice_id"],
                    "account_name": row["account_name"],
                    "billing_email": row["billing_email"],
                    "plan_name": row["plan_name"],
                    "seat_count": row["seat_count"],
                    "amount": row["amount"],
                    "currency": row["currency"],
                    "status": row["status"],
                    "due_date": row["due_date"],
                    "payment_terms": row["payment_terms"],
                    "account_manager": row["account_manager"],
                    "notes": row["notes"],
                }
                for row in rows
            ]

    def get_business_record(self, record_id: str) -> dict[str, Any] | None:
        normalized = record_id.strip().upper()
        if normalized.startswith("APT-"):
            return self.get_appointment(normalized)
        if normalized.startswith("INV-"):
            return self.get_invoice(normalized)
        order = self.get_order(normalized)
        if order is not None:
            order["record_type"] = "order"
        return order
