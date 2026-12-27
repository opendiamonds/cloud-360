"""IdentityAndSession：註冊、登入、挑戰、恢復碼與完整 JWT。"""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from models import (
    AttemptWindow,
    AuthAuditEvent,
    AuthChallenge,
    AuthSetting,
    EmailLink,
    PendingSignup,
    RecoveryCode,
    RoleAuthorizationRequest,
    User,
)
from services.auth import create_access_token, get_password_hash, verify_password
from services.identity_adapter import IdentityError, cloud360_otpauth_url, get_identity_adapter
from services.mail_port import MailSendError, get_mail_port

logger = logging.getLogger("cloud360.identity_session")

CHALLENGE_TTL = timedelta(minutes=5)
VERIFY_TTL = timedelta(hours=24)
RESET_TTL = timedelta(hours=1)
LOGIN_WINDOW = timedelta(minutes=15)
MAIL_WINDOW = timedelta(hours=1)
LOGIN_LIMIT = 5
MFA_LIMIT = 5
MAIL_LIMIT = 3
RECOVERY_COUNT = 10

PERSONA_USERNAMES = {
    "catherine",
    "jack",
    "alex",
    "ben",
    "david",
    "elena",
    "fiona",
    "george",
    "hannah",
    "ian",
    "karen",
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_aware(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def normalize_email(raw: str) -> str:
    return (raw or "").strip().lower()


def mask_email(email: str) -> str:
    if not email or "@" not in email:
        return "***"
    local, _, domain = email.partition("@")
    keep = local[:1] if local else "*"
    return f"{keep}***@{domain}"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def client_ip(request: Optional[Request]) -> str:
    if request is None:
        return "unknown"
    forwarded = request.headers.get("x-forwarded-for") or request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    real_ip = request.headers.get("x-real-ip") or request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip.strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def audit(db: Session, action: str, *, user_id: Optional[int] = None, detail: str = "") -> None:
    db.add(AuthAuditEvent(action=action, actor_user_id=user_id, detail=detail[:256] if detail else None))
    logger.info("auth_audit action=%s user_id=%s detail=%s", action, user_id, detail)


def _env_localish() -> bool:
    import os

    return os.environ.get("APP_ENV", "local").strip().lower() in {"local", "test", "ci"}


def _truthy(name: str) -> bool:
    import os

    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def mfa_exempt(user: User) -> bool:
    """bootstrap admin 任何環境都維持帳號密碼單因子。demo persona 只在本機豁免。"""
    import os

    username = (user.username or "").lower()
    if username == "admin":
        return True
    app_env = os.environ.get("APP_ENV", "local").strip().lower()
    if app_env not in {"local", "test", "ci"}:
        return False
    from database import _allow_insecure_default_personas

    if username in PERSONA_USERNAMES:
        return _allow_insecure_default_personas()
    return False


def require_min_iat(db: Session) -> int:
    row = db.query(AuthSetting).filter(AuthSetting.id == 1).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="身分驗證失敗，憑證無效或已過期",
        )
    return int(row.min_acceptable_iat)


def session_payload(user: User) -> dict:
    token = create_access_token(data={"sub": user.username})
    return {
        "next": "session",
        "access_token": token,
        "token_type": "bearer",
        "username": user.username,
        "role": user.role,
        "authorization_status": user.authorization_status or "approved",
    }


def incomplete_payload(next_step: str, challenge_id: Optional[str] = None, **extra) -> dict:
    body = {"next": next_step}
    if challenge_id:
        body["challenge_id"] = challenge_id
    body.update(extra)
    return body


def _window(db: Session, kind: str, subject: str, limit: int, span: timedelta) -> None:
    now = utcnow()
    row = (
        db.query(AttemptWindow)
        .filter(AttemptWindow.kind == kind, AttemptWindow.subject_key == subject)
        .first()
    )
    if row is None:
        db.add(AttemptWindow(kind=kind, subject_key=subject, count=0, window_started_at=now))
        db.flush()
        return
    started = as_aware(row.window_started_at) or now
    if now - started >= span:
        row.count = 0
        row.window_started_at = now
        db.flush()
        return
    if row.count >= limit:
        raise HTTPException(status_code=429, detail="請稍後再試")


def _bump(db: Session, kind: str, subject: str, span: timedelta) -> None:
    now = utcnow()
    row = (
        db.query(AttemptWindow)
        .filter(AttemptWindow.kind == kind, AttemptWindow.subject_key == subject)
        .first()
    )
    if row is None:
        db.add(AttemptWindow(kind=kind, subject_key=subject, count=1, window_started_at=now))
        return
    started = as_aware(row.window_started_at) or now
    if now - started >= span:
        row.count = 1
        row.window_started_at = now
    else:
        row.count = int(row.count or 0) + 1


def _purge_expired_pending(db: Session) -> None:
    now = utcnow()
    rows = db.query(PendingSignup).all()
    for row in rows:
        expires = as_aware(row.expires_at)
        if expires is None or expires <= now:
            db.query(EmailLink).filter(EmailLink.pending_signup_id == row.id).delete(
                synchronize_session=False
            )
            db.delete(row)
    db.flush()


def email_taken(db: Session, email: str, *, ignore_pending_id: Optional[int] = None) -> bool:
    user = db.query(User).filter(User.email == email).first()
    if user:
        return True
    q = db.query(PendingSignup).filter(PendingSignup.email == email)
    pending = q.first()
    if pending and pending.id != ignore_pending_id:
        expires = as_aware(pending.expires_at)
        if expires and expires > utcnow():
            return True
    return False


def username_taken(db: Session, username: str) -> bool:
    if db.query(User).filter(User.username == username).first():
        return True
    pending = db.query(PendingSignup).filter(PendingSignup.username == username).first()
    if pending:
        expires = as_aware(pending.expires_at)
        if expires and expires > utcnow():
            return True
    return False


def validate_username(username: str) -> str:
    value = (username or "").strip().lower()
    if len(value) < 3 or len(value) > 20:
        raise HTTPException(status_code=400, detail="帳號長度必須在 3 到 20 個字元之間")
    if not re.match("^[a-zA-Z0-9_]+$", value):
        raise HTTPException(status_code=400, detail="帳號只能包含英文、數字與底線")
    return value


def validate_password(password: str) -> None:
    if len(password or "") < 6 or len(password or "") > 30:
        raise HTTPException(status_code=400, detail="密碼長度必須在 6 到 30 個字元之間")


def _clear_identity_tokens(challenge: AuthChallenge) -> None:
    challenge.identity_access_token = None
    challenge.identity_refresh_token = None


def _mfa_already_bound(user: User) -> bool:
    """本庫尚未標記 MFA 時，仍承認身分服務上已驗證的 TOTP。本機與 staging 共用同一個 Supabase 專案。"""
    if user.mfa_enabled:
        return True
    uid = (user.supabase_user_id or "").strip()
    if not uid:
        return False
    adapter = get_identity_adapter()
    checker = getattr(adapter, "has_verified_totp", None)
    if not callable(checker):
        return False
    try:
        return bool(checker(uid))
    except IdentityError as exc:
        logger.warning("list totp factors failed: %s", exc)
        raise HTTPException(status_code=503, detail="身分服務暫時無法使用")


def _identity_uid(user: Optional[User], challenge: Optional[AuthChallenge] = None) -> str:
    if user is not None and user.supabase_user_id:
        return user.supabase_user_id
    if challenge is not None and challenge.google_subject:
        return challenge.google_subject
    if user is not None:
        return str(user.id)
    return ""


def _snapshot_identity_session(uid: str) -> dict:
    if not uid:
        return {}
    adapter = get_identity_adapter()
    snap = getattr(adapter, "snapshot_session", None)
    if not callable(snap):
        return {}
    data = snap(uid) or {}
    return data if isinstance(data, dict) else {}


def _attach_identity_session(challenge: AuthChallenge, uid: str) -> None:
    snap = _snapshot_identity_session(uid)
    access = str(snap.get("access_token") or "")
    if not access:
        return
    challenge.identity_access_token = access
    refresh = str(snap.get("refresh_token") or "")
    challenge.identity_refresh_token = refresh or None


def _restore_identity_session(challenge: AuthChallenge, uid: str) -> None:
    adapter = get_identity_adapter()
    restore = getattr(adapter, "restore_session", None)
    if callable(restore):
        restore(
            uid,
            {
                "access_token": challenge.identity_access_token or "",
                "refresh_token": challenge.identity_refresh_token or "",
            },
        )
    needs = getattr(adapter, "requires_user_session", None)
    if not (callable(needs) and needs()):
        return
    has_session = getattr(adapter, "has_user_session", None)
    if callable(has_session) and has_session(uid):
        return
    raise HTTPException(status_code=503, detail="登入狀態已失效，請重新登入")


def _normalize_totp(totp: str) -> str:
    return "".join(ch for ch in (totp or "") if ch.isdigit())


def _supersede_challenges(db: Session, user_id: int) -> None:
    rows = (
        db.query(AuthChallenge)
        .filter(AuthChallenge.user_id == user_id, AuthChallenge.status == "open")
        .all()
    )
    for row in rows:
        row.status = "superseded"
        _clear_identity_tokens(row)


def open_challenge(
    db: Session,
    *,
    user: Optional[User],
    purpose: str,
    first_factor: str,
    pending: Optional[PendingSignup] = None,
    google_email: Optional[str] = None,
    google_subject: Optional[str] = None,
) -> AuthChallenge:
    if user is not None:
        _supersede_challenges(db, user.id)
    challenge = AuthChallenge(
        id=secrets.token_urlsafe(24),
        user_id=user.id if user is not None else None,
        pending_signup_id=pending.id if pending is not None else None,
        purpose=purpose,
        first_factor=first_factor,
        status="open",
        expires_at=utcnow() + CHALLENGE_TTL,
        failed_attempts=0,
        google_email=google_email,
        google_subject=google_subject,
    )
    db.add(challenge)
    db.flush()
    uid = ""
    if user is not None:
        uid = user.supabase_user_id or ""
    uid = uid or (google_subject or "")
    _attach_identity_session(challenge, uid)
    return challenge


def load_open_challenge(db: Session, challenge_id: str) -> AuthChallenge:
    row = db.query(AuthChallenge).filter(AuthChallenge.id == challenge_id).first()
    if row is None:
        raise HTTPException(status_code=410, detail="請重新登入")
    expires = as_aware(row.expires_at)
    if row.status != "open" or expires is None or expires <= utcnow():
        if row.status == "open":
            row.status = "expired"
            _clear_identity_tokens(row)
            db.commit()
        raise HTTPException(status_code=410, detail="請重新登入")
    return row


def _callback_origin() -> str:
    import os

    return os.environ.get("AUTH_CALLBACK_ORIGIN", "").strip() or "http://localhost:5173"


def _issue_email_link(
    db: Session,
    *,
    purpose: str,
    email: str,
    user_id: Optional[int] = None,
    pending_id: Optional[int] = None,
    ttl: timedelta,
) -> str:
    raw = secrets.token_urlsafe(32)
    db.add(
        EmailLink(
            purpose=purpose,
            email=email,
            token_hash=hash_token(raw),
            expires_at=utcnow() + ttl,
            user_id=user_id,
            pending_signup_id=pending_id,
        )
    )
    db.flush()
    return raw


def register_password(
    db: Session,
    *,
    username: str,
    email: str,
    password: str,
    requested_role: str,
    request: Optional[Request] = None,
) -> dict:
    from services.rbac import is_canonical_role, normalize_role

    username = validate_username(username)
    email_n = normalize_email(email)
    if not email_n or "@" not in email_n:
        raise HTTPException(status_code=400, detail="請輸入有效的信箱")
    validate_password(password)
    role = normalize_role((requested_role or "").strip())
    if not is_canonical_role(role):
        raise HTTPException(status_code=400, detail="請選擇有效的申請角色")
    _purge_expired_pending(db)
    if username_taken(db, username):
        raise HTTPException(status_code=400, detail="該帳號已被註冊使用")
    if email_taken(db, email_n):
        raise HTTPException(status_code=409, detail="信箱已被使用")

    mail_key = f"{email_n}:verify_email"
    _window(db, "mail", mail_key, MAIL_LIMIT, MAIL_WINDOW)

    adapter = get_identity_adapter()
    try:
        ident = adapter.create_password_user(email_n, password)
    except IdentityError:
        raise HTTPException(status_code=503, detail="身分服務暫時無法使用")

    pending = PendingSignup(
        username=username,
        email=email_n,
        requested_role=role,
        supabase_user_id=ident.supabase_user_id,
        password_hash=get_password_hash(password),
        expires_at=utcnow() + VERIFY_TTL,
    )
    db.add(pending)
    db.flush()
    raw = _issue_email_link(
        db, purpose="verify_email", email=email_n, pending_id=pending.id, ttl=VERIFY_TTL
    )
    origin = _callback_origin().rstrip("/")
    link = f"{origin}/login?verify={raw}"
    try:
        get_mail_port().send_verify_email(email_n, link)
    except (MailSendError, IdentityError):
        db.rollback()
        raise HTTPException(status_code=503, detail="驗證信寄出失敗，請再試一次")
    _bump(db, "mail", mail_key, MAIL_WINDOW)
    audit(db, "signup_requested", detail=f"mailbox={mask_email(email_n)}")
    db.commit()
    extra = {}
    import os

    if os.environ.get("APP_ENV", "local").strip().lower() in {"test", "ci"}:
        extra["verify_token"] = raw
    return incomplete_payload("verify_email", **extra)


def _establish_mailbox_session(user: User) -> None:
    adapter = get_identity_adapter()
    establish = getattr(adapter, "establish_mailbox_session", None)
    if not callable(establish):
        return
    email = (user.email or "").strip()
    uid = (user.supabase_user_id or "").strip()
    if not email or not uid:
        raise HTTPException(status_code=503, detail="身分服務暫時無法使用")
    try:
        establish(email, uid)
    except IdentityError:
        raise HTTPException(status_code=503, detail="身分服務暫時無法使用")


def _verify_challenge_payload(db: Session, user: User) -> dict:
    _establish_mailbox_session(user)
    purpose = "mfa" if _mfa_already_bound(user) else "enroll"
    challenge = open_challenge(db, user=user, purpose=purpose, first_factor="password")
    db.commit()
    return incomplete_payload("challenge" if purpose == "mfa" else "enroll", challenge.id)


def _resume_consumed_verify_link(db: Session, row: EmailLink) -> dict:
    """同一封驗證信被重送時，若帳號已驗證且尚未啟用 MFA，回到綁定而不是誤報過期。"""
    user = None
    if row.user_id:
        user = db.query(User).filter(User.id == row.user_id).first()
    if user is None:
        user = db.query(User).filter(User.email == row.email).first()
    if user is None or not user.email_verified:
        raise HTTPException(status_code=400, detail="連結無效或過期")
    if user.mfa_enabled:
        raise HTTPException(status_code=400, detail="信箱已驗證，請直接登入")
    return _verify_challenge_payload(db, user)


def verify_email_token(db: Session, token: str) -> dict:
    if not token:
        raise HTTPException(status_code=400, detail="連結無效或過期")
    row = db.query(EmailLink).filter(EmailLink.token_hash == hash_token(token)).first()
    if row is None or row.purpose != "verify_email":
        raise HTTPException(status_code=400, detail="連結無效或過期")
    expires = as_aware(row.expires_at)
    if expires is None or expires <= utcnow():
        raise HTTPException(status_code=400, detail="連結無效或過期")
    if row.consumed_at is not None:
        return _resume_consumed_verify_link(db, row)

    user = None
    if row.pending_signup_id:
        pending = db.query(PendingSignup).filter(PendingSignup.id == row.pending_signup_id).first()
        if pending is None:
            raise HTTPException(status_code=400, detail="連結無效或過期")
        pending_exp = as_aware(pending.expires_at)
        if pending_exp is None or pending_exp <= utcnow():
            raise HTTPException(status_code=400, detail="連結無效或過期")
        user = User(
            username=pending.username,
            password_hash=None,
            email=pending.email,
            supabase_user_id=pending.supabase_user_id,
            email_verified=True,
            mfa_enabled=False,
            role=None,
            is_active=True,
            authorization_status="pending",
        )
        db.add(user)
        db.flush()
        db.add(
            RoleAuthorizationRequest(
                user_id=user.id,
                requested_role=pending.requested_role,
                status="pending",
            )
        )
        # 先拆掉 pending 外鍵，避免 ON DELETE CASCADE 把已消耗的驗證連結一起刪掉。
        row.user_id = user.id
        row.pending_signup_id = None
        db.flush()
        db.delete(pending)
    elif row.user_id:
        user = db.query(User).filter(User.id == row.user_id).first()
        if user is None:
            raise HTTPException(status_code=400, detail="連結無效或過期")
        user.email = row.email
        user.email_verified = True
        user.password_hash = None
        audit(db, "legacy_email_bound", user_id=user.id, detail=f"mailbox={mask_email(row.email)}")
    else:
        raise HTTPException(status_code=400, detail="連結無效或過期")

    row.consumed_at = utcnow()
    audit(db, "email_verified", user_id=user.id, detail=f"mailbox={mask_email(row.email)}")
    return _verify_challenge_payload(db, user)


def _fail_login(db: Session, subject: str) -> None:
    _bump(db, "login", subject, LOGIN_WINDOW)
    audit(db, "login_failed", detail="credentials")
    db.commit()
    raise HTTPException(status_code=401, detail="帳號或密碼錯誤")


def login_password(
    db: Session,
    *,
    email: Optional[str],
    username: Optional[str],
    password: str,
    request: Optional[Request] = None,
) -> dict:
    ip = client_ip(request)
    ident = normalize_email(email) if email else (username or "").strip().lower()
    subject = f"{ident}|{ip}"
    _window(db, "login", subject, LOGIN_LIMIT, LOGIN_WINDOW)

    user = None
    first_factor = "password"
    if email:
        email_n = normalize_email(email)
        if not email_n:
            _fail_login(db, subject)
        user = db.query(User).filter(User.email == email_n).first()
        if user is None or not user.email_verified:
            _fail_login(db, subject)
        adapter = get_identity_adapter()
        try:
            adapter.verify_password(email_n, password)
        except IdentityError:
            # 綁定完成後只核對外部身分（BR4.4）。未驗證完成前若仍有本機雜湊才過渡核對。
            if user.email_verified or not (
                user.password_hash and verify_password(password, user.password_hash)
            ):
                _fail_login(db, subject)
    else:
        uname = (username or "").strip().lower()
        user = db.query(User).filter(User.username == uname).first()
        if user is None:
            _fail_login(db, subject)
        if (
            user.email
            and user.email_verified
            and (user.username or "").lower() != "admin"
        ):
            raise HTTPException(status_code=403, detail="此帳號已綁定信箱，請改用信箱登入")
        if not user.password_hash or not verify_password(password, user.password_hash):
            _fail_login(db, subject)
        first_factor = "legacy_password"

    if not user.is_active:
        raise HTTPException(status_code=403, detail="您的帳號已被停用，請聯絡平台管理員")

    if mfa_exempt(user):
        from services.activity import record_activity

        record_activity(db, user)
        audit(db, "session_issued", user_id=user.id, detail="exempt")
        db.commit()
        return session_payload(user)

    if first_factor == "legacy_password" and not (user.email and user.email_verified):
        challenge = open_challenge(
            db, user=user, purpose="bind_legacy", first_factor=first_factor
        )
        audit(db, "login_first_factor_ok", user_id=user.id, detail="legacy")
        db.commit()
        return incomplete_payload("bind_legacy", challenge.id)

    purpose = "mfa" if _mfa_already_bound(user) else "enroll"
    challenge = open_challenge(db, user=user, purpose=purpose, first_factor=first_factor)
    audit(db, "login_first_factor_ok", user_id=user.id, detail=first_factor)
    db.commit()
    next_step = "challenge" if purpose == "mfa" else "enroll"
    return incomplete_payload(next_step, challenge.id)


def google_start(redirect_to: str, state: str) -> str:
    return get_identity_adapter().google_authorize_url(redirect_to, state)


def _google_redirect_uri() -> str:
    return _callback_origin().rstrip("/") + "/api/auth/google/callback"


def google_callback(
    db: Session,
    *,
    code: Optional[str],
    error: Optional[str],
    state: Optional[str] = None,
) -> dict:
    from services.identity_adapter import verify_google_oauth_state

    if error or not code:
        audit(db, "google_cancelled", detail="cancelled")
        db.commit()
        raise HTTPException(status_code=400, detail="未完成 Google 登入")
    if not verify_google_oauth_state(state):
        audit(db, "google_cancelled", detail="bad_state")
        db.commit()
        raise HTTPException(status_code=400, detail="未完成 Google 登入")
    try:
        ident = get_identity_adapter().exchange_google(code, _google_redirect_uri(), state or "")
    except IdentityError:
        audit(db, "google_cancelled", detail="failed")
        db.commit()
        raise HTTPException(status_code=400, detail="未完成 Google 登入")

    email_n = normalize_email(ident.email)
    matches = (
        db.query(User)
        .filter((User.supabase_user_id == ident.supabase_user_id) | (User.email == email_n))
        .all()
    )
    unique_ids = {u.id for u in matches}
    if len(unique_ids) > 1:
        raise HTTPException(status_code=403, detail="無法對應唯一帳號")
    user = matches[0] if matches else None
    if user is None:
        challenge = open_challenge(
            db,
            user=None,
            purpose="complete_username",
            first_factor="google",
            google_email=email_n,
            google_subject=ident.supabase_user_id,
        )
        db.commit()
        return incomplete_payload("complete_username", challenge.id)
    if not user.is_active:
        raise HTTPException(status_code=403, detail="您的帳號已被停用，請聯絡平台管理員")
    if user.supabase_user_id and user.supabase_user_id != ident.supabase_user_id:
        raise HTTPException(status_code=403, detail="無法對應唯一帳號")
    user.supabase_user_id = ident.supabase_user_id
    user.email = user.email or email_n
    user.email_verified = True
    if mfa_exempt(user):
        db.commit()
        return session_payload(user)
    purpose = "mfa" if _mfa_already_bound(user) else "enroll"
    challenge = open_challenge(db, user=user, purpose=purpose, first_factor="google")
    db.commit()
    return incomplete_payload("challenge" if purpose == "mfa" else "enroll", challenge.id)


def complete_username(db: Session, challenge_id: str, username: str) -> dict:
    challenge = load_open_challenge(db, challenge_id)
    if challenge.purpose != "complete_username":
        raise HTTPException(status_code=400, detail="挑戰狀態不符")
    username = validate_username(username)
    if username_taken(db, username):
        raise HTTPException(status_code=409, detail="該帳號已被註冊使用")
    email_n = normalize_email(challenge.google_email or "")
    if email_taken(db, email_n):
        raise HTTPException(status_code=409, detail="信箱已被使用")
    user = User(
        username=username,
        password_hash=None,
        email=email_n,
        supabase_user_id=challenge.google_subject,
        email_verified=True,
        mfa_enabled=False,
        role=None,
        is_active=True,
        authorization_status="pending",
    )
    db.add(user)
    db.flush()
    db.add(RoleAuthorizationRequest(user_id=user.id, requested_role="Developer", status="pending"))
    challenge.status = "completed"
    purpose = "mfa" if _mfa_already_bound(user) else "enroll"
    nxt = open_challenge(db, user=user, purpose=purpose, first_factor="google")
    if not nxt.identity_access_token and challenge.identity_access_token:
        nxt.identity_access_token = challenge.identity_access_token
        nxt.identity_refresh_token = challenge.identity_refresh_token
    _clear_identity_tokens(challenge)
    db.commit()
    return incomplete_payload("challenge" if purpose == "mfa" else "enroll", nxt.id)


def start_enroll(db: Session, challenge_id: str) -> dict:
    challenge = load_open_challenge(db, challenge_id)
    user = None
    if challenge.user_id:
        user = db.query(User).filter(User.id == challenge.user_id).first()
    if challenge.purpose == "mfa" or (user is not None and _mfa_already_bound(user)):
        if user is None:
            raise HTTPException(status_code=400, detail="挑戰狀態不符")
        challenge.purpose = "mfa"
        db.commit()
        return {
            "next": "challenge",
            "challenge_id": challenge.id,
            "secret": "",
            "otpauth_url": "",
            "qr_svg": "",
            "mfa_enabled": True,
        }
    if challenge.purpose not in {"enroll", "bind_legacy"}:
        if user is not None and not user.mfa_enabled:
            challenge.purpose = "enroll"
        else:
            raise HTTPException(status_code=400, detail="挑戰狀態不符")
    if user is None:
        raise HTTPException(status_code=400, detail="挑戰狀態不符")
    adapter = get_identity_adapter()
    uid = _identity_uid(user, challenge)
    _restore_identity_session(challenge, uid)
    email = user.email or user.username
    if challenge.enroll_secret:
        secret = challenge.enroll_secret
        return {
            "next": "enroll",
            "challenge_id": challenge.id,
            "secret": secret,
            "otpauth_url": cloud360_otpauth_url(email, secret),
            "qr_svg": "",
            "mfa_enabled": False,
        }
    try:
        enrolled = adapter.enroll_totp(uid, email)
    except IdentityError as exc:
        logger.warning("totp enroll failed: %s", exc)
        raise HTTPException(status_code=503, detail="身分服務暫時無法使用")
    challenge.enroll_secret = enrolled.secret
    challenge.purpose = "enroll"
    _attach_identity_session(challenge, uid)
    db.commit()
    return {
        "next": "enroll",
        "challenge_id": challenge.id,
        "secret": enrolled.secret,
        "otpauth_url": cloud360_otpauth_url(email, enrolled.secret),
        "qr_svg": "",
        "mfa_enabled": False,
    }


def _new_recovery_codes() -> list[str]:
    codes = []
    for _ in range(RECOVERY_COUNT):
        raw = secrets.token_hex(10)  # 80 bits
        codes.append(raw)
    return codes


def confirm_enroll(db: Session, challenge_id: str, totp: str) -> dict:
    challenge = load_open_challenge(db, challenge_id)
    user = db.query(User).filter(User.id == challenge.user_id).first()
    if user is None:
        raise HTTPException(status_code=400, detail="挑戰狀態不符")
    adapter = get_identity_adapter()
    uid = _identity_uid(user, challenge)
    _restore_identity_session(challenge, uid)
    try:
        ok = adapter.verify_totp(uid, _normalize_totp(totp))
    except IdentityError:
        raise HTTPException(status_code=503, detail="登入狀態已失效，請重新登入")
    if not ok:
        challenge.failed_attempts = int(challenge.failed_attempts or 0) + 1
        audit(db, "mfa_failed", user_id=user.id, detail="enroll")
        if challenge.failed_attempts >= MFA_LIMIT:
            challenge.status = "locked"
            _clear_identity_tokens(challenge)
            db.commit()
            raise HTTPException(status_code=410, detail="請重新登入")
        db.commit()
        raise HTTPException(status_code=401, detail="驗證碼不正確或已過期")
    codes = _new_recovery_codes()
    db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id).delete()
    for code in codes:
        db.add(RecoveryCode(user_id=user.id, code_hash=get_password_hash(code)))
    user.mfa_enabled = True
    challenge.purpose = "confirm_recovery"
    db.commit()
    return {
        "next": "enroll",
        "challenge_id": challenge.id,
        "recovery_codes": codes,
        "mfa_enabled": True,
    }


