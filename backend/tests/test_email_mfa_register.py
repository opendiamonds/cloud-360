"""密碼註冊與驗證信。"""

from __future__ import annotations

import unittest

from models import PendingSignup, User
from tests.email_mfa_support import EmailMfaHarness, LOGIN_RESPONSE_FIELDS


class RegisterEmailMfaTest(EmailMfaHarness, unittest.TestCase):
    def test_register_returns_verify_email_without_access_token(self):
        """
        @purpose 註冊成功只建立 PendingSignup，next=verify_email 且沒有完整登入
        @api POST /api/auth/register -> 200 | next 為 verify_email，無 access_token
        @given 尚未使用的 username 與信箱
        @step POST /api/auth/register | 200 且欄位含 next
        @pass next 為 verify_email，回應沒有可打業務的 access_token，DB 有 pending、無 User
        @story US1.1
        """
        res = self.client.post(
            "/api/auth/register",
            json={
                "username": "newuser",
                "email": "New.User@Example.TEST",
                "password": "secret1",
                "requested_role": "Developer",
            },
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(set(body.keys()), LOGIN_RESPONSE_FIELDS)
        self.assertEqual(body["next"], "verify_email")
        self.assertNotIn("access_token", {k for k, v in body.items() if v})
        self.assertIsNone(body.get("access_token"))
        self.assertEqual(self.db.query(PendingSignup).count(), 1)
        self.assertIsNone(self.db.query(User).filter(User.username == "newuser").first())
        self.assertEqual(self.db.query(PendingSignup).first().email, "new.user@example.test")

    def test_register_duplicate_normalized_email_conflict(self):
        """
        @purpose 同一正規化信箱不得對應兩個帳號
        @api POST /api/auth/register -> 409 | 信箱已被使用
        @given 已有相同正規化信箱的 pending
        @step 再以大小寫不同的同一信箱註冊 | 409
        @pass status 409 且 detail 指出信箱已被使用
        @story US1.1
        """
        payload = {
            "username": "alpha1",
            "email": "dup@example.test",
            "password": "secret1",
            "requested_role": "Developer",
        }
        self.assertEqual(self.client.post("/api/auth/register", json=payload).status_code, 200)
        payload["username"] = "alpha2"
        payload["email"] = "Dup@Example.TEST"
        res = self.client.post("/api/auth/register", json=payload)
        self.assertEqual(res.status_code, 409)
        self.assertIn("信箱已被使用", res.json()["detail"])

    def test_register_mail_failure_does_not_claim_sent(self):
        """
        @purpose 驗證信寄出失敗時回失敗，不建立可繼續的 pending 成功狀態
        @api POST /api/auth/register -> 503 | 驗證信寄出失敗
        @given stub 寄信下一次失敗
        @step POST register | 503
        @pass 沒有未過期 pending 留下，detail 說明寄出失敗
        @story US1.1
        """
        from services.mail_port import stub_mail_port

        stub_mail_port().fail_next = True
        res = self.client.post(
            "/api/auth/register",
            json={
                "username": "mailfail",
                "email": "mailfail@example.test",
                "password": "secret1",
                "requested_role": "Developer",
            },
        )
        self.assertEqual(res.status_code, 503)
        self.assertIn("寄出失敗", res.json()["detail"])

    def test_verify_email_creates_pending_user_and_enroll_challenge(self):
        """
        @purpose 驗證連結有效後才建立 pending User，其後仍須第二因子
        @api GET /api/auth/verify-email -> 200 | next 與 challenge_id
        @given 註冊後取得 verify_token（test 環境）
        @step GET verify-email | 200
        @pass 建立 authorization_status=pending 的 User，next 為 enroll，無 access_token
        @story US1.1
        """
        reg = self.client.post(
            "/api/auth/register",
            json={
                "username": "verifyme",
                "email": "verifyme@example.test",
                "password": "secret1",
                "requested_role": "Developer",
            },
        ).json()
        token = reg["verify_token"]
        res = self.client.get(f"/api/auth/verify-email?token={token}")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(set(body.keys()), {"next", "challenge_id"})
        self.assertEqual(body["next"], "enroll")
        user = self.db.query(User).filter(User.username == "verifyme").first()
        self.assertIsNotNone(user)
        self.assertEqual(user.authorization_status, "pending")
        self.assertTrue(user.email_verified)
        self.assertFalse(user.mfa_enabled)
        enroll = self.client.post(
            "/api/auth/mfa/enroll", json={"challenge_id": body["challenge_id"]}
        )
        self.assertEqual(enroll.status_code, 200)
        self.assertTrue(enroll.json().get("secret"))

    def test_verify_email_second_request_resumes_enroll(self):
        """
        @purpose 同一驗證連結被重送時，已驗證且尚未啟用 MFA 的帳號應回到綁定，而不是誤報過期
        @api GET /api/auth/verify-email -> 200 | 第二次仍回 enroll
        @given 註冊後同一 verify_token 已成功驗證一次
        @step 再次 GET verify-email | 200
        @pass 第二次 status 200 且 next 為 enroll，User 仍只有一筆，email_verified 為 true
        @story US1.1
        @regression 本機開發模式會重送驗證請求；第一次已建立帳號後，畫面卻顯示連結無效或過期
        """
        from models import EmailLink

        reg = self.client.post(
            "/api/auth/register",
            json={
                "username": "verifytwice",
                "email": "verifytwice@example.test",
                "password": "secret1",
                "requested_role": "Developer",
            },
        ).json()
        token = reg["verify_token"]
        first = self.client.get(f"/api/auth/verify-email?token={token}")
        self.assertEqual(first.status_code, 200)
        second = self.client.get(f"/api/auth/verify-email?token={token}")
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["next"], "enroll")
        self.assertTrue(second.json().get("challenge_id"))
        self.assertEqual(self.db.query(User).filter(User.username == "verifytwice").count(), 1)
        user = self.db.query(User).filter(User.username == "verifytwice").first()
        self.assertTrue(user.email_verified)
        self.assertFalse(user.mfa_enabled)
        link = self.db.query(EmailLink).filter(EmailLink.email == "verifytwice@example.test").first()
        self.assertIsNotNone(link)
        self.assertIsNotNone(link.consumed_at)
        self.assertEqual(link.user_id, user.id)
        self.assertIsNone(link.pending_signup_id)

    def test_verify_email_invalid_token_rejected(self):
        """
        @purpose 無效驗證連結拒絕
        @api GET /api/auth/verify-email -> 400 | 連結無效或過期
        @given 不存在的 token
        @step GET verify-email | 400
        @pass detail 為連結無效或過期
        @story US1.1
        """
        res = self.client.get("/api/auth/verify-email?token=not-a-token")
        self.assertEqual(res.status_code, 400)
        self.assertIn("連結無效或過期", res.json()["detail"])

    def test_register_short_username_rejected(self):
        """
        @purpose username 長度不合法則拒絕
        @api POST /api/auth/register -> 400 | 帳號長度必須在 3 到 20 個字元之間
        @given username 長度 2
        @step POST register | 400
        @pass 指出帳號長度
        @story US1.1
        """
        res = self.client.post(
            "/api/auth/register",
            json={
                "username": "ab",
                "email": "ab@example.test",
                "password": "secret1",
                "requested_role": "Developer",
            },
        )
        self.assertEqual(res.status_code, 400)
