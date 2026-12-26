"""寄信埠。CI 與單元測試 stub；真實寄信只走 staging／本機開發收件。"""

from __future__ import annotations

import logging
import os
from typing import Optional, Protocol

logger = logging.getLogger("cloud360.mail_port")


class MailPort(Protocol):
    def send_verify_email(self, email: str, link: str) -> None: ...

    def send_reset_email(self, email: str, link: str) -> None: ...


class MailSendError(Exception):
    """寄信失敗。呼叫端不得假裝已寄出。"""


class StubMailPort:
    """記錄寄出與失敗，不對外連線。"""

    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.fail_next = False

    def send_verify_email(self, email: str, link: str) -> None:
        self._send("verify_email", email, link)

    def send_reset_email(self, email: str, link: str) -> None:
        self._send("reset_password", email, link)

    def _send(self, purpose: str, email: str, link: str) -> None:
        if self.fail_next:
            self.fail_next = False
            raise MailSendError("stub mail failure")
        self.sent.append({"purpose": purpose, "email": email, "link": link})
        logger.info("stub mail purpose=%s mailbox=%s", purpose, _mask_email(email))


class HttpMailPort:
    """經託管身分服務寄流程信。5 秒逾時、不自動重試。"""

    def __init__(self, identity) -> None:
        self._identity = identity

    def send_verify_email(self, email: str, link: str) -> None:
        self._identity.send_auth_email(email, "verify_email", link)

    def send_reset_email(self, email: str, link: str) -> None:
        self._identity.send_auth_email(email, "reset_password", link)


_MAIL: Optional[MailPort] = None
_STUB = StubMailPort()


def _mask_email(email: str) -> str:
    if not email or "@" not in email:
        return "***"
    local, _, domain = email.partition("@")
    keep = local[:1] if local else "*"
    return f"{keep}***@{domain}"


def _stub_enabled() -> bool:
    if os.environ.get("AUTH_MAIL_STUB", "").strip().lower() in {"1", "true", "yes", "on"}:
        return True
    app_env = os.environ.get("APP_ENV", "local").strip().lower()
    return app_env in {"local", "test", "ci"} and not os.environ.get("SUPABASE_URL", "").strip()


def get_mail_port() -> MailPort:
    global _MAIL
    if _MAIL is not None:
        return _MAIL
    if _stub_enabled():
        return _STUB
    from services.identity_adapter import get_identity_adapter

    return HttpMailPort(get_identity_adapter())


def set_mail_port(port: Optional[MailPort]) -> None:
    global _MAIL
    _MAIL = port


def stub_mail_port() -> StubMailPort:
    return _STUB


def reset_stub_mail() -> StubMailPort:
    global _STUB, _MAIL
    _STUB = StubMailPort()
    _MAIL = None
    return _STUB