def ack_recovery_saved(db: Session, challenge_id: str) -> dict:
    challenge = load_open_challenge(db, challenge_id)
    if challenge.purpose != "confirm_recovery":
        raise HTTPException(status_code=400, detail="請先保存恢復碼")
    user = db.query(User).filter(User.id == challenge.user_id).first()
    if user is None or not user.mfa_enabled:
        raise HTTPException(status_code=400, detail="請先完成綁定")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="您的帳號已被停用，請聯絡平台管理員")
    challenge.status = "completed"
    _clear_identity_tokens(challenge)
    from services.activity import record_activity

    record_activity(db, user)
    audit(db, "mfa_ok", user_id=user.id, detail="enroll")
    audit(db, "session_issued", user_id=user.id, detail="enroll")
    db.commit()
    return session_payload(user)


def _consume_recovery(db: Session, user_id: int, raw: str) -> bool:
    rows = (
        db.query(RecoveryCode)
        .filter(RecoveryCode.user_id == user_id, RecoveryCode.used_at.is_(None))
        .all()
    )
    for row in rows:
        if verify_password(raw, row.code_hash):
            updated = (
                db.query(RecoveryCode)
                .filter(RecoveryCode.id == row.id, RecoveryCode.used_at.is_(None))
                .update({"used_at": utcnow()}, synchronize_session=False)
            )
            return updated == 1
    return False


