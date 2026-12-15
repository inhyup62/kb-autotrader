from __future__ import annotations

import time
from datetime import datetime
from typing import Dict, List, Optional

from PySide6.QtCore import QThread, Signal

from .broker import BaseBroker
from .market_data import MarketDataProvider
from .models import (
    AccountSummary,
    AppSettings,
    OrderRecord,
    StockQuote,
    WatchItem,
    format_price,
)
from .notifier import TelegramNotifier
from .strategy import (
    PresetManager,
    compute_indicator_snapshot,
    evaluate_buy_conditions,
    evaluate_sell_conditions,
)


def is_krx_market_open(now: Optional[datetime] = None) -> bool:
    """국내 정규장(평일 09:00 ~ 15:30 KST) 여부 판별."""
    now = now or datetime.now()
    if now.weekday() >= 5:
        return False
    hhmm = now.hour * 100 + now.minute
    return 900 <= hhmm <= 1530


def is_us_market_open(now: Optional[datetime] = None) -> bool:
    """미국 정규장(KST 기준 월~금 밤 22:30~24:00, 화~토 새벽 00:00~06:00) 여부 판별."""
    now = now or datetime.now()
    wd = now.weekday()  # 0=월 ... 5=토, 6=일
    hhmm = now.hour * 100 + now.minute
    if wd in (0, 1, 2, 3, 4) and hhmm >= 2230:
        return True
    if wd in (1, 2, 3, 4, 5) and hhmm <= 600:
        return True
    return False


def is_market_open(market: str, now: Optional[datetime] = None) -> bool:
    if market == "US":
        return is_us_market_open(now)
    return is_krx_market_open(now)


class QuoteRefreshWorker(QThread):
    """대기 중에도 UI 프리징 없이 시세와 지표를 백그라운드 갱신하는 스레드."""

    quote_ready = Signal(object, dict)  # (StockQuote, indicators)
    finished_batch = Signal(float)  # usd_krw_rate

    def __init__(self, market_data: MarketDataProvider, watchlist: List[WatchItem]):
        super().__init__()
        self.market_data = market_data
        self.watchlist = list(watchlist)

    def run(self) -> None:
        fx_rate = self.market_data.get_usd_krw_rate()
        for item in self.watchlist:
            try:
                quote = self.market_data.get_quote(item.code, item.name)
                closes = self.market_data.get_close_history(item.code, count=60, current_price=quote.price)
                ind = compute_indicator_snapshot(closes)
                self.quote_ready.emit(quote, ind)
            except Exception:
                continue
        self.finished_batch.emit(fx_rate)


