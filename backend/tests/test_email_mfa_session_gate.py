"""完整登入門檻：挑戰識別、舊 iat、缺設定列。"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

import jwt

from models import AuthSetting
from fastapi import HTTPException

from services.auth import (
    ALGORITHM,
    SECRET_KEY,
    create_access_token,
    get_password_hash,
    get_user_from_token,
)
from tests.email_mfa_support import EmailMfaHarness
from tests.helpers import make_user


class SessionGateTest(EmailMfaHarness, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.user = make_user(
            self.db,
            username="alex",
            role="Project_Architect",
            password_hash=get_password_hash("secret1"),
        )

    def test_me_rejects_missing_token(self):
        """
        @purpose 未登入不得讀 /me
        @api GET /api/auth/me -> 401 | 未登入
        @given 無 Authorization
        @step GET /me | 401
        @pass status 401
        @story US6.1
        """
        res = self.client.get("/api/auth/me")
        self.assertEqual(res.status_code, 401)

    def test_challenge_id_is_not_business_bearer(self):
        """
        @purpose 挑戰識別不得當成業務 Bearer
        @api GET /api/auth/me -> 401 | 挑戰識別被拒
        @given 登入後取得 challenge_id
        @step 以 challenge_id 當 Bearer 打 /me | 401
        @pass 未完整登入
        @story US2.2
        """
        user = self.seed_bound_user()
        login = self.client.post(
            "/api/auth/login",
            json={"email": user.email, "password": "secret1"},
        )
        cid = login.json()["challenge_id"]
        res = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {cid}"})
        self.assertEqual(res.status_code, 401)

    def test_token_without_iat_rejected(self):
        """
        @purpose 沒有 iat 的憑證拒絕
        @api GET /api/auth/me -> 401 | 缺 iat
        @given 手工簽發只有 sub 與 exp 的 JWT
        @step GET /me | 401
        @pass 切換門檻要求 iat
        @story US3.2
        """
        token = jwt.encode(
            {
                "sub": "alex",
                "exp": datetime.now(timezone.utc) + timedelta(hours=1),
            },
            SECRET_KEY,
            algorithm=ALGORITHM,
        )
        res = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(res.status_code, 401)

    def test_token_issued_before_min_iat_rejected(self):
        """
        @purpose 簽發時間早於切換門檻的完整憑證拒絕
        @api GET /api/auth/me -> 401 | iat 早於 min_acceptable_iat
        @given min_acceptable_iat 設為未來
        @step 以現在簽發的 JWT 打 /me | 401
        @pass 舊憑證失效
        @story US3.2
        """
        row = self.db.query(AuthSetting).filter(AuthSetting.id == 1).first()
        row.min_acceptable_iat = int(datetime.now(timezone.utc).timestamp()) + 3600
        self.db.commit()
        token = create_access_token({"sub": "alex"})
        res = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(res.status_code, 401)

    def test_missing_auth_settings_rejects_full_login(self):
        """
        @purpose 缺 auth_settings 列時拒絕完整登入
        @api GET /api/auth/me -> 401 | 缺設定列
        @given 刪除 id=1 設定列
        @step 有效 JWT 打 /me | 401
        @pass 不退回全部接受
        @story US3.2
        """
        self.db.query(AuthSetting).delete()
        self.db.commit()
        token = create_access_token({"sub": "alex"})
        res = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(res.status_code, 401)

    def test_valid_session_token_reads_me(self):
        """
        @purpose 完整 JWT 可讀 /me，且仍回 username
        @api GET /api/auth/me -> 200 | 含 username、email、mfa_enabled
        @given 有效完整 JWT
        @step GET /me | 200
        @pass 欄位含 username
        @story US6.1
        """
        token = create_access_token({"sub": "alex"})
        res = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["username"], "alex")
        self.assertIn("email", res.json())
        self.assertIn("mfa_enabled", res.json())

    def test_shared_token_gate_rejects_challenge_and_old_iat(self):
        """
        @purpose 大腦與協作連線共用的 get_user_from_token 拒絕挑戰識別與舊 iat
        @given 登入挑戰識別，以及 iat 早於門檻的 JWT
        @step 以 challenge_id 呼叫 get_user_from_token | 401
        @step 把門檻設到未來後以新簽 JWT 呼叫 | 401
        @pass 兩次都丟 HTTPException 401
        @story US3.2
        """
        user = self.seed_bound_user()
        login = self.client.post(
            "/api/auth/login",
            json={"email": user.email, "password": "secret1"},
        )
        cid = login.json()["challenge_id"]
        with self.assertRaises(HTTPException) as ctx:
            get_user_from_token(cid, self.db, record=False)
        self.assertEqual(ctx.exception.status_code, 401)

        row = self.db.query(AuthSetting).filter(AuthSetting.id == 1).first()
        row.min_acceptable_iat = int(datetime.now(timezone.utc).timestamp()) + 3600
        self.db.commit()
        token = create_access_token({"sub": "alex"})
        with self.assertRaises(HTTPException) as ctx2:
            get_user_from_token(token, self.db, record=False)
        self.assertEqual(ctx2.exception.status_code, 401)