def submit_challenge(
    db: Session,
    *,
    challenge_id: str,
    totp: Optional[str] = None,
    recovery_code: Optional[str] = None,
) -> dict:
    challenge = load_open_challenge(db, challenge_id)
    user = db.query(User).filter(User.id == challenge.user_id).first()
    if user is None:
        raise HTTPException(status_code=400, detail="挑戰狀態不符")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="您的帳號已被停用，請聯絡平台管理員")

    ok = False
    used_recovery = False
    if recovery_code:
        ok = _consume_recovery(db, user.id, recovery_code.strip())
        used_recovery = ok
    elif totp:
        adapter = get_identity_adapter()
        uid = _identity_uid(user, challenge)
        _restore_identity_session(challenge, uid)
        try:
            ok = adapter.verify_totp(uid, _normalize_totp(totp))
        except IdentityError:
            raise HTTPException(status_code=503, detail="登入狀態已失效，請重新登入")
    if not ok:
        challenge.failed_attempts = int(challenge.failed_attempts or 0) + 1
        audit(db, "mfa_failed", user_id=user.id, detail="challenge")
        if challenge.failed_attempts >= MFA_LIMIT:
            challenge.status = "locked"
            _clear_identity_tokens(challenge)
            db.commit()
            raise HTTPException(status_code=410, detail="請重新登入")
        db.commit()
        raise HTTPException(status_code=401, detail="驗證碼不正確或已過期")

    challenge.status = "completed"
    _clear_identity_tokens(challenge)
    user.mfa_enabled = True
    from services.activity import record_activity

    record_activity(db, user)
    if used_recovery:
        audit(db, "recovery_used", user_id=user.id, detail="challenge")
    audit(db, "mfa_ok", user_id=user.id, detail="challenge")
    audit(db, "session_issued", user_id=user.id, detail="challenge")
    db.commit()
    return session_payload(user)


