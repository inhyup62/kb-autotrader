from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional


def detect_market(code: str) -> str:
    """종목코드/티커로부터 시장을 자동 판별합니다.
    - 6자리 숫자 (예: 005930) -> 'KR'
    - 영문 티커 (예: AAPL, TSLA, BRK-B) -> 'US'
    """
    cleaned = code.strip().upper()
    if len(cleaned) == 6 and cleaned.isdigit():
        return "KR"
    if re.match(r"^[A-Z]{1,6}([.\-][A-Z]{1,2})?$", cleaned):
        return "US"
    return "KR"


def normalize_symbol(code: str) -> str:
    return code.strip().upper()


def is_valid_symbol(code: str) -> bool:
    cleaned = normalize_symbol(code)
    if len(cleaned) == 6 and cleaned.isdigit():
        return True
    return bool(re.match(r"^[A-Z]{1,6}([.\-][A-Z]{1,2})?$", cleaned))


def format_price(price: float, currency: str = "KRW") -> str:
    if currency == "USD":
        return f"${price:,.2f}"
    return f"{price:,.0f}원"


@dataclass
class StockQuote:
    code: str
    name: str
    price: float
    prev_close: float = 0.0
    change_pct: float = 0.0
    volume: int = 0
    high: float = 0.0
    low: float = 0.0
    timestamp: str = ""
    source: str = "unknown"
    market: str = "KR"  # "KR" | "US"
    currency: str = "KRW"  # "KRW" | "USD"


@dataclass
class Position:
    code: str
    name: str
    quantity: int
    avg_price: float
    current_price: float = 0.0
    highest_price: float = 0.0
    market: str = "KR"
    currency: str = "KRW"
    fx_rate: float = 1.0  # KRW=1.0, USD=환율(예: 1400.0)

    @property
    def eval_amount(self) -> float:
        return self.quantity * self.current_price

    @property
    def cost_amount(self) -> float:
        return self.quantity * self.avg_price

    @property
    def eval_amount_krw(self) -> float:
        return self.eval_amount * self.fx_rate

    @property
    def cost_amount_krw(self) -> float:
        return self.cost_amount * self.fx_rate

    @property
    def pnl(self) -> float:
        return self.eval_amount - self.cost_amount

    @property
    def pnl_krw(self) -> float:
        return self.pnl * self.fx_rate

    @property
    def pnl_pct(self) -> float:
        if self.avg_price <= 0:
            return 0.0
        return ((self.current_price - self.avg_price) / self.avg_price) * 100.0


@dataclass
class OrderRecord:
    id: Optional[int]
    timestamp: str
    mode: str  # "virtual" | "live"
    side: str  # "BUY" | "SELL"
    code: str
    name: str
    quantity: int
    price: float
    fee: float  # 항상 원화(KRW) 환산 기록
    realized_pnl: float  # 항상 원화(KRW) 환산 기록
    reason: str
    status: str = "FILLED"
    market: str = "KR"
    currency: str = "KRW"


@dataclass
class AccountSummary:
    mode: str
    cash: float
    total_eval: float
    total_cost: float
    total_assets: float
    total_pnl: float
    total_pnl_pct: float
    daily_realized_pnl: float
    usd_krw_rate: float = 1400.0
    positions: List[Position] = field(default_factory=list)


@dataclass
class ConditionRule:
    """개별 매수/매도 조건 항목."""

    rule_type: str
    value: float = 0.0
    period: int = 14
    short_period: int = 5
    long_period: int = 20
    std_dev: float = 2.0
    enabled: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ConditionRule":
        return cls(
            rule_type=str(data.get("rule_type", "price_lte")),
            value=float(data.get("value", 0.0)),
            period=int(data.get("period", 14)),
            short_period=int(data.get("short_period", 5)),
            long_period=int(data.get("long_period", 20)),
            std_dev=float(data.get("std_dev", 2.0)),
            enabled=bool(data.get("enabled", True)),
        )


@dataclass
class StrategyPreset:
    """저장/불러오기 가능한 조건식 프리셋."""

    id: str
    name: str
    description: str = ""
    buy_logic: str = "AND"  # "AND" | "OR"
    buy_rules: List[ConditionRule] = field(default_factory=list)
    sell_rules: List[ConditionRule] = field(default_factory=list)
    order_amount: float = 500_000.0  # 1회 매수 금액 (원화 기준, 미국주식은 환율 자동 환산)
    max_buy_count: int = 1
    cooldown_seconds: int = 60

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "buy_logic": self.buy_logic,
            "buy_rules": [r.to_dict() for r in self.buy_rules],
            "sell_rules": [r.to_dict() for r in self.sell_rules],
            "order_amount": self.order_amount,
            "max_buy_count": self.max_buy_count,
            "cooldown_seconds": self.cooldown_seconds,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "StrategyPreset":
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "이름 없는 조건식")),
            description=str(data.get("description", "")),
            buy_logic=str(data.get("buy_logic", "AND")).upper(),
            buy_rules=[ConditionRule.from_dict(r) for r in data.get("buy_rules", [])],
            sell_rules=[ConditionRule.from_dict(r) for r in data.get("sell_rules", [])],
            order_amount=float(data.get("order_amount", 500_000.0)),
            max_buy_count=int(data.get("max_buy_count", 1)),
            cooldown_seconds=int(data.get("cooldown_seconds", 60)),
        )


@dataclass
class WatchItem:
    code: str
    name: str
    preset_id: str
    enabled: bool = True
    buy_count: int = 0
    market: str = ""  # 비어있으면 code로 자동 판별

    def __post_init__(self) -> None:
        self.code = normalize_symbol(self.code)
        if not self.market:
            self.market = detect_market(self.code)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "WatchItem":
        code = normalize_symbol(str(data.get("code", "")))
        return cls(
            code=code,
            name=str(data.get("name", "")).strip(),
            preset_id=str(data.get("preset_id", "")),
            enabled=bool(data.get("enabled", True)),
            buy_count=int(data.get("buy_count", 0)),
            market=str(data.get("market", "") or detect_market(code)),
        )


@dataclass
class AppSettings:
    ui_mode: str = "easy"  # "easy" (부모님용 간편 화면 기본) | "expert" (상세 화면)
    mode: str = "virtual"  # "virtual" | "live"
    data_source: str = "auto"  # "auto" | "kb" | "naver" | "sim"
    poll_interval_sec: int = 5
    auto_refresh_idle: bool = True  # 대기 중에도 실시간 시세 자동 갱신
    allow_after_hours: bool = True
    daily_max_loss: float = 500_000.0
    virtual_initial_cash: float = 10_000_000.0
    apply_virtual_fee: bool = True
    usd_krw_rate: float = 1400.0  # 미국주식 환산 기본 환율 (실시간 조회 실패 시 폴백)
    # KB증권 Open API 설정 (선택사항 - 로컬 암호화 저장)
    kb_base_url: str = "https://developer.kbsec.com:32484"
    kb_app_key: str = ""
    kb_app_secret: str = ""
    kb_account_no: str = ""
    kb_account_prdt: str = "01"
    # 텔레그램 알림 (선택사항)
    telegram_enabled: bool = False
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
