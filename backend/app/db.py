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
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_messages_session_id ON messages(session_id);

                CREATE TABLE IF NOT EXISTS handoff_tickets (
                    ticket_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
                    reason TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    priority TEXT NOT NULL DEFAULT 'normal',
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
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_sessions_owner_id ON sessions(owner_id);"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_logs_owner_id ON request_logs(owner_id);"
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

    def health_stats(self) -> dict[str, Any]:
        with self.connection() as conn:
            conn.execute("SELECT 1").fetchone()
            doc_count = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            chunk_count = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
            order_count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
            session_count = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        return {
            "database": "connected",
            "document_count": int(doc_count),
            "chunk_count": int(chunk_count),
            "order_count": int(order_count),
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
