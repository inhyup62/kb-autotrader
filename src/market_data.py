from __future__ import annotations

import random
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import requests

from .kb_api import KBOpenAPIClient
from .models import StockQuote, detect_market, normalize_symbol

# 오프라인/장외 시뮬레이션용 대표 종목 기준가 (국내 KRW / 미국 USD)
_DEFAULT_SIM_KR: Dict[str, Tuple[str, float]] = {
    "005930": ("삼성전자", 72000.0),
    "000660": ("SK하이닉스", 185000.0),
    "035420": ("NAVER", 192000.0),
    "035720": ("카카오", 42500.0),
    "005380": ("현대차", 238000.0),
    "373220": ("LG에너지솔루션", 385000.0),
    "068270": ("셀트리온", 182000.0),
    "105560": ("KB금융", 86000.0),
}

_DEFAULT_SIM_US: Dict[str, Tuple[str, float]] = {
    "AAPL": ("Apple", 235.0),
    "TSLA": ("Tesla", 320.0),
    "NVDA": ("NVIDIA", 138.0),
    "MSFT": ("Microsoft", 430.0),
    "AMZN": ("Amazon", 215.0),
    "GOOGL": ("Alphabet", 182.0),
    "META": ("Meta", 595.0),
    "QQQ": ("Invesco QQQ", 510.0),
    "SPY": ("SPDR S&P 500", 598.0),
}

# 오프라인/시뮬레이션 및 한글 별칭 검색용 인기 국내·미국 종목 사전
# (code, name, market, aliases)
_POPULAR_STOCKS: List[Tuple[str, str, str, str]] = [
    # 국내 대표주 & ETF
    ("005930", "삼성전자", "KR", "삼전 samsung"),
    ("000660", "SK하이닉스", "KR", "하닉 하이닉스 hynix"),
    ("035420", "NAVER", "KR", "네이버"),
    ("035720", "카카오", "KR", "kakao"),
    ("005380", "현대차", "KR", "현대자동차 hyundai"),
    ("000270", "기아", "KR", "기아차 kia"),
    ("373220", "LG에너지솔루션", "KR", "엘지엔솔 엔솔"),
    ("207940", "삼성바이오로직스", "KR", "삼바"),
    ("068270", "셀트리온", "KR", "celltrion"),
    ("005490", "POSCO홀딩스", "KR", "포스코 posco"),
    ("105560", "KB금융", "KR", "국민은행 kb"),
    ("055550", "신한지주", "KR", "신한은행"),
    ("086790", "하나금융지주", "KR", "하나은행"),
    ("012450", "한화에어로스페이스", "KR", "한화에어로 방산"),
    ("034020", "두산에너빌리티", "KR", "두산중공업 원전"),
    ("051910", "LG화학", "KR", "엘지화학"),
    ("006400", "삼성SDI", "KR", "삼성에스디아이"),
    ("028260", "삼성물산", "KR", ""),
    ("066570", "LG전자", "KR", "엘지전자"),
    ("017670", "SK텔레콤", "KR", "skt"),
    ("030200", "KT", "KR", "케이티"),
    ("086520", "에코프로", "KR", "ecopro"),
    ("247540", "에코프로비엠", "KR", "ecoprobm"),
    ("196170", "알테오젠", "KR", "alteogen"),
    ("069500", "KODEX 200", "KR", "코스피 etf"),
    ("360750", "TIGER 미국S&P500", "KR", "타이거 s&p500 etf"),
    ("133690", "TIGER 미국나스닥100", "KR", "타이거 나스닥 etf"),
    # 미국 대표주 & ETF (한글 검색 지원)
    ("AAPL", "Apple", "US", "애플 아이폰"),
    ("TSLA", "Tesla", "US", "테슬라 전기차"),
    ("NVDA", "NVIDIA", "US", "엔비디아 ai 반도체"),
    ("MSFT", "Microsoft", "US", "마이크로소프트 마소"),
    ("AMZN", "Amazon", "US", "아마존"),
    ("GOOGL", "Alphabet (Google)", "US", "구글 알파벳"),
    ("META", "Meta Platforms", "US", "메타 페이스북"),
    ("NFLX", "Netflix", "US", "넷플릭스"),
    ("AMD", "AMD", "US", "에이엠디 반도체"),
    ("INTC", "Intel", "US", "인텔"),
    ("AVGO", "Broadcom", "US", "브로드컴"),
    ("PLTR", "Palantir", "US", "팔란티어"),
    ("IONQ", "IonQ", "US", "아이온큐 양자"),
    ("COIN", "Coinbase", "US", "코인베이스"),
    ("BRK-B", "Berkshire Hathaway", "US", "버크셔 워렌버핏"),
    ("KO", "Coca-Cola", "US", "코카콜라 배당"),
    ("SCHD", "Schwab US Dividend ETF", "US", "슈드 배당 etf"),
    ("QQQ", "Invesco QQQ", "US", "큐큐큐 나스닥 etf"),
    ("SPY", "SPDR S&P 500", "US", "스파이 s&p500 etf"),
    ("VOO", "Vanguard S&P 500", "US", "부 s&p500 etf"),
    ("TQQQ", "ProShares UltraPro QQQ", "US", "티큐 나스닥 3배 레버리지"),
    ("SOXL", "Direxion Semiconductor Bull 3X", "US", "속슬 반도체 3배 레버리지"),
]


