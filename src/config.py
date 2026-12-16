from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes
import os
import sys
from pathlib import Path


def get_resource_path(rel_path: str) -> Path:
    """번들 리소스(아이콘, SVG 등)의 절대 경로를 반환합니다 (개발/PyInstaller .exe 겸용)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(getattr(sys, "_MEIPASS"))
    else:
        base = Path(__file__).resolve().parent.parent
    return base / rel_path


def get_app_dir() -> Path:
    """실행 환경(일반 파이썬 또는 PyInstaller .exe)에 맞는 데이터 루트 디렉토리 반환.

    공유 가능한 포터블 형태로 동작하도록, exe 실행 시 exe 옆의 `data/` 폴더를 사용합니다.
    """
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path(__file__).resolve().parent.parent
    data_dir = base / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_presets_dir() -> Path:
    presets_dir = get_app_dir() / "presets"
    presets_dir.mkdir(parents=True, exist_ok=True)
    return presets_dir


def get_db_path() -> Path:
    return get_app_dir() / "autotrader.db"


def get_settings_path() -> Path:
    return get_app_dir() / "settings.json"


def get_watchlist_path() -> Path:
    return get_app_dir() / "watchlist.json"


# --- Windows DPAPI 로컬 암호화 (외부 패키지 불필요, PC/사용자별 자동 암호화) ---
class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def encrypt_secret(plain_text: str) -> str:
    """민감한 키(API Secret 등)를 현재 Windows 사용자 계정 키로 암호화합니다."""
    if not plain_text:
        return ""
    if os.name != "nt":
        return "b64:" + base64.b64encode(plain_text.encode("utf-8")).decode("ascii")

    try:
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        raw = plain_text.encode("utf-8")
        buf = ctypes.create_string_buffer(raw, len(raw))
        in_blob = _DATA_BLOB(len(raw), buf)
        out_blob = _DATA_BLOB()

        if crypt32.CryptProtectData(
            ctypes.byref(in_blob),
            "KBAutoTraderSecret",
            None,
            None,
            None,
            0,
            ctypes.byref(out_blob),
        ):
            try:
                encrypted = ctypes.string_at(out_blob.pbData, out_blob.cbData)
                return "dpapi:" + base64.b64encode(encrypted).decode("ascii")
            finally:
                kernel32.LocalFree(out_blob.pbData)
    except Exception:
        pass
    return "b64:" + base64.b64encode(plain_text.encode("utf-8")).decode("ascii")


def decrypt_secret(cipher_text: str) -> str:
    """암호화된 비밀 문자열을 복호화합니다."""
    if not cipher_text:
        return ""
    if cipher_text.startswith("dpapi:") and os.name == "nt":
        try:
            crypt32 = ctypes.windll.crypt32
            kernel32 = ctypes.windll.kernel32
            raw = base64.b64decode(cipher_text[6:])
            buf = ctypes.create_string_buffer(raw, len(raw))
            in_blob = _DATA_BLOB(len(raw), buf)
            out_blob = _DATA_BLOB()

            if crypt32.CryptUnprotectData(
                ctypes.byref(in_blob),
                None,
                None,
                None,
                None,
                0,
                ctypes.byref(out_blob),
            ):
                try:
                    decrypted = ctypes.string_at(out_blob.pbData, out_blob.cbData)
                    return decrypted.decode("utf-8")
                finally:
                    kernel32.LocalFree(out_blob.pbData)
        except Exception:
            return ""
    if cipher_text.startswith("b64:"):
        try:
            return base64.b64decode(cipher_text[4:]).decode("utf-8")
        except Exception:
            return ""
    return cipher_text