class TradingEngine(QThread):
    """백그라운드 자동매매 실행 스레드 (국내/미국 통합 지원)."""

    log_emitted = Signal(str)
    quote_updated = Signal(object, dict)  # (StockQuote, indicator_snapshot)
    account_updated = Signal(object)  # AccountSummary
    order_executed = Signal(object)  # OrderRecord
    status_changed = Signal(bool, str)  # (is_running, message)

    def __init__(
        self,
        broker: BaseBroker,
        market_data: MarketDataProvider,
        preset_manager: PresetManager,
        watchlist: List[WatchItem],
        settings: AppSettings,
        notifier: TelegramNotifier,
    ):
        super().__init__()
        self.broker = broker
        self.market_data = market_data
        self.preset_manager = preset_manager
        self.watchlist = list(watchlist)
        self.settings = settings
        self.notifier = notifier

        self._running = False
        self._last_order_ts: Dict[str, float] = {}
        self._latest_prices: Dict[str, float] = {}

    def stop(self) -> None:
        self._running = False

    def run(self) -> None:
        self._running = True
        mode_label = "실전 모드(KB증권)" if self.broker.mode_name == "live" else "연습 모드(가상계좌)"
        self.status_changed.emit(True, f"자동매매 실행 중 - {mode_label}")
        self._log(f"▶ 자동매매 시작 ({mode_label}, 주기 {self.settings.poll_interval_sec}초)")

        while self._running:
            try:
                self._tick()
            except Exception as exc:
                self._log(f"[오류] 루프 처리 중 예외: {exc}")

            sleep_steps = max(1, int(self.settings.poll_interval_sec * 5))
            for _ in range(sleep_steps):
                if not self._running:
                    break
                time.sleep(0.2)

        self.status_changed.emit(False, "대기 중")
        self._log("■ 자동매매 중지됨")

    def _tick(self) -> None:
        # 일일 최대 손실 한도 체크 (서킷 브레이커)
        summary = self.broker.get_account_summary(self._latest_prices)
        self.account_updated.emit(summary)

        if self.settings.daily_max_loss > 0 and summary.daily_realized_pnl <= -abs(self.settings.daily_max_loss):
            msg = (
                f"⚠ 일일 최대 손실 한도(-{self.settings.daily_max_loss:,.0f}원) 도달로 "
                f"자동매매를 안전 중지합니다. (금일 실현손익: {summary.daily_realized_pnl:,.0f}원)"
            )
            self._log(msg)
            self.notifier.send(msg)
            self._running = False
            return

        active_items = [w for w in self.watchlist if w.enabled]
        if not active_items:
            self._log("활성화된 감시 종목이 없습니다.")
            return

        usd_krw = self.market_data.get_usd_krw_rate()

        for item in active_items:
            if not self._running:
                break
            preset = self.preset_manager.get(item.preset_id)
            if not preset:
                continue

            if not self.settings.allow_after_hours and not is_market_open(item.market):
                continue

            try:
                quote = self.market_data.get_quote(item.code, item.name)
                if quote.name and quote.name != item.code:
                    item.name = quote.name
                self._latest_prices[item.code] = quote.price
                closes = self.market_data.get_close_history(item.code, count=60, current_price=quote.price)
                indicators = compute_indicator_snapshot(closes)
                self.quote_updated.emit(quote, indicators)
            except Exception as exc:
                self._log(f"[시세 오류] {item.name}({item.code}): {exc}")
                continue

            position = self.broker.get_position(item.code)
            now_ts = time.time()
            last_ts = self._last_order_ts.get(item.code, 0.0)
            in_cooldown = (now_ts - last_ts) < preset.cooldown_seconds

            # 1) 보유 중이면 매도 조건 먼저 확인
            if position and position.quantity > 0:
                self.broker.update_highest_price(item.code, quote.price)
                position.highest_price = max(position.highest_price, quote.price)
                should_sell, sell_reason = evaluate_sell_conditions(preset, quote, closes, position)
                if should_sell:
                    try:
                        order = self.broker.sell(
                            code=item.code,
                            name=quote.name,
                            quantity=position.quantity,
                            price=quote.price,
                            reason=f"[{preset.name}] {sell_reason}",
                        )
                        self._last_order_ts[item.code] = now_ts
                        item.buy_count = 0
                        self.order_executed.emit(order)
                        msg = (
                            f"🔵 [매도 체결] {order.name}({order.code}) {order.quantity}주 @ "
                            f"{format_price(order.price, order.currency)} | 손익 {order.realized_pnl:+,.0f}원 | 사유: {sell_reason}"
                        )
                        self._log(msg)
                        self.notifier.send(msg)
                        continue
                    except Exception as exc:
                        self._log(f"[매도 실패] {item.name}({item.code}): {exc}")

            # 2) 매수 조건 평가 (최대 분할매수 횟수 & 쿨다운 확인)
            current_buy_count = item.buy_count if position else 0
            if not in_cooldown and current_buy_count < preset.max_buy_count:
                should_buy, buy_reason = evaluate_buy_conditions(preset, quote, closes)
                if should_buy:
                    unit_price_krw = quote.price * (usd_krw if quote.market == "US" else 1.0)
                    qty = int(preset.order_amount // unit_price_krw)
                    if qty <= 0:
                        self._log(
                            f"[매수 보류] {quote.name} 1주 가격({format_price(quote.price, quote.currency)}, "
                            f"약 {unit_price_krw:,.0f}원)이 1회 주문금액({preset.order_amount:,.0f}원)보다 높습니다."
                        )
                        continue
                    try:
                        order = self.broker.buy(
                            code=item.code,
                            name=quote.name,
                            quantity=qty,
                            price=quote.price,
                            reason=f"[{preset.name}] {buy_reason}",
                        )
                        self._last_order_ts[item.code] = now_ts
                        item.buy_count = current_buy_count + 1
                        self.order_executed.emit(order)
                        msg = (
                            f"🔴 [매수 체결] {order.name}({order.code}) {order.quantity}주 @ "
                            f"{format_price(order.price, order.currency)} | 사유: {buy_reason}"
                        )
                        self._log(msg)
                        self.notifier.send(msg)
                    except Exception as exc:
                        self._log(f"[매수 실패] {item.name}({item.code}): {exc}")

        summary = self.broker.get_account_summary(self._latest_prices)
        self.account_updated.emit(summary)

    def _log(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_emitted.emit(f"[{ts}] {msg}")
