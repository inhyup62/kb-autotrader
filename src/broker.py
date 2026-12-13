from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Dict, Optional

from .kb_api import KBOpenAPIClient
from .models import AccountSummary, OrderRecord, Position
from .storage import AppStorage


class BaseBroker(ABC):
    mode_name: str = "virtual"

    @abstractmethod
    def get_account_summary(self, latest_prices: Optional[Dict[str, float]] = None) -> AccountSummary:
        ...

    @abstractmethod
    def get_position(self, code: str) -> Optional[Position]:
        ...

    @abstractmethod
    def buy(self, code: str, name: str, quantity: int, price: float, reason: str) -> OrderRecord:
        ...

    @abstractmethod
    def sell(self, code: str, name: str, quantity: int, price: float, reason: str) -> OrderRecord:
        ...

    def update_highest_price(self, code: str, current_price: float) -> None:
        pass


class VirtualBroker(BaseBroker):
    """연습 모드(가상계좌) 브로커.

    실제 주문은 전송하지 않고 로컬 SQLite DB의 가상 예수금/보유종목에 체결을 기록합니다.
    """

    mode_name = "virtual"
    BUY_FEE_RATE = 0.00015  # 0.015%
    SELL_FEE_RATE = 0.00195  # 수수료 0.015% + 거래세 0.18%

    def __init__(self, storage: AppStorage, apply_fee: bool = True):
        self.storage = storage
        self.apply_fee = apply_fee

    def get_account_summary(self, latest_prices: Optional[Dict[str, float]] = None) -> AccountSummary:
        latest_prices = latest_prices or {}
        cash = self.storage.get_virtual_cash()
        positions_map = self.storage.get_virtual_positions()
        positions = []
        total_eval = 0.0
        total_cost = 0.0

        for code, pos in positions_map.items():
            cur_price = latest_prices.get(code, pos.avg_price)
            pos.current_price = cur_price
            if cur_price > pos.highest_price:
                pos.highest_price = cur_price
                self.storage.update_position_highest_price(code, cur_price)
            total_eval += pos.eval_amount
            total_cost += pos.cost_amount
            positions.append(pos)

        total_assets = cash + total_eval
        total_pnl = total_eval - total_cost
        total_pnl_pct = (total_pnl / total_cost * 100.0) if total_cost > 0 else 0.0
        daily_pnl = self.storage.get_daily_realized_pnl("virtual")

        return AccountSummary(
            mode="virtual",
            cash=cash,
            total_eval=total_eval,
            total_cost=total_cost,
            total_assets=total_assets,
            total_pnl=total_pnl,
            total_pnl_pct=round(total_pnl_pct, 2),
            daily_realized_pnl=daily_pnl,
            positions=positions,
        )

    def get_position(self, code: str) -> Optional[Position]:
        return self.storage.get_virtual_positions().get(code)

    def update_highest_price(self, code: str, current_price: float) -> None:
        pos = self.get_position(code)
        if pos and current_price > pos.highest_price:
            self.storage.update_position_highest_price(code, current_price)

    def buy(self, code: str, name: str, quantity: int, price: float, reason: str) -> OrderRecord:
        if quantity <= 0 or price <= 0:
            raise ValueError("매수 수량과 가격은 0보다 커야 합니다.")

        gross = quantity * price
        fee = round(gross * self.BUY_FEE_RATE, 2) if self.apply_fee else 0.0
        total_required = gross + fee
        cash = self.storage.get_virtual_cash()

        if cash < total_required:
            # 가능 수량으로 자동 조정 시도
            max_qty = int(cash // (price * (1.0 + (self.BUY_FEE_RATE if self.apply_fee else 0.0))))
            if max_qty <= 0:
                raise ValueError(f"가상 예수금 부족 (보유: {cash:,.0f}원, 필요: {total_required:,.0f}원)")
            quantity = max_qty
            gross = quantity * price
            fee = round(gross * self.BUY_FEE_RATE, 2) if self.apply_fee else 0.0
            total_required = gross + fee

        new_cash = cash - total_required
        self.storage.set_virtual_cash(new_cash)

        existing = self.get_position(code)
        if existing:
            new_qty = existing.quantity + quantity
            new_avg = ((existing.quantity * existing.avg_price) + gross) / new_qty
            pos = Position(
                code=code,
                name=name or existing.name,
                quantity=new_qty,
                avg_price=round(new_avg, 2),
                current_price=price,
                highest_price=max(existing.highest_price, price),
            )
        else:
            pos = Position(
                code=code,
                name=name,
                quantity=quantity,
                avg_price=price,
                current_price=price,
                highest_price=price,
            )
        self.storage.upsert_virtual_position(pos)

        order = OrderRecord(
            id=None,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            mode="virtual",
            side="BUY",
            code=code,
            name=name,
            quantity=quantity,
            price=price,
            fee=fee,
            realized_pnl=0.0,
            reason=reason,
            status="FILLED(가상)",
        )
        return self.storage.add_order(order)

    def sell(self, code: str, name: str, quantity: int, price: float, reason: str) -> OrderRecord:
        existing = self.get_position(code)
        if not existing or existing.quantity <= 0:
            raise ValueError(f"매도할 보유 수량이 없습니다: {code}")

        sell_qty = min(quantity, existing.quantity)
        gross = sell_qty * price
        fee = round(gross * self.SELL_FEE_RATE, 2) if self.apply_fee else 0.0
        net_proceeds = gross - fee
        realized_pnl = (price - existing.avg_price) * sell_qty - fee

        cash = self.storage.get_virtual_cash()
        self.storage.set_virtual_cash(cash + net_proceeds)

        remaining_qty = existing.quantity - sell_qty
        updated_pos = Position(
            code=code,
            name=name or existing.name,
            quantity=remaining_qty,
            avg_price=existing.avg_price,
            current_price=price,
            highest_price=existing.highest_price,
        )
        self.storage.upsert_virtual_position(updated_pos)

        order = OrderRecord(
            id=None,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            mode="virtual",
            side="SELL",
            code=code,
            name=name or existing.name,
            quantity=sell_qty,
            price=price,
            fee=fee,
            realized_pnl=round(realized_pnl, 2),
            reason=reason,
            status="FILLED(가상)",
        )
        return self.storage.add_order(order)


class KBLiveBroker(BaseBroker):
    """KB증권 Open API 실전 주문 브로커."""

    mode_name = "live"

    def __init__(self, kb_client: KBOpenAPIClient, storage: AppStorage):
        self.kb_client = kb_client
        self.storage = storage
        self._highest_price_tracker: Dict[str, float] = {}

    def get_account_summary(self, latest_prices: Optional[Dict[str, float]] = None) -> AccountSummary:
        cash, positions = self.kb_client.get_balance()
        latest_prices = latest_prices or {}
        total_eval = 0.0
        total_cost = 0.0
        for pos in positions:
            if pos.code in latest_prices:
                pos.current_price = latest_prices[pos.code]
            prev_high = self._highest_price_tracker.get(pos.code, pos.avg_price)
            pos.highest_price = max(prev_high, pos.current_price)
            self._highest_price_tracker[pos.code] = pos.highest_price
            total_eval += pos.eval_amount
            total_cost += pos.cost_amount

        total_assets = cash + total_eval
        total_pnl = total_eval - total_cost
        total_pnl_pct = (total_pnl / total_cost * 100.0) if total_cost > 0 else 0.0
        daily_pnl = self.storage.get_daily_realized_pnl("live")

        return AccountSummary(
            mode="live",
            cash=cash,
            total_eval=total_eval,
            total_cost=total_cost,
            total_assets=total_assets,
            total_pnl=total_pnl,
            total_pnl_pct=round(total_pnl_pct, 2),
            daily_realized_pnl=daily_pnl,
            positions=positions,
        )

    def get_position(self, code: str) -> Optional[Position]:
        _, positions = self.kb_client.get_balance()
        for pos in positions:
            if pos.code == code:
                pos.highest_price = max(
                    self._highest_price_tracker.get(code, pos.avg_price),
                    pos.current_price,
                )
                return pos
        return None

    def update_highest_price(self, code: str, current_price: float) -> None:
        prev = self._highest_price_tracker.get(code, 0.0)
        if current_price > prev:
            self._highest_price_tracker[code] = current_price

    def buy(self, code: str, name: str, quantity: int, price: float, reason: str) -> OrderRecord:
        self.kb_client.place_domestic_order("BUY", code, quantity, price=0, order_type="market")
        order = OrderRecord(
            id=None,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            mode="live",
            side="BUY",
            code=code,
            name=name,
            quantity=quantity,
            price=price,
            fee=0.0,
            realized_pnl=0.0,
            reason=reason,
            status="SUBMITTED(실전)",
        )
        return self.storage.add_order(order)

    def sell(self, code: str, name: str, quantity: int, price: float, reason: str) -> OrderRecord:
        self.kb_client.place_domestic_order("SELL", code, quantity, price=0, order_type="market")
        self._highest_price_tracker.pop(code, None)
        order = OrderRecord(
            id=None,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            mode="live",
            side="SELL",
            code=code,
            name=name,
            quantity=quantity,
            price=price,
            fee=0.0,
            realized_pnl=0.0,
            reason=reason,
            status="SUBMITTED(실전)",
        )
        return self.storage.add_order(order)
