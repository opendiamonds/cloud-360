"""恢復碼一次性消耗。"""

from __future__ import annotations

import unittest

from models import RecoveryCode
from tests.email_mfa_support import EmailMfaHarness, LOGIN_RESPONSE_FIELDS


class RecoveryCodeTest(EmailMfaHarness, unittest.TestCase):
    def _login_challenge(self):
        user = self.seed_bound_user()
        res = self.client.post(
            "/api/auth/login",
            json={"email": "bound@example.test", "password": "secret1"},
        )
        return user, res.json()["challenge_id"]

    def test_unused_recovery_code_issues_session(self):
        """
        @purpose 一枚未使用恢復碼效力等同一次成功 TOTP
        @api POST /api/auth/mfa/challenge -> 200 | next=session
        @given 未使用恢復碼
        @step 提交 recovery_code | 200
        @pass session 欄位齊全且該枚 used_at 有值
        @story US3.2
        """
        user, cid = self._login_challenge()
        raw = "aabbccddeeff00112233"
        self.add_recovery(user, raw)
        res = self.client.post(
            "/api/auth/mfa/challenge",
            json={"challenge_id": cid, "recovery_code": raw},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(set(res.json().keys()), LOGIN_RESPONSE_FIELDS)
        self.assertEqual(res.json()["next"], "session")
        self.assertTrue(res.json()["access_token"])
        row = self.db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id).first()
        self.assertIsNotNone(row.used_at)

    def test_used_recovery_code_rejected(self):
        """
        @purpose 已使用恢復碼拒絕並留在同一挑戰
        @api POST /api/auth/mfa/challenge -> 401 | 驗證碼不正確或已過期
        @given 已使用的恢復碼
        @step 再提交同一碼 | 401
        @pass 不發 session
        @story US5.2
        """
        user, cid = self._login_challenge()
        raw = "aabbccddeeff00112233"
        self.add_recovery(user, raw, used=True)
        res = self.client.post(
            "/api/auth/mfa/challenge",
            json={"challenge_id": cid, "recovery_code": raw},
        )
        self.assertEqual(res.status_code, 401)

    def test_recovery_code_cannot_be_reused_after_success(self):
        """
        @purpose 恢復碼成功後立即失效
        @api POST /api/auth/mfa/challenge -> 401 | 第二次拒絕
        @given 同一枚碼已成功用過
        @step 新挑戰再提交該碼 | 401
        @pass 第二次失敗
        @story US3.2
        """
        user, cid = self._login_challenge()
        raw = "11223344556677889900"
        self.add_recovery(user, raw)
        first = self.client.post(
            "/api/auth/mfa/challenge",
            json={"challenge_id": cid, "recovery_code": raw},
        )
        self.assertEqual(first.status_code, 200)
        again = self.client.post(
            "/api/auth/login",
            json={"email": "bound@example.test", "password": "secret1"},
        )
        second = self.client.post(
            "/api/auth/mfa/challenge",
            json={"challenge_id": again.json()["challenge_id"], "recovery_code": raw},
        )
        self.assertEqual(second.status_code, 401)

    def test_wrong_recovery_code_rejected(self):
        """
        @purpose 不相符恢復碼拒絕
        @api POST /api/auth/mfa/challenge -> 401 | 驗證碼不正確或已過期
        @given 使用者有另一枚未使用碼
        @step 提交錯誤原文 | 401
        @pass used_at 仍空
        @story US3.2
        """
        user, cid = self._login_challenge()
        self.add_recovery(user, "correctcode00000001")
        res = self.client.post(
            "/api/auth/mfa/challenge",
            json={"challenge_id": cid, "recovery_code": "wrongcode000000000"},
        )
        self.assertEqual(res.status_code, 401)
        row = self.db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id).first()
        self.assertIsNone(row.used_at)

    def test_recovery_hashes_are_not_plaintext(self):
        """
        @purpose 本系統只保存恢復碼雜湊
        @given 綁定確認產生的恢復碼
        @step 讀 recovery_codes.code_hash | 不是原文且以 bcrypt 開頭
        @pass 資料庫沒有原文
        @story US3.1
        """
        user = self.seed_bound_user(mfa_enabled=False, username="hashme", email="hashme@example.test")
        login = self.client.post(
            "/api/auth/login", json={"email": user.email, "password": "secret1"}
        )
        cid = login.json()["challenge_id"]
        self.client.post("/api/auth/mfa/enroll", json={"challenge_id": cid})
        confirm = self.client.post(
            "/api/auth/mfa/enroll/confirm",
            json={"challenge_id": cid, "totp": "123456"},
        )
        raw = confirm.json()["recovery_codes"][0]
        rows = self.db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id).all()
        self.assertEqual(len(rows), 10)
        self.assertTrue(all(r.code_hash != raw for r in rows))
        self.assertTrue(all(r.code_hash.startswith("$2") for r in rows))