class MarketDataProvider:
    """국내(KR) 및 미국(US) 통합 시세 공급기.

    API 키가 없어도 바로 연습/테스트할 수 있도록 3가지 소스를 지원합니다:
    1. KB API: 사용자가 KB증권 API 키를 입력했을 때 (국내/미국)
    2. 무료 시세 (API 키 불필요): 국내=네이버 금융, 미국=Yahoo Finance
    3. 시뮬레이션(모의 시세): 장외 시간(야간/주말)이나 오프라인에서도 24시간 테스트 가능
    """

    def __init__(
        self,
        kb_client: Optional[KBOpenAPIClient] = None,
        mode: str = "auto",
        fallback_fx_rate: float = 1400.0,
    ):
        self.kb_client = kb_client
        self.mode = mode  # "auto" | "kb" | "naver" | "sim"
        self.fallback_fx_rate = fallback_fx_rate
        self._fx_cache: Tuple[float, float] = (0.0, fallback_fx_rate)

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
        # 시뮬레이션 상태
        self._sim_state: Dict[str, Dict[str, object]] = {}

    def set_source_mode(self, mode: str) -> None:
        self.mode = mode

    def set_kb_client(self, kb_client: Optional[KBOpenAPIClient]) -> None:
        self.kb_client = kb_client

    def set_fallback_fx_rate(self, rate: float) -> None:
        if rate > 0:
            self.fallback_fx_rate = rate

    def get_usd_krw_rate(self) -> float:
        """실시간 USD/KRW 환율을 조회합니다 (10분 캐시, 오프라인 시 설정값 폴백)."""
        if self.mode == "sim":
            return self.fallback_fx_rate
        now = time.time()
        if self._fx_cache[0] > 0 and now - self._fx_cache[0] < 600:
            return self._fx_cache[1]
        try:
            url = "https://query1.finance.yahoo.com/v8/finance/chart/KRW=X"
            resp = self._session.get(url, params={"interval": "1d", "range": "5d"}, timeout=5)
            resp.raise_for_status()
            data = resp.json()
            meta = data["chart"]["result"][0]["meta"]
            rate = float(meta.get("regularMarketPrice") or meta.get("chartPreviousClose") or 0)
            if 900 <= rate <= 2500:
                self._fx_cache = (now, round(rate, 2))
                return self._fx_cache[1]
        except Exception:
            pass
        return self.fallback_fx_rate

    def get_quote(self, code: str, fallback_name: str = "") -> StockQuote:
        code = normalize_symbol(code)
        market = detect_market(code)

        if self.mode == "sim":
            return self._get_sim_quote(code, fallback_name, market)

        if self.mode == "kb":
            if self.kb_client and self.kb_client.is_configured:
                return self.kb_client.get_quote(code, fallback_name)
            raise RuntimeError("시세 소스가 KB API로 설정되었지만 API 키가 입력되지 않았습니다.")

        if self.mode == "naver":
            try:
                if market == "US":
                    return self._get_yahoo_us_quote(code, fallback_name)
                return self._get_naver_kr_quote(code, fallback_name)
            except Exception:
                return self._get_sim_quote(code, fallback_name, market)

        # mode == "auto": KB API -> 무료 시세(국내 네이버 / 미국 Yahoo) -> 시뮬레이션
        if self.kb_client and self.kb_client.is_configured:
            try:
                return self.kb_client.get_quote(code, fallback_name)
            except Exception:
                pass

        try:
            if market == "US":
                return self._get_yahoo_us_quote(code, fallback_name)
            return self._get_naver_kr_quote(code, fallback_name)
        except Exception:
            return self._get_sim_quote(code, fallback_name, market)

    def get_close_history(self, code: str, count: int = 60, current_price: Optional[float] = None) -> List[float]:
        """보조지표(이평선, RSI, 볼린저밴드) 계산용 종가 리스트 반환."""
        code = normalize_symbol(code)
        market = detect_market(code)
        if self.mode == "sim":
            return self._get_sim_history(code, count, current_price, market)

        now = time.time()
        cached = self._candle_cache.get(code)
        if cached and now - cached[0] < 300:
            closes = list(cached[1])
        else:
            if market == "US":
                closes = self._fetch_yahoo_daily_closes(code)
            else:
                closes = self._fetch_naver_daily_closes(code, count)
            if closes:
                self._candle_cache[code] = (now, list(closes))
            else:
                closes = self._get_sim_history(code, count, current_price, market)

        if current_price and current_price > 0:
            if closes:
                closes = closes[:-1] + [current_price]
            else:
                closes = [current_price]
        return closes[-count:]

    def lookup_stock_name(self, code: str) -> str:
        """종목코드/티커로 종목명을 조회합니다."""
        code = normalize_symbol(code)
        market = detect_market(code)
        if market == "US":
            default_name = _DEFAULT_SIM_US.get(code, (code, 100.0))[0]
            try:
                quote = self._get_yahoo_us_quote(code, default_name)
                return quote.name or default_name
            except Exception:
                return default_name
        else:
            default_name = _DEFAULT_SIM_KR.get(code, (code, 50000.0))[0]
            try:
                quote = self._get_naver_kr_quote(code, default_name)
                return quote.name or default_name
            except Exception:
                return default_name

    def search_stocks(self, query: str, limit: int = 20) -> List[Dict[str, str]]:
        """종목명·코드·티커로 국내/미국 주식을 통합 검색합니다.

        반환 형태: [{"code": "005930", "name": "삼성전자", "market": "KR", "exchange": "KOSPI"}, ...]
        - 온라인 시: 네이버 증권 자동완성(국내/해외) + Yahoo Finance(미국) 실시간 검색
        - 오프라인/보강: 내장 인기 국내·미국 종목 사전(한글 별칭 포함) 병합
        """
        q = query.strip()
        results: List[Dict[str, str]] = []
        seen: set[str] = set()

        def add_item(code: str, name: str, market: str, exchange: str = "") -> None:
            norm = normalize_symbol(code)
            if not norm or norm in seen:
                return
            seen.add(norm)
            results.append(
                {
                    "code": norm,
                    "name": name.strip() or norm,
                    "market": market,
                    "exchange": exchange or ("미국" if market == "US" else "국내"),
                }
            )

        # 빈 검색어면 인기 종목 목록 바로 표시
        if not q:
            for code, name, market, _ in _POPULAR_STOCKS[:limit]:
                add_item(code, name, market)
            return results

        q_lower = q.lower()

        # 1) 내장 인기 종목 사전 우선 매칭 (한글로 "애플", "테슬라", "엔비디아", "삼전" 등 즉시 검색)
        for code, name, market, aliases in _POPULAR_STOCKS:
            haystack = f"{code} {name} {aliases}".lower()
            if q_lower in haystack:
                add_item(code, name, market)

        # 2) 온라인 실시간 검색 (시뮬레이션 전용 모드가 아닐 때)
        if self.mode != "sim":
            # 2-a) 네이버 증권 자동완성 API (국내 + 해외주식 지원)
            try:
                resp = self._session.get(
                    "https://ac.stock.naver.com/ac",
                    params={"q": q, "target": "stock"},
                    timeout=4,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    for item in data.get("items") or []:
                        raw_code = str(item.get("code") or "").strip()
                        name = str(item.get("name") or "").strip()
                        nation = str(item.get("nationCode") or "").upper()
                        type_name = str(item.get("typeName") or "")
                        if not raw_code or not name:
                            continue
                        if nation == "KOR" or (len(raw_code) == 6 and raw_code.isdigit()):
                            add_item(raw_code, name, "KR", type_name or "KRX")
                        elif nation == "USA":
                            # 네이버 해외 코드는 AAPL.O 형태일 수 있으므로 티커만 추출
                            ticker = raw_code.split(".")[0].upper()
                            add_item(ticker, name, "US", type_name or "US")
            except Exception:
                pass

            # 2-b) Yahoo Finance 검색 API (영문 티커/기업명 검색 보강)
            if re.search(r"[A-Za-z]", q):
                try:
                    resp = self._session.get(
                        "https://query1.finance.yahoo.com/v1/finance/search",
                        params={"q": q, "quotesCount": 10, "newsCount": 0},
                        timeout=4,
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        for item in data.get("quotes") or []:
                            qtype = str(item.get("quoteType") or "").upper()
                            if qtype not in ("EQUITY", "ETF"):
                                continue
                            sym = str(item.get("symbol") or "").strip().upper()
                            # 미국 거래소 종목(점 없는 티커 또는 BRK-B 등)만 선별
                            if "." in sym:
                                continue
                            name = str(item.get("shortname") or item.get("longname") or sym)
                            exch = str(item.get("exchDisp") or item.get("exchange") or "US")
                            add_item(sym, name, "US", exch)
                except Exception:
                    pass

        return results[:limit]

    # --- 국내 무료 시세 (네이버 금융) ---
    def _get_naver_kr_quote(self, code: str, fallback_name: str = "") -> StockQuote:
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
            source="네이버(국내)",
            market="KR",
            currency="KRW",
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

    # --- 미국 무료 시세 (Yahoo Finance) ---
    def _get_yahoo_us_quote(self, symbol: str, fallback_name: str = "") -> StockQuote:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
        resp = self._session.get(url, params={"interval": "1d", "range": "3mo"}, timeout=6)
        resp.raise_for_status()
        data = resp.json()

        results = (data.get("chart") or {}).get("result") or []
        if not results:
            raise ValueError(f"Yahoo Finance 시세 데이터 없음: {symbol}")

        result = results[0]
        meta = result.get("meta") or {}
        price = float(meta.get("regularMarketPrice") or 0)
        if price <= 0:
            raise ValueError(f"유효하지 않은 미국주식 가격({symbol})")

        prev_close = float(meta.get("chartPreviousClose") or meta.get("previousClose") or price)
        change_pct = ((price - prev_close) / prev_close) * 100.0 if prev_close > 0 else 0.0
        name = str(meta.get("shortName") or meta.get("longName") or fallback_name or symbol)

        # 응답에 포함된 일봉 종가도 함께 캐시
        quote_block = ((result.get("indicators") or {}).get("quote") or [{}])[0]
        raw_closes = quote_block.get("close") or []
        closes = [round(float(c), 2) for c in raw_closes if c is not None and float(c) > 0]
        if closes:
            self._candle_cache[symbol] = (time.time(), closes)

        return StockQuote(
            code=symbol,
            name=name,
            price=round(price, 2),
            prev_close=round(prev_close, 2),
            change_pct=round(change_pct, 2),
            volume=int(meta.get("regularMarketVolume") or 0),
            high=round(float(meta.get("regularMarketDayHigh") or price), 2),
            low=round(float(meta.get("regularMarketDayLow") or price), 2),
            timestamp=datetime.now().strftime("%H:%M:%S"),
            source="Yahoo(미국)",
            market="US",
            currency="USD",
        )

    def _fetch_yahoo_daily_closes(self, symbol: str) -> List[float]:
        try:
            self._get_yahoo_us_quote(symbol)
            cached = self._candle_cache.get(symbol)
            return list(cached[1]) if cached else []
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

    # --- 시뮬레이션(모의 시세 - 국내/미국 모두 지원) ---
    def _ensure_sim_stock(self, code: str, fallback_name: str = "", market: str = "KR") -> Dict[str, object]:
        if code not in self._sim_state:
            if market == "US":
                default_name, base_price = _DEFAULT_SIM_US.get(code, (fallback_name or code, 150.0))
            else:
                default_name, base_price = _DEFAULT_SIM_KR.get(code, (fallback_name or f"종목{code}", 50000.0))

            history: List[float] = []
            p = base_price * random.uniform(0.95, 1.05)
            for _ in range(59):
                if market == "US":
                    p = max(1.0, round(p * (1 + random.uniform(-0.025, 0.025)), 2))
                else:
                    p = max(1000.0, round(p * (1 + random.uniform(-0.025, 0.025)), -2))
                history.append(p)
            history.append(base_price)
            self._sim_state[code] = {
                "name": fallback_name or default_name,
                "market": market,
                "currency": "USD" if market == "US" else "KRW",
                "base_price": base_price,
                "current_price": base_price,
                "high": base_price,
                "low": base_price,
                "volume": random.randint(100_000, 1_500_000),
                "history": history,
            }
        return self._sim_state[code]

    def _get_sim_quote(self, code: str, fallback_name: str = "", market: str = "KR") -> StockQuote:
        st = self._ensure_sim_stock(code, fallback_name, market)
        cur = float(st["current_price"])
        base = float(st["base_price"])
        delta_pct = random.uniform(-0.018, 0.018)
        if market == "US":
            new_price = max(1.0, round(cur * (1.0 + delta_pct), 2))
        else:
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
            source="시뮬(미국)" if market == "US" else "시뮬(국내)",
            market=market,
            currency="USD" if market == "US" else "KRW",
        )

    def _get_sim_history(
        self,
        code: str,
        count: int,
        current_price: Optional[float] = None,
        market: str = "KR",
    ) -> List[float]:
        st = self._ensure_sim_stock(code, market=market)
        history: List[float] = list(st["history"])  # type: ignore[arg-type]
        if current_price and current_price > 0:
            history[-1] = current_price
        return history[-count:]
