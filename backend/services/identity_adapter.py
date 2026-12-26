"""身分轉接：瀏覽器不直連 Supabase。外部呼叫 5 秒逾時、不自動重試。"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import secrets
import time
from dataclasses import dataclass
from typing import Optional, Protocol
from urllib.parse import urlencode

import httpx

logger = logging.getLogger("cloud360.identity_adapter")

EXTERNAL_TIMEOUT_SEC = 5.0
STUB_TOTP_OK = "123456"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
OAUTH_STATE_TTL_SEC = 600
_INSECURE_DEV_SECRET = "cloud360_secret_key_change_me_in_production"
_GOOGLE_PKCE: dict[str, tuple[str, float]] = {}


class IdentityError(Exception):
    """外部身分呼叫失敗。"""


@dataclass
class IdentityUser:
    supabase_user_id: str
    email: str
    email_verified: bool = True


@dataclass
class TotpEnroll:
    secret: str
    otpauth_url: str
    qr_svg: str = ""


TOTP_ISSUER = "Cloud-360"


def cloud360_otpauth_url(email: str, secret: str) -> str:
    """驗證器顯示名稱固定為 Cloud-360，不沿用 Supabase Site URL 的 localhost。"""
    account = (email or "").strip() or "user"
    return f"otpauth://totp/{TOTP_ISSUER}:{account}?secret={secret}&issuer={TOTP_ISSUER}"


class IdentityAdapter(Protocol):
    def create_password_user(self, email: str, password: str) -> IdentityUser: ...

    def verify_password(self, email: str, password: str) -> IdentityUser: ...

    def google_authorize_url(self, redirect_to: str, state: str) -> str: ...

    def exchange_google(self, code: str, redirect_to: str, state: str = "") -> IdentityUser: ...

    def enroll_totp(self, supabase_user_id: str, email: str) -> TotpEnroll: ...

    def has_verified_totp(self, supabase_user_id: str) -> bool: ...

    def verify_totp(self, supabase_user_id: str, totp: str) -> bool: ...

    def update_password(self, supabase_user_id: str, password: str) -> None: ...

    def send_auth_email(self, email: str, purpose: str, link: str) -> None: ...

    def establish_mailbox_session(self, email: str, supabase_user_id: str) -> None: ...


class StubIdentityAdapter:
    """單元測試與 CI 的假轉接。TOTP 成功碼固定為 123456。"""

    def __init__(self) -> None:
        self.users: dict[str, dict] = {}
        self.totp_ok = True
        self.google_user: Optional[IdentityUser] = None
        self.fail_external = False
        self.verified_totp_users: set[str] = set()

    def _guard(self) -> None:
        if self.fail_external:
            raise IdentityError("stub identity unavailable")

    def create_password_user(self, email: str, password: str) -> IdentityUser:
        self._guard()
        uid = "stub-" + secrets.token_hex(8)
        self.users[email] = {"id": uid, "password": password}
        return IdentityUser(supabase_user_id=uid, email=email, email_verified=False)

    def verify_password(self, email: str, password: str) -> IdentityUser:
        self._guard()
        row = self.users.get(email)
        if not row or row["password"] != password:
            raise IdentityError("invalid credentials")
        return IdentityUser(supabase_user_id=row["id"], email=email, email_verified=True)

    def google_authorize_url(self, redirect_to: str, state: str) -> str:
        query = urlencode({"redirect_to": redirect_to, "state": state, "code": "stub-google"})
        return f"{redirect_to}?{query}"

    def exchange_google(self, code: str, redirect_to: str, state: str = "") -> IdentityUser:
        self._guard()
        if code in {"", "cancel", "cancelled"}:
            raise IdentityError("google cancelled")
        if self.google_user is not None:
            return self.google_user
        return IdentityUser(
            supabase_user_id="stub-google-" + code,
            email="google.user@example.test",
            email_verified=True,
        )

    def enroll_totp(self, supabase_user_id: str, email: str) -> TotpEnroll:
        self._guard()
        secret = "STUBSECRET" + supabase_user_id[-4:]
        return TotpEnroll(
            secret=secret,
            otpauth_url=cloud360_otpauth_url(email, secret),
            qr_svg="",
        )

    def has_verified_totp(self, supabase_user_id: str) -> bool:
        self._guard()
        return supabase_user_id in self.verified_totp_users

    def verify_totp(self, supabase_user_id: str, totp: str) -> bool:
        self._guard()
        if not self.totp_ok:
            return False
        return (totp or "").strip() == STUB_TOTP_OK

    def update_password(self, supabase_user_id: str, password: str) -> None:
        self._guard()
        for row in self.users.values():
            if row["id"] == supabase_user_id:
                row["password"] = password
                return

    def send_auth_email(self, email: str, purpose: str, link: str) -> None:
        self._guard()
        logger.info("stub identity mail purpose=%s", purpose)

    def establish_mailbox_session(self, email: str, supabase_user_id: str) -> None:
        self._guard()


class HttpIdentityAdapter:
    """對 Supabase Auth 的 HTTP 轉接。逾時 5 秒，不自動重試。"""

    def __init__(self, base_url: str, service_key: str, anon_key: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.service_key = service_key
        self.anon_key = anon_key or service_key
        self._sessions: dict[str, dict] = {}

    def _headers(self, service: bool = False, bearer: Optional[str] = None) -> dict:
        key = self.service_key if service else self.anon_key
        token = bearer or key
        return {
            "apikey": key,
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    def _request(
        self,
        method: str,
        path: str,
        *,
        service: bool = False,
        bearer: Optional[str] = None,
        json=None,
        params=None,
        allow_404: bool = False,
    ):
        url = f"{self.base_url}{path}"
        try:
            with httpx.Client(timeout=EXTERNAL_TIMEOUT_SEC) as client:
                res = client.request(
                    method,
                    url,
                    headers=self._headers(service=service, bearer=bearer),
                    json=json,
                    params=params,
                )
        except httpx.HTTPError as exc:
            raise IdentityError("identity service timeout or network error") from exc
        if res.status_code == 404 and allow_404:
            return {}
        if res.status_code >= 400:
            raise IdentityError(f"identity service status {res.status_code}")
        if not res.content:
            return {}
        try:
            return res.json()
        except ValueError:
            return {}

    def create_password_user(self, email: str, password: str) -> IdentityUser:
        data = self._request(
            "POST",
            "/auth/v1/admin/users",
            service=True,
            json={"email": email, "password": password, "email_confirm": False},
        )
        uid = str(data.get("id") or data.get("user", {}).get("id") or "")
        if not uid:
            raise IdentityError("identity service did not return user id")
        return IdentityUser(supabase_user_id=uid, email=email, email_verified=False)

    def verify_password(self, email: str, password: str) -> IdentityUser:
        data = self._request(
            "POST",
            "/auth/v1/token",
            params={"grant_type": "password"},
            json={"email": email, "password": password},
        )
        user = data.get("user") or {}
        uid = str(user.get("id") or "")
        if not uid:
            raise IdentityError("invalid credentials")
        self._remember_session(
            uid,
            str(data.get("access_token") or ""),
            str(data.get("refresh_token") or ""),
        )
        return IdentityUser(supabase_user_id=uid, email=email, email_verified=True)

    def google_authorize_url(self, redirect_to: str, state: str) -> str:
        verifier = secrets.token_urlsafe(64)
        _remember_pkce(state, verifier)
        challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
        callback = redirect_to
        if "state=" not in callback:
            sep = "&" if "?" in callback else "?"
            callback = f"{callback}{sep}{urlencode({'state': state})}"
        query = {
            "provider": "google",
            "redirect_to": callback,
            "scopes": "openid email profile",
            "code_challenge": challenge,
            "code_challenge_method": "s256",
        }
        if self.anon_key:
            query["apikey"] = self.anon_key
        return f"{self.base_url}/auth/v1/authorize?{urlencode(query)}"

    def exchange_google(self, code: str, redirect_to: str, state: str = "") -> IdentityUser:
        verifier = _pop_pkce(state)
        data = self._request(
            "POST",
            "/auth/v1/token",
            params={"grant_type": "pkce"},
            json={"auth_code": code, "code_verifier": verifier},
        )
        user = data.get("user") or {}
        email = (user.get("email") or "").strip().lower()
        uid = str(user.get("id") or "")
        if not uid or not email:
            raise IdentityError("google identity incomplete")
        self._remember_session(
            uid,
            str(data.get("access_token") or ""),
            str(data.get("refresh_token") or ""),
        )
        return IdentityUser(supabase_user_id=uid, email=email, email_verified=True)

    def _remember_session(
        self,
        supabase_user_id: str,
        access_token: str,
        refresh_token: str = "",
    ) -> None:
        if not supabase_user_id or not access_token:
            return
        current = self._sessions.get(supabase_user_id) or {}
        current["access_token"] = access_token
        if refresh_token:
            current["refresh_token"] = refresh_token
        self._sessions[supabase_user_id] = current

    def snapshot_session(self, supabase_user_id: str) -> dict:
        row = self._sessions.get(supabase_user_id) or {}
        snap = {}
        if row.get("access_token"):
            snap["access_token"] = str(row["access_token"])
        if row.get("refresh_token"):
            snap["refresh_token"] = str(row["refresh_token"])
        return snap

    def restore_session(self, supabase_user_id: str, snapshot: dict) -> None:
        access = str((snapshot or {}).get("access_token") or "")
        refresh = str((snapshot or {}).get("refresh_token") or "")
        if access:
            self._remember_session(supabase_user_id, access, refresh)

    def requires_user_session(self) -> bool:
        return True

    def has_user_session(self, supabase_user_id: str) -> bool:
        return bool(str((self._sessions.get(supabase_user_id) or {}).get("access_token") or ""))

    def _user_token(self, supabase_user_id: str) -> str:
        token = str((self._sessions.get(supabase_user_id) or {}).get("access_token") or "")
        if not token:
            raise IdentityError("identity session missing")
        return token

    def _factor_rows(self, supabase_user_id: str) -> list:
        data = self._request(
            "GET",
            f"/auth/v1/admin/users/{supabase_user_id}/factors",
            service=True,
        )
        if isinstance(data, list):
            return data
        rows = data.get("factors") or data.get("totp") or []
        return rows if isinstance(rows, list) else []

    def has_verified_totp(self, supabase_user_id: str) -> bool:
        for row in self._factor_rows(supabase_user_id):
            if str(row.get("factor_type") or row.get("type") or "") == "totp" and str(
                row.get("status") or ""
            ) == "verified":
                return True
        return False

    def _drop_unverified_totp(self, supabase_user_id: str) -> None:
        token = self._user_token(supabase_user_id)
        for row in self._factor_rows(supabase_user_id):
            factor_type = str(row.get("factor_type") or row.get("type") or "")
            status = str(row.get("status") or "")
            factor_id = str(row.get("id") or "")
            if factor_type == "totp" and status == "unverified" and factor_id:
                self._request(
                    "DELETE",
                    f"/auth/v1/factors/{factor_id}",
                    bearer=token,
                    allow_404=True,
                )
        current = self._sessions.get(supabase_user_id) or {}
        current.pop("factor_id", None)
        self._sessions[supabase_user_id] = current

    def _verified_totp_factor_id(self, supabase_user_id: str) -> str:
        cached = str((self._sessions.get(supabase_user_id) or {}).get("factor_id") or "")
        if cached:
            return cached
        for row in self._factor_rows(supabase_user_id):
            if str(row.get("factor_type") or row.get("type") or "") == "totp" and str(
                row.get("status") or ""
            ) in {"verified", "unverified"}:
                factor_id = str(row.get("id") or "")
                if factor_id:
                    current = self._sessions.get(supabase_user_id) or {}
                    current["factor_id"] = factor_id
                    self._sessions[supabase_user_id] = current
                    return factor_id
        raise IdentityError("totp factor missing")

    def enroll_totp(self, supabase_user_id: str, email: str) -> TotpEnroll:
        self._drop_unverified_totp(supabase_user_id)
        data = self._request(
            "POST",
            "/auth/v1/factors",
            bearer=self._user_token(supabase_user_id),
            json={"factor_type": "totp", "friendly_name": "Cloud-360"},
        )
        totp = data.get("totp") or {}
        secret = str(totp.get("secret") or "")
        factor_id = str(data.get("id") or "")
        if not secret or not factor_id:
            raise IdentityError("totp enroll incomplete")
        current = self._sessions.get(supabase_user_id) or {}
        current["factor_id"] = factor_id
        self._sessions[supabase_user_id] = current
        # Supabase 會把 Site URL（目前是 localhost）寫進 otpauth 與 QR。
        # 驗證器標籤改由本系統重寫；密鑰仍用 Supabase 核發的那一把。
        return TotpEnroll(
            secret=secret,
            otpauth_url=cloud360_otpauth_url(email, secret),
            qr_svg="",
        )

    def verify_totp(self, supabase_user_id: str, totp: str) -> bool:
        # TOTP 時窗由外部身分服務設為前後各 1 步；本系統只看成功或失敗。
        code = "".join(ch for ch in (totp or "") if ch.isdigit())
        try:
            factor_id = self._verified_totp_factor_id(supabase_user_id)
            token = self._user_token(supabase_user_id)
            challenge = self._request(
                "POST",
                f"/auth/v1/factors/{factor_id}/challenge",
                bearer=token,
                json={},
            )
            challenge_id = str(challenge.get("id") or "")
            if not challenge_id:
                return False
            self._request(
                "POST",
                f"/auth/v1/factors/{factor_id}/verify",
                bearer=token,
                json={"challenge_id": challenge_id, "code": code},
            )
            return True
        except IdentityError as exc:
            if "identity session missing" in str(exc):
                raise
            logger.warning("totp verify failed: %s", exc)
            return False

    def update_password(self, supabase_user_id: str, password: str) -> None:
        self._request(
            "PUT",
            f"/auth/v1/admin/users/{supabase_user_id}",
            service=True,
            json={"password": password},
        )

    def send_auth_email(self, email: str, purpose: str, link: str) -> None:
        path = "/auth/v1/recover" if purpose == "reset_password" else "/auth/v1/magiclink"
        # GoTrue 只讀 query 的 redirect_to；寫在 JSON body 會被忽略並退回 Site URL。
        self._request(
            "POST",
            path,
            service=True,
            json={"email": email},
            params={"redirect_to": link},
        )

    def establish_mailbox_session(self, email: str, supabase_user_id: str) -> None:
        """信箱驗證通過後建立使用者權杖。未確認信箱時 Supabase 不接受密碼登入。"""
        self._request(
            "PUT",
            f"/auth/v1/admin/users/{supabase_user_id}",
            service=True,
            json={"email_confirm": True},
        )
        data = self._request(
            "POST",
            "/auth/v1/admin/generate_link",
            service=True,
            json={"type": "magiclink", "email": email},
        )
        props = data.get("properties") if isinstance(data.get("properties"), dict) else {}
        hashed = str(data.get("hashed_token") or props.get("hashed_token") or "")
        if not hashed:
            raise IdentityError("mailbox session incomplete")
        verified = self._request(
            "POST",
            "/auth/v1/verify",
            json={"type": "magiclink", "token_hash": hashed},
        )
        access = str(verified.get("access_token") or "")
        refresh = str(verified.get("refresh_token") or "")
        uid = str((verified.get("user") or {}).get("id") or supabase_user_id)
        if not access:
            raise IdentityError("mailbox session incomplete")
        self._remember_session(uid, access, refresh)


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _oauth_state_secret() -> bytes:
    secret = os.environ.get("JWT_SECRET", "").strip()
    if secret:
        return secret.encode("utf-8")
    app_env = os.environ.get("APP_ENV", "local").strip().lower()
    if app_env in {"local", "test", "ci"}:
        return _INSECURE_DEV_SECRET.encode("utf-8")
    raise IdentityError("oauth state secret missing")


def issue_google_oauth_state() -> str:
    nonce = secrets.token_urlsafe(18)
    exp = str(int(time.time()) + OAUTH_STATE_TTL_SEC)
    payload = f"{nonce}.{exp}"
    sig = hmac.new(_oauth_state_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_google_oauth_state(state: Optional[str]) -> bool:
    raw = (state or "").strip()
    parts = raw.split(".")
    if len(parts) != 3:
        return False
    nonce, exp, sig = parts
    if not nonce or not exp or not sig:
        return False
    try:
        if int(exp) < int(time.time()):
            return False
    except ValueError:
        return False
    payload = f"{nonce}.{exp}"
    expected = hmac.new(_oauth_state_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


def _remember_pkce(state: str, verifier: str) -> None:
    now = time.time()
    expired = [key for key, item in _GOOGLE_PKCE.items() if item[1] < now]
    for key in expired:
        _GOOGLE_PKCE.pop(key, None)
    _GOOGLE_PKCE[state] = (verifier, now + OAUTH_STATE_TTL_SEC)


def _pop_pkce(state: str) -> str:
    item = _GOOGLE_PKCE.pop(state, None)
    if item is None or item[1] < time.time():
        raise IdentityError("google pkce missing")
    return item[0]


class GoogleOAuthAdapter:
    """本機真實 Google 登入：瀏覽器導向 accounts.google.com。其餘身分步驟沿用內層轉接。"""

    def __init__(self, inner: IdentityAdapter, client_id: str, client_secret: str) -> None:
        self.inner = inner
        self.client_id = client_id
        self.client_secret = client_secret

    def create_password_user(self, email: str, password: str) -> IdentityUser:
        return self.inner.create_password_user(email, password)

    def verify_password(self, email: str, password: str) -> IdentityUser:
        return self.inner.verify_password(email, password)

    def google_authorize_url(self, redirect_to: str, state: str) -> str:
        verifier = secrets.token_urlsafe(64)
        _remember_pkce(state, verifier)
        challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
        query = urlencode(
            {
                "client_id": self.client_id,
                "redirect_uri": redirect_to,
                "response_type": "code",
                "scope": "openid email profile",
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "access_type": "online",
                "prompt": "select_account",
            }
        )
        return f"{GOOGLE_AUTH_URL}?{query}"

    def exchange_google(self, code: str, redirect_to: str, state: str = "") -> IdentityUser:
        if code in {"", "cancel", "cancelled"}:
            raise IdentityError("google cancelled")
        verifier = _pop_pkce(state)
        try:
            with httpx.Client(timeout=EXTERNAL_TIMEOUT_SEC) as client:
                token_res = client.post(
                    GOOGLE_TOKEN_URL,
                    data={
                        "client_id": self.client_id,
                        "client_secret": self.client_secret,
                        "code": code,
                        "code_verifier": verifier,
                        "grant_type": "authorization_code",
                        "redirect_uri": redirect_to,
                    },
                )
                if token_res.status_code >= 400:
                    raise IdentityError("google token exchange failed")
                token_data = token_res.json()
                access = str(token_data.get("access_token") or "")
                if not access:
                    raise IdentityError("google token missing")
                info_res = client.get(
                    GOOGLE_USERINFO_URL,
                    headers={"Authorization": f"Bearer {access}"},
                )
        except httpx.HTTPError as exc:
            raise IdentityError("identity service timeout or network error") from exc
        if info_res.status_code >= 400:
            raise IdentityError("google userinfo failed")
        try:
            info = info_res.json()
        except ValueError as exc:
            raise IdentityError("google userinfo incomplete") from exc
        email = str(info.get("email") or "").strip().lower()
        sub = str(info.get("sub") or "")
        verified = info.get("email_verified") in {True, "true", "True", 1, "1"}
        if not sub or not email or not verified:
            raise IdentityError("google identity incomplete")
        return IdentityUser(
            supabase_user_id="google:" + sub,
            email=email,
            email_verified=True,
        )

    def enroll_totp(self, supabase_user_id: str, email: str) -> TotpEnroll:
        return self.inner.enroll_totp(supabase_user_id, email)

    def has_verified_totp(self, supabase_user_id: str) -> bool:
        checker = getattr(self.inner, "has_verified_totp", None)
        if callable(checker):
            return bool(checker(supabase_user_id))
        return False

    def verify_totp(self, supabase_user_id: str, totp: str) -> bool:
        return self.inner.verify_totp(supabase_user_id, totp)

    def update_password(self, supabase_user_id: str, password: str) -> None:
        self.inner.update_password(supabase_user_id, password)

    def send_auth_email(self, email: str, purpose: str, link: str) -> None:
        self.inner.send_auth_email(email, purpose, link)

    def establish_mailbox_session(self, email: str, supabase_user_id: str) -> None:
        establish = getattr(self.inner, "establish_mailbox_session", None)
        if callable(establish):
            establish(email, supabase_user_id)


_ADAPTER: Optional[IdentityAdapter] = None
_STUB = StubIdentityAdapter()


def _google_oauth_configured() -> bool:
    return bool(
        os.environ.get("GOOGLE_CLIENT_ID", "").strip()
        and os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
    )


def _stub_enabled() -> bool:
    if os.environ.get("AUTH_IDENTITY_STUB", "").strip().lower() in {"1", "true", "yes", "on"}:
        return True
    app_env = os.environ.get("APP_ENV", "local").strip().lower()
    if app_env in {"test", "ci"}:
        return not os.environ.get("SUPABASE_URL", "").strip()
    if app_env == "local":
        if os.environ.get("SUPABASE_URL", "").strip() or _google_oauth_configured():
            return False
        return True
    return False


def get_identity_adapter() -> IdentityAdapter:
    global _ADAPTER
    if _ADAPTER is not None:
        return _ADAPTER
    if _stub_enabled():
        return _STUB
    url = os.environ.get("SUPABASE_URL", "").strip()
    if url:
        service = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
        anon = os.environ.get("SUPABASE_ANON_KEY", "").strip()
        _ADAPTER = HttpIdentityAdapter(url, service, anon)
        return _ADAPTER
    if _google_oauth_configured():
        _ADAPTER = GoogleOAuthAdapter(
            _STUB,
            os.environ.get("GOOGLE_CLIENT_ID", "").strip(),
            os.environ.get("GOOGLE_CLIENT_SECRET", "").strip(),
        )
        return _ADAPTER
    return _STUB


def set_identity_adapter(adapter: Optional[IdentityAdapter]) -> None:
    global _ADAPTER
    _ADAPTER = adapter


def stub_identity_adapter() -> StubIdentityAdapter:
    return _STUB


def reset_stub_identity() -> StubIdentityAdapter:
    global _STUB, _ADAPTER
    _STUB = StubIdentityAdapter()
    _ADAPTER = None
    _GOOGLE_PKCE.clear()
    return _STUB


REQUIRED_AUTH_ENV = (
    "SUPABASE_URL",
    "SUPABASE_SERVICE_ROLE_KEY",
)


def configure_auth_env() -> None:
    """非 local 缺必要鍵時啟動失敗並指出鍵名。"""
    app_env = os.environ.get("APP_ENV", "local").strip().lower()
    if app_env in {"local", "test", "ci"}:
        return
    missing = [key for key in REQUIRED_AUTH_ENV if not os.environ.get(key, "").strip()]
    if missing:
        raise RuntimeError("missing required auth env: " + ", ".join(missing))
    if not os.environ.get("AUTH_CALLBACK_ORIGIN", "").strip():
        raise RuntimeError("missing required auth env: AUTH_CALLBACK_ORIGIN")
