from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional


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


@dataclass
class Position:
    code: str
    name: str
    quantity: int
    avg_price: float
    current_price: float = 0.0
    highest_price: float = 0.0

    @property
    def eval_amount(self) -> float:
        return self.quantity * self.current_price

    @property
    def cost_amount(self) -> float:
        return self.quantity * self.avg_price

    @property
    def pnl(self) -> float:
        return self.eval_amount - self.cost_amount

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
    fee: float
    realized_pnl: float
    reason: str
    status: str = "FILLED"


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
    positions: List[Position] = field(default_factory=list)


@dataclass
class ConditionRule:
    """개별 매수/매도 조건 항목."""

    rule_type: str
    # 매수 조건 타입:
    # - price_lte: 현재가 <= 목표가 (value)
    # - price_gte: 현재가 >= 목표가 (value)
    # - change_pct_lte: 전일대비 등락률 <= value (%)
    # - change_pct_gte: 전일대비 등락률 >= value (%)
    # - rsi_lte: RSI(period) <= value
    # - ma_golden_cross: 단기이평(short_period) > 장기이평(long_period)
    # - bb_lower_touch: 현재가 <= 볼린저밴드 하단(period, std_dev)
    # 매도 조건 타입:
    # - take_profit_pct: 수익률 >= value (%)
    # - stop_loss_pct: 수익률 <= -abs(value) (%)
    # - trailing_stop_pct: 보유 중 고점 대비 하락률 >= value (%)
    # - rsi_gte: RSI(period) >= value
    # - ma_dead_cross: 단기이평(short_period) < 장기이평(long_period)
    # - bb_upper_touch: 현재가 >= 볼린저밴드 상단(period, std_dev)
    # - price_gte: 현재가 >= 목표가 (value)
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
    order_amount: float = 500_000.0  # 1회 매수 금액 (원)
    max_buy_count: int = 1  # 최대 분할 매수 횟수
    cooldown_seconds: int = 60  # 동일 종목 재주문 대기시간(초)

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

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "WatchItem":
        return cls(
            code=str(data.get("code", "")).strip(),
            name=str(data.get("name", "")).strip(),
            preset_id=str(data.get("preset_id", "")),
            enabled=bool(data.get("enabled", True)),
            buy_count=int(data.get("buy_count", 0)),
        )


@dataclass
class AppSettings:
    mode: str = "virtual"  # "virtual" | "live"
    data_source: str = "auto"  # "auto" | "kb" | "naver" | "sim"
    poll_interval_sec: int = 5
    allow_after_hours: bool = True
    daily_max_loss: float = 500_000.0
    virtual_initial_cash: float = 10_000_000.0
    apply_virtual_fee: bool = True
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
