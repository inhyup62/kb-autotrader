from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from src.broker import VirtualBroker
from src.config import decrypt_secret, encrypt_secret
from src.indicators import (
    calc_bollinger_bands,
    calc_rsi,
    calc_sma,
    is_dead_cross,
    is_golden_cross,
)
from src.market_data import MarketDataProvider
from src.models import (
    ConditionRule,
    Position,
    StockQuote,
    StrategyPreset,
    detect_market,
    is_valid_symbol,
)
from src.storage import AppStorage
from src.strategy import PresetManager, evaluate_buy_conditions, evaluate_sell_conditions


class TestAutoTraderCore(unittest.TestCase):
    def test_indicators(self) -> None:
        prices = [100 + i for i in range(30)]
        self.assertAlmostEqual(calc_sma(prices, 5), 127.0)
        rsi = calc_rsi(prices, 14)
        self.assertIsNotNone(rsi)
        self.assertEqual(rsi, 100.0)

        bb = calc_bollinger_bands(prices, 20, 2.0)
        self.assertIsNotNone(bb)
        self.assertLess(bb[0], bb[1])
        self.assertLess(bb[1], bb[2])

        # 골든크로스 테스트: 20일간 하락 후 마지막 날 급등
        gc_prices = [100.0] * 15 + [90.0, 90.0, 90.0, 90.0, 90.0, 200.0]
        self.assertTrue(is_golden_cross(gc_prices, 5, 20))

        # 데드크로스 테스트: 20일간 상승 후 마지막 날 급락
        dc_prices = [100.0] * 15 + [110.0, 110.0, 110.0, 110.0, 110.0, 10.0]
        self.assertTrue(is_dead_cross(dc_prices, 5, 20))

    def test_strategy_buy_and_sell(self) -> None:
        preset = StrategyPreset(
            id="test_p",
            name="테스트 조건식",
            buy_logic="AND",
            buy_rules=[
                ConditionRule(rule_type="price_lte", value=70000.0),
                ConditionRule(rule_type="change_pct_lte", value=-1.0),
            ],
            sell_rules=[
                ConditionRule(rule_type="take_profit_pct", value=5.0),
                ConditionRule(rule_type="stop_loss_pct", value=3.0),
                ConditionRule(rule_type="trailing_stop_pct", value=2.0),
            ],
        )

        quote_buy = StockQuote(code="005930", name="삼성전자", price=69000.0, change_pct=-1.5)
        ok, reason = evaluate_buy_conditions(preset, quote_buy, [70000.0] * 25)
        self.assertTrue(ok)
        self.assertIn("목표가 이하", reason)

        quote_no_buy = StockQuote(code="005930", name="삼성전자", price=69000.0, change_pct=0.5)
        ok2, _ = evaluate_buy_conditions(preset, quote_no_buy, [70000.0] * 25)
        self.assertFalse(ok2)

        # 익절 테스트
        pos = Position(code="005930", name="삼성전자", quantity=10, avg_price=70000.0, highest_price=74000.0)
        ok_tp, reason_tp = evaluate_sell_conditions(
            preset, StockQuote(code="005930", name="삼성전자", price=74000.0), [70000.0] * 25, pos
        )
        self.assertTrue(ok_tp)
        self.assertIn("익절", reason_tp)

        # 트레일링 스탑 테스트 (평단 70000, 고점 73000 -> 현재 71400 => 고점대비 -2.19%)
        pos_ts = Position(code="005930", name="삼성전자", quantity=10, avg_price=70000.0, highest_price=73000.0)
        ok_ts, reason_ts = evaluate_sell_conditions(
            preset, StockQuote(code="005930", name="삼성전자", price=71400.0), [70000.0] * 25, pos_ts
        )
        self.assertTrue(ok_ts)
        self.assertIn("트레일링 스탑", reason_ts)

    def test_virtual_broker_and_presets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            storage = AppStorage(
                db_path=tmp_path / "test.db",
                settings_path=tmp_path / "settings.json",
                watchlist_path=tmp_path / "watchlist.json",
            )
            broker = VirtualBroker(storage, apply_fee=False)

            # 매수 10주 @ 50,000원
            buy_order = broker.buy("005930", "삼성전자", 10, 50000.0, "테스트 매수")
            self.assertEqual(buy_order.quantity, 10)
            self.assertAlmostEqual(storage.get_virtual_cash(), 9_500_000.0)

            # 매도 10주 @ 55,000원 -> +50,000원 수익
            sell_order = broker.sell("005930", "삼성전자", 10, 55000.0, "테스트 매도")
            self.assertAlmostEqual(sell_order.realized_pnl, 50_000.0)
            self.assertAlmostEqual(storage.get_virtual_cash(), 10_050_000.0)
            self.assertIsNone(broker.get_position("005930"))

            # 프리셋 저장/불러오기/내보내기/가져오기 테스트
            pm = PresetManager(presets_dir=tmp_path / "presets")
            self.assertGreaterEqual(len(pm.list_presets()), 4)
            export_file = tmp_path / "exported.json"
            pm.export_preset_file("preset_rsi_rebound", export_file)
            imported = pm.import_preset_file(export_file)
            self.assertNotEqual(imported.id, "preset_rsi_rebound")
            self.assertEqual(imported.name, "많이 떨어지면 사고, 오르면 팔기 (추천)")

    def test_secret_encryption_roundtrip(self) -> None:
        secret = "KB_TEST_SECRET_KEY_12345!"
        enc = encrypt_secret(secret)
        self.assertNotEqual(enc, secret)
        self.assertEqual(decrypt_secret(enc), secret)

    def test_sim_market_data_no_api_required(self) -> None:
        md = MarketDataProvider(kb_client=None, mode="sim")
        q = md.get_quote("005930")
        self.assertEqual(q.code, "005930")
        self.assertEqual(q.market, "KR")
        self.assertGreater(q.price, 0)
        closes = md.get_close_history("005930", count=30, current_price=q.price)
        self.assertEqual(len(closes), 30)

        # 미국주식 시뮬레이션 테스트
        q_us = md.get_quote("AAPL")
        self.assertEqual(q_us.code, "AAPL")
        self.assertEqual(q_us.market, "US")
        self.assertEqual(q_us.currency, "USD")
        self.assertGreater(q_us.price, 0)

    def test_us_stock_virtual_broker_fx(self) -> None:
        self.assertEqual(detect_market("005930"), "KR")
        self.assertEqual(detect_market("AAPL"), "US")
        self.assertEqual(detect_market("BRK-B"), "US")
        self.assertTrue(is_valid_symbol("NVDA"))
        self.assertFalse(is_valid_symbol("12345"))

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            storage = AppStorage(
                db_path=tmp_path / "us_test.db",
                settings_path=tmp_path / "settings.json",
                watchlist_path=tmp_path / "watchlist.json",
            )
            broker = VirtualBroker(storage, apply_fee=False, fx_rate_getter=lambda: 1400.0)

            # AAPL 2주 @ $200 -> 2 * 200 * 1400 = 560,000원 차감
            buy_o = broker.buy("AAPL", "Apple", 2, 200.0, "미국 매수 테스트")
            self.assertEqual(buy_o.currency, "USD")
            self.assertAlmostEqual(storage.get_virtual_cash(), 9_440_000.0)

            # AAPL 2주 @ $220 매도 -> +$40 * 1400 = +56,000원 수익
            sell_o = broker.sell("AAPL", "Apple", 2, 220.0, "미국 매도 테스트")
            self.assertAlmostEqual(sell_o.realized_pnl, 56_000.0)
            self.assertAlmostEqual(storage.get_virtual_cash(), 10_056_000.0)

    def test_stock_search_kr_and_us(self) -> None:
        md = MarketDataProvider(kb_client=None, mode="sim")
        # 한글 국내주식 검색
        res_kr = md.search_stocks("삼성")
        self.assertTrue(any(r["code"] == "005930" and r["market"] == "KR" for r in res_kr))
        # 한글 별칭으로 미국주식 검색 ("테슬라" -> TSLA)
        res_tsla = md.search_stocks("테슬라")
        self.assertTrue(any(r["code"] == "TSLA" and r["market"] == "US" for r in res_tsla))
        # 영문 티커 검색
        res_nvda = md.search_stocks("nvda")
        self.assertTrue(any(r["code"] == "NVDA" and r["market"] == "US" for r in res_nvda))

    def test_gui_smoke_offscreen(self) -> None:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PySide6.QtWidgets import QApplication
        from src.ui.main_window import MainWindow
        from src.ui.stock_search_dialog import StockSearchDialog

        app = QApplication.instance() or QApplication([])
        win = MainWindow()
        self.assertEqual(win.view_stack.currentIndex(), 0)  # 부모님용 간편 화면이 기본값
        self.assertEqual(win.tabs.count(), 4)
        dlg = StockSearchDialog(win.market_data, initial_query="삼성", parent=win)
        dlg.close()
        win.close()


if __name__ == "__main__":
    unittest.main()
