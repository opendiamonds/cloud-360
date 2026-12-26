"""
error_labels.py — 日誌用的錯誤類別

例外的文字與堆疊可能含有使用者的要求、圖或 AI 的回覆，所以日誌只記類別名稱。
"""

from __future__ import annotations

import sys


def current_error_label() -> str:
    """回傳目前正在處理的例外的類別名稱；只能在 `except` 區塊內呼叫。"""
    exc_type = sys.exc_info()[0]
    return exc_type.__name__ if exc_type else "unknown"
