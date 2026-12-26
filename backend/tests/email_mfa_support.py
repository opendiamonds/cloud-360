"""email-mfa-auth 測試共用：TestClient、stub 埠、帳號工廠。"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from starlette.testclient import TestClient

from database import get_db
from main import app
from models import AuthChallenge, RecoveryCode, User
from services.auth import get_password_hash
from services.identity_adapter import reset_stub_identity, stub_identity_adapter
from services.mail_port import reset_stub_mail, stub_mail_port
from tests.helpers import close_session, make_session, make_user

SESSION_FIELDS = {
    "next",
    "access_token",
    "token_type",
    "username",
    "role",
    "authorization_status",
}
LOGIN_RESPONSE_FIELDS = SESSION_FIELDS | {
    "challenge_id",
    "verify_token",
}
NEXT_FIELDS = {"next"}


def ensure_test_env() -> None:
    os.environ["APP_ENV"] = "test"
    os.environ["AUTH_MAIL_STUB"] = "1"
    os.environ["AUTH_IDENTITY_STUB"] = "1"


class EmailMfaHarness:
    def setUp(self):
        ensure_test_env()
        reset_stub_identity()
        reset_stub_mail()
        self.db = make_session()
        app.dependency_overrides[get_db] = lambda: self.db
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        close_session(self.db)
        reset_stub_identity()
        reset_stub_mail()

    def seed_bound_user(
        self,
        *,
        username: str = "bounduser",
        email: str = "bound@example.test",
        password: str = "secret1",
        mfa_enabled: bool = True,
        is_active: bool = True,
        authorization_status: str = "approved",
        role: str | None = "Developer",
    ) -> User:
        ident = stub_identity_adapter().create_password_user(email, password)
        user = make_user(
            self.db,
            username=username,
            role=role,
            password_hash=None,
            authorization_status=authorization_status,
            is_active=is_active,
        )
        user.email = email
        user.email_verified = True
        user.mfa_enabled = mfa_enabled
        user.supabase_user_id = ident.supabase_user_id
        user.password_hash = None
        self.db.commit()
        self.db.refresh(user)
        return user

    def seed_legacy_user(
        self,
        *,
        username: str = "legacy1",
        password: str = "secret1",
        role: str | None = "Developer",
    ) -> User:
        return make_user(
            self.db,
            username=username,
            role=role,
            password_hash=get_password_hash(password),
        )

    def add_recovery(self, user: User, raw: str, *, used: bool = False) -> RecoveryCode:
        row = RecoveryCode(
            user_id=user.id,
            code_hash=get_password_hash(raw),
            used_at=datetime.now(timezone.utc) if used else None,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def expire_challenge(self, challenge_id: str) -> None:
        row = self.db.query(AuthChallenge).filter(AuthChallenge.id == challenge_id).first()
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        self.db.commit()
