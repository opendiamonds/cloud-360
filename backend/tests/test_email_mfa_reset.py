"""忘記密碼與重設。"""

from __future__ import annotations

import unittest

from services.mail_port import stub_mail_port
from tests.email_mfa_support import EmailMfaHarness

FORGOT = "若此信箱已註冊，你會收到重設說明"


class PasswordResetTest(EmailMfaHarness, unittest.TestCase):
    def test_forgot_unknown_email_same_shape(self):
        """
        @purpose 重設申請不揭露信箱是否已註冊
        @api POST /api/auth/password/forgot -> 200 | 同一句說明
        @given 不存在的信箱
        @step POST forgot | 200
        @pass 欄位只有 detail，文字為固定句
        @story US5.1
        """
        res = self.client.post(
            "/api/auth/password/forgot", json={"email": "nobody@example.test"}
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(set(res.json().keys()), {"detail"})
        self.assertEqual(res.json()["detail"], FORGOT)
        self.assertEqual(stub_mail_port().sent, [])

    def test_forgot_bound_email_sends_reset_without_revealing(self):
        """
        @purpose 已驗證信箱會寄重設信，對外仍同一句
        @api POST /api/auth/password/forgot -> 200 | 同一句說明
        @given 已綁定帳號
        @step POST forgot | 200 且 stub 寄出 reset_password
        @pass 對外文字與未知信箱相同
        @story US5.1
        """
        self.seed_bound_user()
        res = self.client.post(
            "/api/auth/password/forgot", json={"email": "bound@example.test"}
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["detail"], FORGOT)
        self.assertEqual(stub_mail_port().sent[-1]["purpose"], "reset_password")
        self.assertIn("/login?reset=", stub_mail_port().sent[-1]["link"])

    def test_reset_changes_password_keeps_mfa(self):
        """
        @purpose 重設只換密碼，不解除第二因子
        @api POST /api/auth/password/reset -> 200 | 下次登入仍須第二因子
        @given 有效重設憑證
        @step POST reset | 200
        @pass mfa_enabled 仍 true，之後信箱登入 next 仍為 challenge
        @story US5.1
        """
        user = self.seed_bound_user()
        self.client.post("/api/auth/password/forgot", json={"email": user.email})
        link = stub_mail_port().sent[-1]["link"]
        token = link.split("reset=", 1)[1]
        res = self.client.post(
            "/api/auth/password/reset",
            json={"token": token, "password": "newsecret"},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(set(res.json().keys()), {"detail"})
        self.db.refresh(user)
        self.assertTrue(user.mfa_enabled)
        login = self.client.post(
            "/api/auth/login",
            json={"email": user.email, "password": "newsecret"},
        )
        self.assertEqual(login.json()["next"], "challenge")

    def test_reset_invalid_token_rejected(self):
        """
        @purpose 無效或過期重設憑證拒絕
        @api POST /api/auth/password/reset -> 400 | 憑證無效或過期
        @given 不存在的 token
        @step POST reset | 400
        @pass detail 為憑證無效或過期
        @story US5.1
        """
        res = self.client.post(
            "/api/auth/password/reset",
            json={"token": "bad", "password": "secret1"},
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("憑證無效或過期", res.json()["detail"])

    def test_reset_token_cannot_be_reused(self):
        """
        @purpose 重設連結用過即失效
        @api POST /api/auth/password/reset -> 400 | 第二次拒絕
        @given 已成功使用過的 token
        @step 再送同一 token | 400
        @pass 第二次失敗
        @story US5.1
        """
        user = self.seed_bound_user()
        self.client.post("/api/auth/password/forgot", json={"email": user.email})
        token = stub_mail_port().sent[-1]["link"].split("reset=", 1)[1]
        first = self.client.post(
            "/api/auth/password/reset",
            json={"token": token, "password": "newsecret"},
        )
        self.assertEqual(first.status_code, 200)
        second = self.client.post(
            "/api/auth/password/reset",
            json={"token": token, "password": "another1"},
        )
        self.assertEqual(second.status_code, 400)

    def test_forgot_over_mail_limit_same_shape(self):
        """
        @purpose 重設寄信達上限後對外仍同一句，不揭露信箱
        @api POST /api/auth/password/forgot -> 200 | 同一句說明
        @given 已綁定信箱已寄過 3 封重設信
        @step 第 4 次申請 | 200 且 detail 與首次相同
        @pass 不回未註冊，形狀仍是 {detail}
        @story US5.1
        """
        user = self.seed_bound_user(email="limit@example.test", username="limituser")
        first = self.client.post("/api/auth/password/forgot", json={"email": user.email})
        self.assertEqual(first.status_code, 200)
        for _ in range(2):
            self.client.post("/api/auth/password/forgot", json={"email": user.email})
        fourth = self.client.post("/api/auth/password/forgot", json={"email": user.email})
        self.assertEqual(fourth.status_code, 200)
        self.assertEqual(set(fourth.json().keys()), {"detail"})
        self.assertEqual(fourth.json()["detail"], first.json()["detail"])
        unknown = self.client.post(
            "/api/auth/password/forgot", json={"email": "nobody-limit@example.test"}
        )
        self.assertEqual(unknown.status_code, 200)
        self.assertEqual(unknown.json()["detail"], first.json()["detail"])
