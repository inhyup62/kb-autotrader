from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Callable, Dict, Optional

from .kb_api import KBOpenAPIClient
from .models import AccountSummary, OrderRecord, Position, detect_market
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
    """연습 모드(가상계좌) 브로커 - 국내(KRW) & 미국(USD 자동 환율 환산) 통합 지원."""

    mode_name = "virtual"
    KR_BUY_FEE_RATE = 0.00015  # 0.015%
    KR_SELL_FEE_RATE = 0.00195  # 수수료 0.015% + 거래세 0.18%
    US_FEE_RATE = 0.0007  # 미국주식 온라인 수수료 0.07%

    def __init__(
        self,
        storage: AppStorage,
        apply_fee: bool = True,
        fx_rate_getter: Optional[Callable[[], float]] = None,
    ):
        self.storage = storage
        self.apply_fee = apply_fee
        self._fx_rate_getter = fx_rate_getter or (lambda: 1400.0)

    def _get_fx_rate(self, market: str) -> float:
        return self._fx_rate_getter() if market == "US" else 1.0

    def get_account_summary(self, latest_prices: Optional[Dict[str, float]] = None) -> AccountSummary:
        latest_prices = latest_prices or {}
        cash = self.storage.get_virtual_cash()
        usd_krw = self._fx_rate_getter()
        positions_map = self.storage.get_virtual_positions()
        positions = []
        total_eval_krw = 0.0
        total_cost_krw = 0.0

        for code, pos in positions_map.items():
            cur_price = latest_prices.get(code, pos.avg_price)
            pos.current_price = cur_price
            pos.fx_rate = usd_krw if pos.market == "US" else 1.0
            if cur_price > pos.highest_price:
                pos.highest_price = cur_price
                self.storage.update_position_highest_price(code, cur_price)
            total_eval_krw += pos.eval_amount_krw
            total_cost_krw += pos.cost_amount_krw
            positions.append(pos)

        total_assets = cash + total_eval_krw
        total_pnl = total_eval_krw - total_cost_krw
        total_pnl_pct = (total_pnl / total_cost_krw * 100.0) if total_cost_krw > 0 else 0.0
        daily_pnl = self.storage.get_daily_realized_pnl("virtual")

        return AccountSummary(
            mode="virtual",
            cash=cash,
            total_eval=total_eval_krw,
            total_cost=total_cost_krw,
            total_assets=total_assets,
            total_pnl=total_pnl,
            total_pnl_pct=round(total_pnl_pct, 2),
            daily_realized_pnl=daily_pnl,
            usd_krw_rate=usd_krw,
            positions=positions,
        )

    def get_position(self, code: str) -> Optional[Position]:
        pos = self.storage.get_virtual_positions().get(code)
        if pos:
            pos.fx_rate = self._get_fx_rate(pos.market)
        return pos

    def update_highest_price(self, code: str, current_price: float) -> None:
        pos = self.get_position(code)
        if pos and current_price > pos.highest_price:
            self.storage.update_position_highest_price(code, current_price)

    def buy(self, code: str, name: str, quantity: int, price: float, reason: str) -> OrderRecord:
        if quantity <= 0 or price <= 0:
            raise ValueError("매수 수량과 가격은 0보다 커야 합니다.")

        market = detect_market(code)
        currency = "USD" if market == "US" else "KRW"
        fx = self._get_fx_rate(market)
        fee_rate = (self.US_FEE_RATE if market == "US" else self.KR_BUY_FEE_RATE) if self.apply_fee else 0.0

        gross_krw = quantity * price * fx
        fee_krw = round(gross_krw * fee_rate, 2)
        total_required_krw = gross_krw + fee_krw
        cash = self.storage.get_virtual_cash()

        if cash < total_required_krw:
            max_qty = int(cash // (price * fx * (1.0 + fee_rate)))
            if max_qty <= 0:
                raise ValueError(f"가상 예수금 부족 (보유: {cash:,.0f}원, 필요: {total_required_krw:,.0f}원)")
            quantity = max_qty
            gross_krw = quantity * price * fx
            fee_krw = round(gross_krw * fee_rate, 2)
            total_required_krw = gross_krw + fee_krw

        self.storage.set_virtual_cash(cash - total_required_krw)

        existing = self.get_position(code)
        if existing:
            new_qty = existing.quantity + quantity
            new_avg = ((existing.quantity * existing.avg_price) + (quantity * price)) / new_qty
            pos = Position(
                code=code,
                name=name or existing.name,
                quantity=new_qty,
                avg_price=round(new_avg, 2),
                current_price=price,
                highest_price=max(existing.highest_price, price),
                market=market,
                currency=currency,
                fx_rate=fx,
            )
        else:
            pos = Position(
                code=code,
                name=name,
                quantity=quantity,
                avg_price=round(price, 2),
                current_price=price,
                highest_price=price,
                market=market,
                currency=currency,
                fx_rate=fx,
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
            price=round(price, 2),
            fee=fee_krw,
            realized_pnl=0.0,
            reason=reason,
            status="FILLED(가상)",
            market=market,
            currency=currency,
        )
        return self.storage.add_order(order)

    def sell(self, code: str, name: str, quantity: int, price: float, reason: str) -> OrderRecord:
        existing = self.get_position(code)
        if not existing or existing.quantity <= 0:
            raise ValueError(f"매도할 보유 수량이 없습니다: {code}")

        market = existing.market
        currency = existing.currency
        fx = self._get_fx_rate(market)
        fee_rate = (self.US_FEE_RATE if market == "US" else self.KR_SELL_FEE_RATE) if self.apply_fee else 0.0

        sell_qty = min(quantity, existing.quantity)
        gross_krw = sell_qty * price * fx
        fee_krw = round(gross_krw * fee_rate, 2)
        net_proceeds_krw = gross_krw - fee_krw
        realized_pnl_krw = (price - existing.avg_price) * sell_qty * fx - fee_krw

        cash = self.storage.get_virtual_cash()
        self.storage.set_virtual_cash(cash + net_proceeds_krw)

        remaining_qty = existing.quantity - sell_qty
        updated_pos = Position(
            code=code,
            name=name or existing.name,
            quantity=remaining_qty,
            avg_price=existing.avg_price,
            current_price=price,
            highest_price=existing.highest_price,
            market=market,
            currency=currency,
            fx_rate=fx,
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
            price=round(price, 2),
            fee=fee_krw,
            realized_pnl=round(realized_pnl_krw, 2),
            reason=reason,
            status="FILLED(가상)",
            market=market,
            currency=currency,
        )
        return self.storage.add_order(order)


class KBLiveBroker(BaseBroker):
    """KB증권 Open API 실전 주문 브로커 (국내/미국)."""

    mode_name = "live"

    def __init__(
        self,
        kb_client: KBOpenAPIClient,
        storage: AppStorage,
        fx_rate_getter: Optional[Callable[[], float]] = None,
    ):
        self.kb_client = kb_client
        self.storage = storage
        self._fx_rate_getter = fx_rate_getter or (lambda: 1400.0)
        self._highest_price_tracker: Dict[str, float] = {}

    def get_account_summary(self, latest_prices: Optional[Dict[str, float]] = None) -> AccountSummary:
        cash, positions = self.kb_client.get_balance()
        usd_krw = self._fx_rate_getter()
        latest_prices = latest_prices or {}
        total_eval = 0.0
        total_cost = 0.0
        for pos in positions:
            if pos.code in latest_prices:
                pos.current_price = latest_prices[pos.code]
            pos.fx_rate = usd_krw if pos.market == "US" else 1.0
            prev_high = self._highest_price_tracker.get(pos.code, pos.avg_price)
            pos.highest_price = max(prev_high, pos.current_price)
            self._highest_price_tracker[pos.code] = pos.highest_price
            total_eval += pos.eval_amount_krw
            total_cost += pos.cost_amount_krw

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
            usd_krw_rate=usd_krw,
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
        market = detect_market(code)
        order_type = "limit" if market == "US" else "market"
        self.kb_client.place_order("BUY", code, quantity, price=price, order_type=order_type)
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
            market=market,
            currency="USD" if market == "US" else "KRW",
        )
        return self.storage.add_order(order)

    def sell(self, code: str, name: str, quantity: int, price: float, reason: str) -> OrderRecord:
        market = detect_market(code)
        order_type = "limit" if market == "US" else "market"
        self.kb_client.place_order("SELL", code, quantity, price=price, order_type=order_type)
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
            market=market,
            currency="USD" if market == "US" else "KRW",
        )
        return self.storage.add_order(order)
