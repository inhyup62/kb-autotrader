from __future__ import annotations

import time
from datetime import datetime
from typing import Any, Dict, List, Tuple

import requests

from .models import Position, StockQuote, detect_market


class KBAPIError(Exception):
    """KB증권 Open API 호출 오류."""


class KBOpenAPIClient:
    """KB증권 Open API (REST / OAuth 2.0) 연동 클라이언트.

    국내주식(KR) 및 해외주식(US) 시세 조회·주문·잔고 조회를 지원합니다.
    """

    ENDPOINTS = {
        "token": "/oauth2/token",
        "domestic_price": "/v1/domestic-stock/quotations/inquire-price",
        "domestic_order": "/v1/domestic-stock/trading/order-cash",
        "domestic_balance": "/v1/domestic-stock/trading/inquire-balance",
        "overseas_price": "/v1/overseas-stock/quotations/price",
        "overseas_order": "/v1/overseas-stock/trading/order",
    }

    def __init__(
        self,
        base_url: str = "https://developer.kbsec.com:32484",
        app_key: str = "",
        app_secret: str = "",
        account_no: str = "",
        account_prdt: str = "01",
        timeout: int = 10,
    ):
        self.base_url = base_url.rstrip("/")
        self.app_key = app_key.strip()
        self.app_secret = app_secret.strip()
        self.account_no = account_no.replace("-", "").strip()
        self.account_prdt = account_prdt.strip() or "01"
        self.timeout = timeout

        self._access_token: str = ""
        self._token_expires_at: float = 0.0
        self._session = requests.Session()

    @property
    def is_configured(self) -> bool:
        return bool(self.app_key and self.app_secret)

    def ensure_token(self, force_refresh: bool = False) -> str:
        if not self.is_configured:
            raise KBAPIError("KB증권 App Key / App Secret이 설정되지 않았습니다.")

        now = time.time()
        if not force_refresh and self._access_token and now < self._token_expires_at - 60:
            return self._access_token

        url = f"{self.base_url}{self.ENDPOINTS['token']}"
        payload = {
            "grant_type": "client_credentials",
            "appkey": self.app_key,
            "appsecret": self.app_secret,
        }
        try:
            resp = self._session.post(
                url,
                json=payload,
                headers={"Content-Type": "application/json; charset=utf-8"},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as exc:
            raise KBAPIError(f"KB증권 토큰 발급 실패: {exc}") from exc

        token = data.get("access_token") or data.get("token")
        if not token:
            raise KBAPIError(f"토큰 응답에 access_token이 없습니다: {data}")

        expires_in = int(data.get("expires_in", 86400))
        self._access_token = str(token)
        self._token_expires_at = now + expires_in
        return self._access_token

    def _headers(self) -> Dict[str, str]:
        token = self.ensure_token()
        return {
            "Content-Type": "application/json; charset=utf-8",
            "Authorization": f"Bearer {token}",
            "appkey": self.app_key,
            "appsecret": self.app_secret,
        }

    def test_connection(self) -> Tuple[bool, str]:
        if not self.is_configured:
            return False, "App Key와 App Secret을 먼저 입력해 주세요."
        try:
            self.ensure_token(force_refresh=True)
            return True, "KB증권 Open API 인증 토큰 발급에 성공했습니다."
        except Exception as exc:
            return False, str(exc)

    def get_quote(self, code: str, fallback_name: str = "") -> StockQuote:
        if detect_market(code) == "US":
            return self.get_overseas_quote(code, fallback_name)
        return self.get_domestic_quote(code, fallback_name)

    def get_domestic_quote(self, code: str, fallback_name: str = "") -> StockQuote:
        """국내주식 현재가 조회 (POST)."""
        url = f"{self.base_url}{self.ENDPOINTS['domestic_price']}"
        payload = {
            "tr_id": "INQUIRE_PRICE",
            "pdno": code,
            "mrkt_div_code": "J",
        }
        try:
            resp = self._session.post(url, json=payload, headers=self._headers(), timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as exc:
            raise KBAPIError(f"국내 시세 조회 실패({code}): {exc}") from exc

        output = data.get("output") or data.get("data") or data
        price = float(output.get("stck_prpr") or output.get("cur_prc") or 0)
        if price <= 0:
            raise KBAPIError(f"국내 시세 응답 파싱 실패({code}): {data}")

        prev_close = float(output.get("stck_sdpr") or output.get("base_prc") or price)
        change_pct = float(output.get("prdy_ctrt") or 0.0)
        if change_pct == 0.0 and prev_close > 0:
            change_pct = ((price - prev_close) / prev_close) * 100.0

        return StockQuote(
            code=code,
            name=str(output.get("hts_kor_isnm") or output.get("stk_nm") or fallback_name or code),
            price=price,
            prev_close=prev_close,
            change_pct=round(change_pct, 2),
            volume=int(float(output.get("acml_vol") or output.get("trde_qty") or 0)),
            high=float(output.get("stck_hgpr") or price),
            low=float(output.get("stck_lwpr") or price),
            timestamp=datetime.now().strftime("%H:%M:%S"),
            source="KB API",
            market="KR",
            currency="KRW",
        )

    def get_overseas_quote(self, symbol: str, fallback_name: str = "", exchange: str = "NAS") -> StockQuote:
        """해외주식(미국) 현재가 조회 (POST)."""
        url = f"{self.base_url}{self.ENDPOINTS['overseas_price']}"
        payload = {
            "tr_id": "OVERSEAS_PRICE",
            "excd": exchange,
            "symb": symbol.upper(),
        }
        try:
            resp = self._session.post(url, json=payload, headers=self._headers(), timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as exc:
            raise KBAPIError(f"해외 시세 조회 실패({symbol}): {exc}") from exc

        output = data.get("output") or data.get("data") or data
        price = float(output.get("last") or output.get("cur_prc") or 0)
        if price <= 0:
            raise KBAPIError(f"해외 시세 응답 파싱 실패({symbol}): {data}")

        prev_close = float(output.get("base") or price)
        change_pct = float(output.get("rate") or 0.0)
        if change_pct == 0.0 and prev_close > 0:
            change_pct = ((price - prev_close) / prev_close) * 100.0

        return StockQuote(
            code=symbol.upper(),
            name=str(output.get("rsym") or output.get("stk_nm") or fallback_name or symbol.upper()),
            price=round(price, 2),
            prev_close=round(prev_close, 2),
            change_pct=round(change_pct, 2),
            volume=int(float(output.get("tvol") or 0)),
            high=float(output.get("high") or price),
            low=float(output.get("low") or price),
            timestamp=datetime.now().strftime("%H:%M:%S"),
            source="KB API(미국)",
            market="US",
            currency="USD",
        )

    def place_order(
        self,
        side: str,
        code: str,
        quantity: int,
        price: float = 0.0,
        order_type: str = "market",
    ) -> Dict[str, Any]:
        if detect_market(code) == "US":
            return self.place_overseas_order(side, code, quantity, price=price, order_type=order_type)
        return self.place_domestic_order(side, code, quantity, price=price, order_type=order_type)

    def place_domestic_order(
        self,
        side: str,
        code: str,
        quantity: int,
        price: float = 0.0,
        order_type: str = "market",
    ) -> Dict[str, Any]:
        """국내주식 현금 매수/매도 주문."""
        if not self.account_no:
            raise KBAPIError("KB증권 계좌번호가 설정되지 않았습니다.")

        url = f"{self.base_url}{self.ENDPOINTS['domestic_order']}"
        ord_dvsn = "01" if order_type == "market" else "00"
        payload = {
            "cano": self.account_no[:8],
            "acnt_prdt_cd": self.account_prdt,
            "pdno": code,
            "sll_buy_dvsn_cd": "02" if side.upper() == "BUY" else "01",
            "ord_dvsn": ord_dvsn,
            "ord_qty": str(int(quantity)),
            "ord_unpr": "0" if order_type == "market" else str(int(price)),
        }
        try:
            resp = self._session.post(url, json=payload, headers=self._headers(), timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as exc:
            raise KBAPIError(f"국내 주문 전송 실패({side} {code}): {exc}") from exc

    def place_overseas_order(
        self,
        side: str,
        symbol: str,
        quantity: int,
        price: float = 0.0,
        order_type: str = "limit",
        exchange: str = "NASD",
    ) -> Dict[str, Any]:
        """해외주식(미국) 매수/매도 주문."""
        if not self.account_no:
            raise KBAPIError("KB증권 계좌번호가 설정되지 않았습니다.")

        url = f"{self.base_url}{self.ENDPOINTS['overseas_order']}"
        payload = {
            "cano": self.account_no[:8],
            "acnt_prdt_cd": self.account_prdt,
            "ovrs_excg_cd": exchange,
            "pdno": symbol.upper(),
            "sll_buy_dvsn_cd": "02" if side.upper() == "BUY" else "01",
            "ord_dvsn": "00" if order_type == "limit" else "01",
            "ord_qty": str(int(quantity)),
            "ovrs_ord_unpr": f"{price:.2f}" if price > 0 else "0",
        }
        try:
            resp = self._session.post(url, json=payload, headers=self._headers(), timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as exc:
            raise KBAPIError(f"해외 주문 전송 실패({side} {symbol}): {exc}") from exc

    def get_balance(self) -> Tuple[float, List[Position]]:
        """계좌 예수금 및 보유종목 조회."""
        if not self.account_no:
            raise KBAPIError("KB증권 계좌번호가 설정되지 않았습니다.")

        url = f"{self.base_url}{self.ENDPOINTS['domestic_balance']}"
        payload = {
            "cano": self.account_no[:8],
            "acnt_prdt_cd": self.account_prdt,
        }
        try:
            resp = self._session.post(url, json=payload, headers=self._headers(), timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as exc:
            raise KBAPIError(f"잔고 조회 실패: {exc}") from exc

        summary_list = data.get("output2") or []
        cash = 0.0
        if isinstance(summary_list, list) and summary_list:
            cash = float(summary_list[0].get("dnca_tot_amt") or summary_list[0].get("prvs_rcdl_excc_amt") or 0)
        elif isinstance(summary_list, dict):
            cash = float(summary_list.get("dnca_tot_amt") or 0)

        positions: List[Position] = []
        for row in data.get("output1") or []:
            qty = int(float(row.get("hldg_qty") or 0))
            if qty <= 0:
                continue
            code = str(row.get("pdno") or "")
            market = detect_market(code)
            cur_price = float(row.get("prpr") or 0)
            avg_price = float(row.get("pchs_avg_pric") or cur_price)
            positions.append(
                Position(
                    code=code,
                    name=str(row.get("prdt_name") or ""),
                    quantity=qty,
                    avg_price=avg_price,
                    current_price=cur_price,
                    highest_price=max(cur_price, avg_price),
                    market=market,
                    currency="USD" if market == "US" else "KRW",
                )
            )
        return cash, positions
