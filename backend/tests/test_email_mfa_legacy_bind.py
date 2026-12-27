"""舊帳號綁定信箱。"""

from __future__ import annotations

import unittest

from tests.email_mfa_support import EmailMfaHarness, LOGIN_RESPONSE_FIELDS


class LegacyBindTest(EmailMfaHarness, unittest.TestCase):
    def _legacy_challenge(self) -> str:
        self.seed_legacy_user()
        res = self.client.post(
            "/api/auth/login",
            json={"username": "legacy1", "password": "secret1"},
        )
        return res.json()["challenge_id"]

    def test_legacy_bind_sends_verify_and_returns_next(self):
        """
        @purpose 舊帳號綁定尚未使用的信箱後寄驗證信
        @api POST /api/auth/legacy/bind -> 200 | next=verify_email
        @given 舊帳號已通過第一因子
        @step POST legacy/bind | 200
        @pass next 為 verify_email，無 access_token
        @story US4.1
        """
        cid = self._legacy_challenge()
        res = self.client.post(
            "/api/auth/legacy/bind",
            json={"challenge_id": cid, "email": "legacy@example.test"},
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(set(body.keys()), LOGIN_RESPONSE_FIELDS)
        self.assertEqual(body["next"], "verify_email")
        self.assertIsNone(body.get("access_token"))

    def test_legacy_bind_duplicate_email_conflict(self):
        """
        @purpose 舊帳號綁定適用同一正規化唯一規則
        @api POST /api/auth/legacy/bind -> 409 | 信箱已被使用
        @given 信箱已被其他帳號使用
        @step POST legacy/bind | 409
        @pass detail 指出信箱已被使用
        @story US4.1
        """
        self.seed_bound_user(email="taken@example.test")
        cid = self._legacy_challenge()
        res = self.client.post(
            "/api/auth/legacy/bind",
            json={"challenge_id": cid, "email": "Taken@Example.TEST"},
        )
        self.assertEqual(res.status_code, 409)
        self.assertIn("信箱已被使用", res.json()["detail"])

    def test_legacy_bind_wrong_challenge_rejected(self):
        """
        @purpose 挑戰不存在或過期須重新登入
        @api POST /api/auth/legacy/bind -> 410 | 請重新登入
        @given 不存在的 challenge_id
        @step POST legacy/bind | 410
        @pass detail 為請重新登入
        @story US4.1
        """
        res = self.client.post(
            "/api/auth/legacy/bind",
            json={"challenge_id": "missing", "email": "x@example.test"},
        )
        self.assertEqual(res.status_code, 410)

    def test_after_bind_verify_goes_to_enroll(self):
        """
        @purpose 舊帳號驗證信完成後仍須綁定驗證器
        @api GET /api/auth/verify-email -> 200 | next=enroll
        @given 綁定後取得 verify_token
        @step GET verify-email | 200
        @pass 使用者 email_verified 為 true 且 mfa_enabled 仍 false
        @story US4.1
        """
        cid = self._legacy_challenge()
        bind = self.client.post(
            "/api/auth/legacy/bind",
            json={"challenge_id": cid, "email": "legacy@example.test"},
        ).json()
        res = self.client.get(f"/api/auth/verify-email?token={bind['verify_token']}")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["next"], "enroll")
        from models import User

        user = self.db.query(User).filter(User.username == "legacy1").first()
        self.assertTrue(user.email_verified)
        self.assertFalse(user.mfa_enabled)

    def test_legacy_bind_invalid_email(self):
        """
        @purpose 空白或無 @ 的信箱拒絕
        @api POST /api/auth/legacy/bind -> 400 | 請輸入有效的信箱
        @given 有效挑戰
        @step email 無 @ | 400
        @pass 指出信箱無效
        @story US4.1
        """
        cid = self._legacy_challenge()
        res = self.client.post(
            "/api/auth/legacy/bind",
            json={"challenge_id": cid, "email": "not-an-email"},
        )
        self.assertEqual(res.status_code, 400)
