from __future__ import annotations

import random
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import requests

from .kb_api import KBOpenAPIClient
from .models import StockQuote

# 오프라인/장외 시뮬레이션용 대표 종목 기준가
_DEFAULT_SIM_STOCKS: Dict[str, Tuple[str, float]] = {
    "005930": ("삼성전자", 72000.0),
    "000660": ("SK하이닉스", 185000.0),
    "035420": ("NAVER", 192000.0),
    "035720": ("카카오", 42500.0),
    "005380": ("현대차", 238000.0),
    "373220": ("LG에너지솔루션", 385000.0),
    "068270": ("셀트리온", 182000.0),
    "105560": ("KB금융", 86000.0),
}


class MarketDataProvider:
    """통합 시세 공급기.

    API 키가 없어도 바로 연습/테스트할 수 있도록 3가지 소스를 지원합니다:
    1. KB API: 사용자가 KB증권 API 키를 입력했을 때
    2. 네이버 금융 무료 시세: API 키 없이도 실제 국내주식 현재가 및 일봉 차트 조회
    3. 시뮬레이션(모의 시세): 장외 시간(야간/주말)이나 오프라인에서도 자동매매 로직 테스트 가능
    """

    def __init__(self, kb_client: Optional[KBOpenAPIClient] = None, mode: str = "auto"):
        self.kb_client = kb_client
        self.mode = mode  # "auto" | "kb" | "naver" | "sim"
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
                )
            }
        )
        # 일봉 캐시: code -> (fetched_ts, closes_list)
        self._candle_cache: Dict[str, Tuple[float, List[float]]] = {}
        # 시뮬레이션 상태: code -> (name, base_price, current_price, history)
        self._sim_state: Dict[str, Dict[str, object]] = {}

    def set_source_mode(self, mode: str) -> None:
        self.mode = mode

    def set_kb_client(self, kb_client: Optional[KBOpenAPIClient]) -> None:
        self.kb_client = kb_client

    def get_quote(self, code: str, fallback_name: str = "") -> StockQuote:
        code = code.strip()
        if self.mode == "sim":
            return self._get_sim_quote(code, fallback_name)

        if self.mode == "kb":
            if self.kb_client and self.kb_client.is_configured:
                return self.kb_client.get_domestic_quote(code, fallback_name)
            raise RuntimeError("시세 소스가 KB API로 설정되었지만 API 키가 입력되지 않았습니다.")

        if self.mode == "naver":
            try:
                return self._get_naver_quote(code, fallback_name)
            except Exception:
                return self._get_sim_quote(code, fallback_name)

        # mode == "auto": KB API -> 네이버 무료시세 -> 시뮬레이션 순으로 자동 선택
        if self.kb_client and self.kb_client.is_configured:
            try:
                return self.kb_client.get_domestic_quote(code, fallback_name)
            except Exception:
                pass

        try:
            return self._get_naver_quote(code, fallback_name)
        except Exception:
            return self._get_sim_quote(code, fallback_name)

    def get_close_history(self, code: str, count: int = 60, current_price: Optional[float] = None) -> List[float]:
        """보조지표(이평선, RSI, 볼린저밴드) 계산용 종가 리스트 반환."""
        code = code.strip()
        if self.mode == "sim":
            return self._get_sim_history(code, count, current_price)

        now = time.time()
        cached = self._candle_cache.get(code)
        if cached and now - cached[0] < 300:
            closes = list(cached[1])
        else:
            closes = self._fetch_naver_daily_closes(code, count)
            if closes:
                self._candle_cache[code] = (now, list(closes))
            else:
                closes = self._get_sim_history(code, count, current_price)

        if current_price and current_price > 0:
            if closes:
                closes = closes[:-1] + [current_price]
            else:
                closes = [current_price]
        return closes[-count:]

    def lookup_stock_name(self, code: str) -> str:
        """종목코드로 종목명을 조회합니다."""
        code = code.strip()
        if code in _DEFAULT_SIM_STOCKS:
            default_name = _DEFAULT_SIM_STOCKS[code][0]
        else:
            default_name = code
        try:
            quote = self._get_naver_quote(code, default_name)
            return quote.name or default_name
        except Exception:
            return default_name

    # --- 네이버 금융 무료 시세 (API 키 불필요) ---
    def _get_naver_quote(self, code: str, fallback_name: str = "") -> StockQuote:
        url = f"https://polling.finance.naver.com/api/realtime/domestic/stock/{code}"
        resp = self._session.get(url, timeout=6)
        resp.raise_for_status()
        data = resp.json()

        datas = data.get("datas") or []
        if not datas:
            raise ValueError(f"네이버 시세 데이터 없음: {code}")

        item = datas[0]
        price = self._parse_num(item.get("closePrice") or item.get("closePriceRaw"))
        if price <= 0:
            raise ValueError(f"유효하지 않은 가격({code})")

        change_pct = self._parse_num(item.get("fluctuationsRatio"), allow_negative=True)
        compare_prev = self._parse_num(item.get("compareToPreviousClosePrice"), allow_negative=True)
        prev_close = price - compare_prev if compare_prev else price
        name = str(item.get("stockName") or fallback_name or code)

        return StockQuote(
            code=code,
            name=name,
            price=price,
            prev_close=prev_close,
            change_pct=round(change_pct, 2),
            volume=int(self._parse_num(item.get("accumulatedTradingVolume"))),
            high=self._parse_num(item.get("highPrice")) or price,
            low=self._parse_num(item.get("lowPrice")) or price,
            timestamp=datetime.now().strftime("%H:%M:%S"),
            source="네이버 시세",
        )

    def _fetch_naver_daily_closes(self, code: str, count: int = 60) -> List[float]:
        url = "https://fchart.stock.naver.com/sise.nhn"
        params = {
            "symbol": code,
            "timeframe": "day",
            "count": str(max(count, 40)),
            "requestType": "0",
        }
        try:
            resp = self._session.get(url, params=params, timeout=6)
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
            closes: List[float] = []
            for item in root.findall(".//item"):
                raw = item.attrib.get("data", "")
                parts = raw.split("|")
                if len(parts) >= 5:
                    close_val = float(parts[4])
                    if close_val > 0:
                        closes.append(close_val)
            return closes
        except Exception:
            return []

    @staticmethod
    def _parse_num(val: object, allow_negative: bool = False) -> float:
        if val is None:
            return 0.0
        if isinstance(val, (int, float)):
            return float(val)
        text = str(val).replace(",", "").strip()
        if not text:
            return 0.0
        pattern = r"^-?\d+(\.\d+)?$" if allow_negative else r"^\d+(\.\d+)?$"
        if not re.match(pattern, text):
            cleaned = re.sub(r"[^0-9.\-]" if allow_negative else r"[^0-9.]", "", text)
            try:
                return float(cleaned)
            except ValueError:
                return 0.0
        return float(text)

    # --- 시뮬레이션(모의 시세) ---
    def _ensure_sim_stock(self, code: str, fallback_name: str = "") -> Dict[str, object]:
        if code not in self._sim_state:
            default_name, base_price = _DEFAULT_SIM_STOCKS.get(code, (fallback_name or f"종목{code}", 50000.0))
            history: List[float] = []
            p = base_price * random.uniform(0.95, 1.05)
            for _ in range(59):
                p = max(1000.0, round(p * (1 + random.uniform(-0.025, 0.025)), -2))
                history.append(p)
            history.append(base_price)
            self._sim_state[code] = {
                "name": fallback_name or default_name,
                "base_price": base_price,
                "current_price": base_price,
                "high": base_price,
                "low": base_price,
                "volume": random.randint(100_000, 1_500_000),
                "history": history,
            }
        return self._sim_state[code]

    def _get_sim_quote(self, code: str, fallback_name: str = "") -> StockQuote:
        st = self._ensure_sim_stock(code, fallback_name)
        cur = float(st["current_price"])
        base = float(st["base_price"])
        # 현실적인 틱 변동 (-1.8% ~ +1.8%)
        delta_pct = random.uniform(-0.018, 0.018)
        new_price = max(1000.0, round(cur * (1.0 + delta_pct), -2))
        st["current_price"] = new_price
        st["high"] = max(float(st["high"]), new_price)
        st["low"] = min(float(st["low"]), new_price)
        st["volume"] = int(st["volume"]) + random.randint(500, 15_000)

        history: List[float] = st["history"]  # type: ignore[assignment]
        history.append(new_price)
        if len(history) > 120:
            del history[:-120]

        change_pct = ((new_price - base) / base) * 100.0 if base > 0 else 0.0
        return StockQuote(
            code=code,
            name=str(st["name"]),
            price=new_price,
            prev_close=base,
            change_pct=round(change_pct, 2),
            volume=int(st["volume"]),
            high=float(st["high"]),
            low=float(st["low"]),
            timestamp=datetime.now().strftime("%H:%M:%S"),
            source="시뮬레이션",
        )

    def _get_sim_history(self, code: str, count: int, current_price: Optional[float] = None) -> List[float]:
        st = self._ensure_sim_stock(code)
        history: List[float] = list(st["history"])  # type: ignore[arg-type]
        if current_price and current_price > 0:
            history[-1] = current_price
        return history[-count:]