def legacy_bind(db: Session, challenge_id: str, email: str) -> dict:
    challenge = load_open_challenge(db, challenge_id)
    if challenge.purpose != "bind_legacy":
        raise HTTPException(status_code=400, detail="挑戰狀態不符")
    user = db.query(User).filter(User.id == challenge.user_id).first()
    if user is None:
        raise HTTPException(status_code=400, detail="挑戰狀態不符")
    email_n = normalize_email(email)
    if not email_n or "@" not in email_n:
        raise HTTPException(status_code=400, detail="請輸入有效的信箱")
    if email_taken(db, email_n):
        raise HTTPException(status_code=409, detail="信箱已被使用")
    mail_key = f"{email_n}:verify_email"
    _window(db, "mail", mail_key, MAIL_LIMIT, MAIL_WINDOW)
    adapter = get_identity_adapter()
    try:
        ident = adapter.create_password_user(email_n, secrets.token_urlsafe(12))
    except IdentityError:
        raise HTTPException(status_code=503, detail="身分服務暫時無法使用")
    user.email = email_n
    user.supabase_user_id = ident.supabase_user_id
    raw = _issue_email_link(
        db, purpose="verify_email", email=email_n, user_id=user.id, ttl=VERIFY_TTL
    )
    origin = _callback_origin().rstrip("/")
    link = f"{origin}/login?verify={raw}"
    try:
        get_mail_port().send_verify_email(email_n, link)
    except (MailSendError, IdentityError):
        db.rollback()
        raise HTTPException(status_code=503, detail="驗證信寄出失敗，請再試一次")
    _bump(db, "mail", mail_key, MAIL_WINDOW)
    db.commit()
    extra = {}
    import os

    if os.environ.get("APP_ENV", "local").strip().lower() in {"test", "ci"}:
        extra["verify_token"] = raw
    return incomplete_payload("verify_email", challenge.id, **extra)


