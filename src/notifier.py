from __future__ import annotations

import requests


class TelegramNotifier:
    """선택적 텔레그램 봇 알림 전송기."""

    def __init__(self, enabled: bool = False, bot_token: str = "", chat_id: str = ""):
        self.enabled = enabled
        self.bot_token = bot_token.strip()
        self.chat_id = chat_id.strip()

    def configure(self, enabled: bool, bot_token: str, chat_id: str) -> None:
        self.enabled = enabled
        self.bot_token = bot_token.strip()
        self.chat_id = chat_id.strip()

    def send(self, text: str) -> bool:
        if not self.enabled or not self.bot_token or not self.chat_id:
            return False
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        try:
            resp = requests.post(
                url,
                json={"chat_id": self.chat_id, "text": text},
                timeout=5,
            )
            return resp.status_code == 200
        except Exception:
            return False
