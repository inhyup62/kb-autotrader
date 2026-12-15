from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterator, List, Optional

from .config import (
    decrypt_secret,
    encrypt_secret,
    get_db_path,
    get_settings_path,
    get_watchlist_path,
)
from .models import AppSettings, OrderRecord, Position, WatchItem, detect_market

_SECRET_FIELDS = {"kb_app_key", "kb_app_secret", "kb_account_no", "telegram_bot_token"}


class AppStorage:
    """설정, 관심종목, 가상계좌 DB를 관리합니다."""

    def __init__(self, db_path: Optional[Path] = None, settings_path: Optional[Path] = None, watchlist_path: Optional[Path] = None):
        self.db_path = db_path or get_db_path()
        self.settings_path = settings_path or get_settings_path()
        self.watchlist_path = watchlist_path or get_watchlist_path()
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS virtual_account (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    cash REAL NOT NULL,
                    initial_cash REAL NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS virtual_positions (
                    code TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    avg_price REAL NOT NULL,
                    highest_price REAL NOT NULL DEFAULT 0,
                    market TEXT NOT NULL DEFAULT 'KR',
                    currency TEXT NOT NULL DEFAULT 'KRW'
                );

                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    side TEXT NOT NULL,
                    code TEXT NOT NULL,
                    name TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    price REAL NOT NULL,
                    fee REAL NOT NULL DEFAULT 0,
                    realized_pnl REAL NOT NULL DEFAULT 0,
                    reason TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'FILLED',
                    market TEXT NOT NULL DEFAULT 'KR',
                    currency TEXT NOT NULL DEFAULT 'KRW'
                );
                """
            )
            # 기존 v1.0 DB 자동 마이그레이션 (market / currency 컬럼 추가)
            self._ensure_column(conn, "virtual_positions", "market", "TEXT NOT NULL DEFAULT 'KR'")
            self._ensure_column(conn, "virtual_positions", "currency", "TEXT NOT NULL DEFAULT 'KRW'")
            self._ensure_column(conn, "orders", "market", "TEXT NOT NULL DEFAULT 'KR'")
            self._ensure_column(conn, "orders", "currency", "TEXT NOT NULL DEFAULT 'KRW'")

            row = conn.execute("SELECT id FROM virtual_account WHERE id = 1").fetchone()
            if row is None:
                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                conn.execute(
                    "INSERT INTO virtual_account (id, cash, initial_cash, updated_at) VALUES (1, ?, ?, ?)",
                    (10_000_000.0, 10_000_000.0, now),
                )

    @staticmethod
    def _ensure_column(conn: sqlite3.Connection, table: str, column: str, col_def: str) -> None:
        cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")

    # --- Settings ---
    def load_settings(self) -> AppSettings:
        if not self.settings_path.exists():
            return AppSettings()
        try:
            raw = json.loads(self.settings_path.read_text(encoding="utf-8"))
        except Exception:
            return AppSettings()

        kwargs = {}
        defaults = asdict(AppSettings())
        for key, default_val in defaults.items():
            if key in raw:
                val = raw[key]
                if key in _SECRET_FIELDS and isinstance(val, str):
                    val = decrypt_secret(val)
                kwargs[key] = val
            else:
                kwargs[key] = default_val
        return AppSettings(**kwargs)

    def save_settings(self, settings: AppSettings) -> None:
        data = asdict(settings)
        for key in _SECRET_FIELDS:
            if data.get(key):
                data[key] = encrypt_secret(str(data[key]))
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        self.settings_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # --- Watchlist ---
    def load_watchlist(self) -> List[WatchItem]:
        if not self.watchlist_path.exists():
            # 기본 샘플 관심종목 (국내 + 미국주식 함께 제공)
            defaults = [
                WatchItem(code="005930", name="삼성전자", preset_id="preset_rsi_rebound", enabled=True, market="KR"),
                WatchItem(code="000660", name="SK하이닉스", preset_id="preset_ma_golden", enabled=True, market="KR"),
                WatchItem(code="AAPL", name="Apple", preset_id="preset_rsi_rebound", enabled=True, market="US"),
                WatchItem(code="NVDA", name="NVIDIA", preset_id="preset_bb_swing", enabled=False, market="US"),
            ]
            self.save_watchlist(defaults)
            return defaults
        try:
            raw = json.loads(self.watchlist_path.read_text(encoding="utf-8"))
            return [WatchItem.from_dict(item) for item in raw]
        except Exception:
            return []

    def save_watchlist(self, items: List[WatchItem]) -> None:
        self.watchlist_path.parent.mkdir(parents=True, exist_ok=True)
        self.watchlist_path.write_text(
            json.dumps([item.to_dict() for item in items], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # --- Virtual Account ---
    def get_virtual_cash(self) -> float:
        with self._connect() as conn:
            row = conn.execute("SELECT cash FROM virtual_account WHERE id = 1").fetchone()
            return float(row["cash"]) if row else 10_000_000.0

    def set_virtual_cash(self, cash: float) -> None:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._connect() as conn:
            conn.execute(
                "UPDATE virtual_account SET cash = ?, updated_at = ? WHERE id = 1",
                (float(cash), now),
            )

    def reset_virtual_account(self, initial_cash: float = 10_000_000.0) -> None:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._connect() as conn:
            conn.execute(
                "UPDATE virtual_account SET cash = ?, initial_cash = ?, updated_at = ? WHERE id = 1",
                (float(initial_cash), float(initial_cash), now),
            )
            conn.execute("DELETE FROM virtual_positions")
            conn.execute("DELETE FROM orders WHERE mode = 'virtual'")

    def get_virtual_positions(self) -> Dict[str, Position]:
        result: Dict[str, Position] = {}
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM virtual_positions WHERE quantity > 0").fetchall()
            for r in rows:
                market = r["market"] or detect_market(r["code"])
                currency = r["currency"] or ("USD" if market == "US" else "KRW")
                result[r["code"]] = Position(
                    code=r["code"],
                    name=r["name"],
                    quantity=int(r["quantity"]),
                    avg_price=float(r["avg_price"]),
                    current_price=float(r["avg_price"]),
                    highest_price=float(r["highest_price"]),
                    market=market,
                    currency=currency,
                )
        return result

    def upsert_virtual_position(self, pos: Position) -> None:
        with self._connect() as conn:
            if pos.quantity <= 0:
                conn.execute("DELETE FROM virtual_positions WHERE code = ?", (pos.code,))
            else:
                conn.execute(
                    """
                    INSERT INTO virtual_positions (code, name, quantity, avg_price, highest_price, market, currency)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(code) DO UPDATE SET
                        name = excluded.name,
                        quantity = excluded.quantity,
                        avg_price = excluded.avg_price,
                        highest_price = excluded.highest_price,
                        market = excluded.market,
                        currency = excluded.currency
                    """,
                    (pos.code, pos.name, pos.quantity, pos.avg_price, pos.highest_price, pos.market, pos.currency),
                )

    def update_position_highest_price(self, code: str, highest_price: float) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE virtual_positions SET highest_price = ? WHERE code = ?",
                (float(highest_price), code),
            )

    # --- Orders ---
    def add_order(self, order: OrderRecord) -> OrderRecord:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO orders (timestamp, mode, side, code, name, quantity, price, fee, realized_pnl, reason, status, market, currency)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order.timestamp,
                    order.mode,
                    order.side,
                    order.code,
                    order.name,
                    order.quantity,
                    order.price,
                    order.fee,
                    order.realized_pnl,
                    order.reason,
                    order.status,
                    order.market,
                    order.currency,
                ),
            )
            order.id = cur.lastrowid
        return order

    def get_orders(self, mode: Optional[str] = None, limit: int = 300) -> List[OrderRecord]:
        with self._connect() as conn:
            if mode:
                rows = conn.execute(
                    "SELECT * FROM orders WHERE mode = ? ORDER BY id DESC LIMIT ?",
                    (mode, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM orders ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [
            OrderRecord(
                id=r["id"],
                timestamp=r["timestamp"],
                mode=r["mode"],
                side=r["side"],
                code=r["code"],
                name=r["name"],
                quantity=int(r["quantity"]),
                price=float(r["price"]),
                fee=float(r["fee"]),
                realized_pnl=float(r["realized_pnl"]),
                reason=r["reason"],
                status=r["status"],
                market=r["market"] or detect_market(r["code"]),
                currency=r["currency"] or ("USD" if (r["market"] or detect_market(r["code"])) == "US" else "KRW"),
            )
            for r in rows
        ]

    def get_daily_realized_pnl(self, mode: str) -> float:
        today_prefix = datetime.now().strftime("%Y-%m-%d")
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(realized_pnl), 0) AS total FROM orders WHERE mode = ? AND timestamp LIKE ?",
                (mode, f"{today_prefix}%"),
            ).fetchone()
            return float(row["total"]) if row else 0.0
