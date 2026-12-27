"""信箱／舊帳號登入與本機豁免。"""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from tests.email_mfa_support import EmailMfaHarness, LOGIN_RESPONSE_FIELDS, SESSION_FIELDS


class LoginEmailMfaTest(EmailMfaHarness, unittest.TestCase):
    def test_bound_user_login_returns_challenge_without_token(self):
        """
        @purpose 已綁定帳號通過密碼後仍須第二因子，不發完整 JWT
        @api POST /api/auth/login -> 200 | next=challenge，無 access_token
        @given 已驗證信箱且已啟用 MFA 的帳號
        @step POST login email+password | 200
        @pass next 為 challenge 且沒有 access_token
        @story US2.1
        """
        self.seed_bound_user()
        res = self.client.post(
            "/api/auth/login",
            json={"email": "bound@example.test", "password": "secret1"},
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(set(body.keys()), LOGIN_RESPONSE_FIELDS)
        self.assertEqual(body["next"], "challenge")
        self.assertTrue(body.get("challenge_id"))
        self.assertIsNone(body.get("access_token"))

    def test_login_wrong_password_is_generic(self):
        """
        @purpose 帳號不存在或密碼錯誤對外同一句
        @api POST /api/auth/login -> 401 | 帳號或密碼錯誤
        @given 已綁定帳號
        @step 錯誤密碼 | 401
        @step 不存在的信箱 | 401 且同一 detail
        @pass 兩次回應 detail 相同
        @story US2.1
        """
        self.seed_bound_user()
        a = self.client.post(
            "/api/auth/login",
            json={"email": "bound@example.test", "password": "wrongpw"},
        )
        b = self.client.post(
            "/api/auth/login",
            json={"email": "nobody@example.test", "password": "secret1"},
        )
        self.assertEqual(a.status_code, 401)
        self.assertEqual(b.status_code, 401)
        self.assertEqual(a.json()["detail"], "帳號或密碼錯誤")
        self.assertEqual(a.json()["detail"], b.json()["detail"])

    def test_legacy_username_login_returns_bind_legacy(self):
        """
        @purpose 尚未綁定信箱的舊帳號可用 username 登入並進入綁定
        @api POST /api/auth/login -> 200 | next=bind_legacy
        @given 只有 username 與雜湊的舊帳號
        @step POST login username+password | 200
        @pass next 為 bind_legacy，無 access_token
        @story US2.4
        """
        self.seed_legacy_user()
        res = self.client.post(
            "/api/auth/login",
            json={"username": "legacy1", "password": "secret1"},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(set(res.json().keys()), LOGIN_RESPONSE_FIELDS)
        self.assertEqual(res.json()["next"], "bind_legacy")
        self.assertIsNone(res.json().get("access_token"))

    def test_bound_account_rejects_username_login(self):
        """
        @purpose 已完成信箱綁定的帳號不再接受 username 登入
        @api POST /api/auth/login -> 403 | 此帳號已綁定信箱
        @given 已驗證信箱的帳號
        @step 以 username 登入 | 403
        @pass detail 要求改用信箱
        @story US2.4
        """
        self.seed_bound_user(username="bounduser")
        res = self.client.post(
            "/api/auth/login",
            json={"username": "bounduser", "password": "secret1"},
        )
        self.assertEqual(res.status_code, 403)
        self.assertIn("已綁定信箱", res.json()["detail"])

    def test_bootstrap_admin_exempt_in_test_env(self):
        """
        @purpose 測試環境 bootstrap admin 可直接 next=session
        @api POST /api/auth/login -> 200 | next=session 並帶 access_token
        @given APP_ENV=test 的 admin 舊帳號
        @step username 登入 | 200
        @pass 回應含 session 欄位集合
        @story US3.3
        """
        self.seed_legacy_user(username="admin", password="admin123", role="Platform_Admin")
        res = self.client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "admin123"},
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["next"], "session")
        self.assertTrue(SESSION_FIELDS.issubset(set(body.keys())))
        self.assertTrue(body["access_token"])

    def test_ordinary_account_never_exempt(self):
        """
        @purpose 一般帳號在 test 環境也不得跳過第二因子
        @api POST /api/auth/login -> 200 | next 不是 session
        @given 一般已綁定帳號
        @step 信箱登入 | 200
        @pass next 為 challenge
        @story US3.3
        """
        self.seed_bound_user(username="ordinary")
        res = self.client.post(
            "/api/auth/login",
            json={"email": "bound@example.test", "password": "secret1"},
        )
        self.assertNotEqual(res.json()["next"], "session")

    def test_staging_admin_keeps_username_single_factor(self):
        """
        @purpose staging 的 bootstrap admin 仍可用帳號密碼單因子登入，不必綁信箱或第二因子
        @api POST /api/auth/login -> 200 | next=session 並帶 access_token
        @given APP_ENV=staging 的 admin 舊帳號
        @step username 登入 | 200
        @pass next 為 session，且沒有 challenge_id
        @story US3.3
        @note 回歸：ut 部署後 admin 被要求綁信箱與 OTP。畫面會進入 bind_legacy。既有案例只鎖 staging 不得豁免，沒有保留「只有 admin 不走信箱」這條營運規定。
        """
        self.seed_legacy_user(username="admin", password="admin123", role="Platform_Admin")
        with patch.dict(os.environ, {"APP_ENV": "staging"}):
            res = self.client.post(
                "/api/auth/login",
                json={"username": "admin", "password": "admin123"},
            )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["next"], "session")
        self.assertTrue(SESSION_FIELDS.issubset(set(body.keys())))
        self.assertTrue(body["access_token"])
        self.assertIsNone(body.get("challenge_id"))

    def test_staging_ordinary_legacy_user_still_binds_mailbox(self):
        """
        @purpose staging 上非 admin 的舊帳號仍須綁定信箱
        @api POST /api/auth/login -> 200 | next=bind_legacy
        @given APP_ENV=staging 的一般舊帳號
        @step username 登入 | 200
        @pass next 為 bind_legacy，無 access_token
        @story US3.3
        """
        self.seed_legacy_user(username="legacy1", password="secret1")
        with patch.dict(os.environ, {"APP_ENV": "staging"}):
            res = self.client.post(
                "/api/auth/login",
                json={"username": "legacy1", "password": "secret1"},
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["next"], "bind_legacy")
        self.assertIsNone(res.json().get("access_token"))

    def test_staging_admin_username_login_survives_bound_email(self):
        """
        @purpose bootstrap admin 即使列上已有已驗證信箱，仍可用 username 登入
        @api POST /api/auth/login -> 200 | next=session
        @given APP_ENV=staging 且 admin 已寫入已驗證信箱
        @step username 登入 | 200
        @pass next 為 session，不得要求改用信箱
        @story US3.3
        """
        user = self.seed_legacy_user(username="admin", password="admin123", role="Platform_Admin")
        user.email = "admin@example.test"
        user.email_verified = True
        self.db.commit()
        with patch.dict(os.environ, {"APP_ENV": "staging"}):
            res = self.client.post(
                "/api/auth/login",
                json={"username": "admin", "password": "admin123"},
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["next"], "session")
        self.assertTrue(res.json()["access_token"])

    def test_disabled_account_cannot_login(self):
        """
        @purpose 停用帳號即使密碼正確也不得進入
        @api POST /api/auth/login -> 403 | 帳號已被停用
        @given is_active=false 的已綁定帳號
        @step 信箱登入 | 403
        @pass 不發 session
        @story US2.3
        """
        self.seed_bound_user(is_active=False)
        res = self.client.post(
            "/api/auth/login",
            json={"email": "bound@example.test", "password": "secret1"},
        )
        self.assertEqual(res.status_code, 403)

    def test_login_failures_hit_rate_limit(self):
        """
        @purpose 同一來源加識別字 15 分鐘內登入失敗滿 5 次後拒絕
        @api POST /api/auth/login -> 429 | 請稍後再試
        @given 已綁定帳號
        @step 連續錯誤密碼 5 次 | 前 5 次 401
        @step 第 6 次錯誤密碼 | 429
        @pass 超過上限後不再核對，status 429
        @story US2.1
        """
        self.seed_bound_user()
        for _ in range(5):
            failed = self.client.post(
                "/api/auth/login",
                json={"email": "bound@example.test", "password": "wrongpw"},
            )
            self.assertEqual(failed.status_code, 401)
        limited = self.client.post(
            "/api/auth/login",
            json={"email": "bound@example.test", "password": "wrongpw"},
        )
        self.assertEqual(limited.status_code, 429)
        self.assertIn("請稍後再試", limited.json()["detail"])

    def test_persona_not_exempt_in_test_without_opt_in(self):
        """
        @purpose test 環境未開 persona 開關時 demo 帳號不得單因子
        @api POST /api/auth/login -> 200 | next 不是 session
        @given APP_ENV=test 且未設 ALLOW_INSECURE_DEFAULT_PERSONAS 的 catherine
        @step username 登入 | 200
        @pass next 為 bind_legacy
        @story US3.3
        """
        self.seed_legacy_user(username="catherine")
        with patch.dict(os.environ, {"APP_ENV": "test", "ALLOW_INSECURE_DEFAULT_PERSONAS": ""}):
            res = self.client.post(
                "/api/auth/login",
                json={"username": "catherine", "password": "secret1"},
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["next"], "bind_legacy")
        self.assertIsNone(res.json().get("access_token"))