FORGOT_MESSAGE = "若此信箱已註冊，你會收到重設說明"


def forgot_password(db: Session, email: str) -> dict:
    email_n = normalize_email(email)
    mail_key = f"{email_n}:reset_password"
    try:
        _window(db, "mail", mail_key, MAIL_LIMIT, MAIL_WINDOW)
    except HTTPException:
        return {"detail": FORGOT_MESSAGE}
    user = (
        db.query(User)
        .filter(User.email == email_n, User.email_verified.is_(True))
        .first()
        if email_n
        else None
    )
    if user is not None:
        raw = _issue_email_link(
            db, purpose="reset_password", email=email_n, user_id=user.id, ttl=RESET_TTL
        )
        origin = _callback_origin().rstrip("/")
        link = f"{origin}/login?reset={raw}"
        try:
            get_mail_port().send_reset_email(email_n, link)
            _bump(db, "mail", mail_key, MAIL_WINDOW)
            audit(db, "password_reset_requested", user_id=user.id, detail=f"mailbox={mask_email(email_n)}")
            db.commit()
        except (MailSendError, IdentityError):
            db.rollback()
            return {"detail": FORGOT_MESSAGE}
    else:
        audit(db, "password_reset_requested", detail="unmatched")
        db.commit()
    return {"detail": FORGOT_MESSAGE}


def reset_password(db: Session, token: str, password: str) -> dict:
    validate_password(password)
    row = db.query(EmailLink).filter(EmailLink.token_hash == hash_token(token or "")).first()
    if row is None or row.purpose != "reset_password" or row.consumed_at is not None:
        raise HTTPException(status_code=400, detail="憑證無效或過期")
    expires = as_aware(row.expires_at)
    if expires is None or expires <= utcnow():
        raise HTTPException(status_code=400, detail="憑證無效或過期")
    user = db.query(User).filter(User.id == row.user_id).first()
    if user is None or not user.email_verified:
        raise HTTPException(status_code=400, detail="憑證無效或過期")
    adapter = get_identity_adapter()
    try:
        if user.supabase_user_id:
            adapter.update_password(user.supabase_user_id, password)
    except IdentityError:
        raise HTTPException(status_code=503, detail="身分服務暫時無法使用")
    if user.password_hash:
        user.password_hash = None
    row.consumed_at = utcnow()
    audit(db, "password_reset_ok", user_id=user.id, detail="reset")
    db.commit()
    return {"detail": "密碼已更新，下次登入仍須第二因子"}
