"""身分轉接與寄信埠：stub、逾時設定、啟動環境檢查。"""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from services.identity_adapter import (
    EXTERNAL_TIMEOUT_SEC,
    configure_auth_env,
    reset_stub_identity,
    stub_identity_adapter,
)
from services.mail_port import reset_stub_mail, stub_mail_port
from tests.email_mfa_support import ensure_test_env


class IdentityAdapterTest(unittest.TestCase):
    def setUp(self):
        ensure_test_env()
        reset_stub_identity()
        reset_stub_mail()

    def test_external_timeout_is_five_seconds(self):
        """
        @purpose 外部身分呼叫逾時上界固定為 5 秒且不自動重試
        @given HttpIdentityAdapter 常數 EXTERNAL_TIMEOUT_SEC
        @step 讀取常數 | 值為 5.0
        @pass EXTERNAL_TIMEOUT_SEC == 5.0
        @story US2.2
        """
        self.assertEqual(EXTERNAL_TIMEOUT_SEC, 5.0)

    def test_stub_totp_accepts_only_fixed_code(self):
        """
        @purpose stub 轉接只承認固定 TOTP，錯誤碼回傳失敗
        @given stub 身分埠
        @step verify_totp 送 123456 | True
        @step verify_totp 送 000000 | False
        @pass 成功與失敗可區分
        @story US3.2
        """
        adapter = stub_identity_adapter()
        self.assertTrue(adapter.verify_totp("u1", "123456"))
        self.assertFalse(adapter.verify_totp("u1", "000000"))

    def test_stub_mail_records_without_network(self):
        """
        @purpose CI 與單元測試寄信走 stub，不對外連線
        @api POST /api/auth/register -> 200 | stub 寄驗證信
        @given StubMailPort
        @step send_verify_email | sent 長度 1 且 purpose 為 verify_email
        @pass stub 記錄寄出
        @story US1.1
        """
        stub_mail_port().send_verify_email("a@example.test", "http://localhost:5173/login?verify=x")
        self.assertEqual(len(stub_mail_port().sent), 1)
        self.assertEqual(stub_mail_port().sent[0]["purpose"], "verify_email")

    def test_stub_mail_failure_raises(self):
        """
        @purpose 寄信失敗不得假裝已寄出
        @given stub 下一次寄信失敗
        @step send_verify_email | 拋 MailSendError
        @pass 例外型別正確且 sent 仍空
        @story US1.1
        """
        from services.mail_port import MailSendError

        port = stub_mail_port()
        port.fail_next = True
        with self.assertRaises(MailSendError):
            port.send_verify_email("a@example.test", "link")
        self.assertEqual(port.sent, [])

    def test_non_local_missing_supabase_url_fails_startup(self):
        """
        @purpose 非 local 缺必要鍵時啟動失敗並指出鍵名
        @given APP_ENV=staging 且未設 SUPABASE_URL
        @step configure_auth_env | RuntimeError 含 SUPABASE_URL
        @pass 錯誤訊息點名缺的鍵
        @story US2.1
        """
        with patch.dict(os.environ, {"APP_ENV": "staging"}, clear=False):
            os.environ.pop("SUPABASE_URL", None)
            os.environ.pop("SUPABASE_SERVICE_ROLE_KEY", None)
            with self.assertRaises(RuntimeError) as ctx:
                configure_auth_env()
        self.assertIn("SUPABASE_URL", str(ctx.exception))

    def test_local_env_skips_required_auth_keys(self):
        """
        @purpose local／test 允許 stub，不因缺 Supabase 鍵拒絕啟動
        @given APP_ENV=test
        @step configure_auth_env | 不拋例外
        @pass 函式返回 None
        @story US3.3
        """
        with patch.dict(os.environ, {"APP_ENV": "test"}, clear=False):
            self.assertIsNone(configure_auth_env())

    def test_google_cancel_code_rejected_by_stub(self):
        """
        @purpose Google 取消碼不得換成已驗證身分
        @given stub exchange_google
        @step code=cancel | IdentityError
        @pass 拋錯
        @story US2.2
        """
        from services.identity_adapter import IdentityError

        with self.assertRaises(IdentityError):
            stub_identity_adapter().exchange_google("cancel", "http://localhost")

    def test_http_enroll_rewrites_localhost_issuer(self):
        """
        @purpose 真實身分轉接不得把 Supabase Site URL 的 localhost 寫進驗證器標籤
        @given HttpIdentityAdapter 模擬 Supabase 回傳 issuer=localhost 的 otpauth 與 QR
        @step enroll_totp | otpauth_url 含 issuer=Cloud-360，不含 localhost，qr_svg 空白
        @pass 驗證器發行者固定為 Cloud-360，密鑰仍是身分服務核發值
        @story US3.1
        @note 回歸：Supabase TOTP URI 預設用 Site URL，本機 Site URL 是 http://localhost:5173，
              掃描後 Authenticator 會顯示 localhost。既有自動化只走 stub，stub 本來就寫 Cloud-360。
        """
        from services.identity_adapter import HttpIdentityAdapter

        adapter = HttpIdentityAdapter("https://example.supabase.co", "service-key", "anon-key")
        adapter._remember_session("uid-issuer", "user-token")

        def fake_request(method, path, **kwargs):
            if method == "GET" and path.endswith("/factors"):
                return []
            if method == "POST" and path == "/auth/v1/factors":
                return {
                    "id": "factor-1",
                    "totp": {
                        "secret": "TESTSECRET",
                        "uri": "otpauth://totp/localhost:user@example.test?secret=TESTSECRET&issuer=localhost",
                        "qr_code": "<svg></svg>",
                    },
                }
            raise AssertionError(f"{method} {path}")

        adapter._request = fake_request
        enrolled = adapter.enroll_totp("uid-issuer", "user@example.test")
        self.assertEqual(enrolled.secret, "TESTSECRET")
        self.assertIn("issuer=Cloud-360", enrolled.otpauth_url)
        self.assertIn("Cloud-360:user@example.test", enrolled.otpauth_url)
        self.assertNotIn("localhost", enrolled.otpauth_url)
        self.assertEqual(enrolled.qr_svg, "")

    def test_http_has_verified_totp_reads_admin_factors(self):
        """
        @purpose 真實身分轉接能看出使用者是否已有已驗證 TOTP
        @given HttpIdentityAdapter 攔截 admin factors
        @step 回傳 verified totp | has_verified_totp 為 True
        @step 只回傳 unverified totp | has_verified_totp 為 False
        @pass 已驗證與未驗證可區分
        @story US3.1
        """
        from services.identity_adapter import HttpIdentityAdapter

        adapter = HttpIdentityAdapter("https://example.supabase.co", "service-key", "anon-key")

        def verified_request(method, path, **kwargs):
            if method == "GET" and path.endswith("/factors"):
                return [{"id": "f1", "factor_type": "totp", "status": "verified"}]
            raise AssertionError(f"{method} {path}")

        adapter._request = verified_request
        self.assertTrue(adapter.has_verified_totp("uid-bound"))

        def unverified_request(method, path, **kwargs):
            if method == "GET" and path.endswith("/factors"):
                return [{"id": "f2", "factor_type": "totp", "status": "unverified"}]
            raise AssertionError(f"{method} {path}")

        adapter._request = unverified_request
        self.assertFalse(adapter.has_verified_totp("uid-bound"))

    def test_http_send_auth_email_puts_redirect_in_query(self):
        """
        @purpose 驗證信與重設信必須把 Cloud-360 回呼放在 GoTrue 的 redirect_to query
        @given HttpIdentityAdapter 攔截 _request
        @step send_auth_email verify_email | POST /auth/v1/magiclink，params.redirect_to 為完整驗證連結
        @step send_auth_email reset_password | POST /auth/v1/recover，params.redirect_to 為完整重設連結
        @pass JSON body 不含 redirect_to；兩封信的回呼都不是 Site URL 根路徑
        @story US1.1
        @note 回歸：redirect_to 寫在 JSON body 時 GoTrue 會忽略，信件連結退回 Site URL
              http://localhost:5173，使用者點進去沒有 verify／reset token。
        """
        from services.identity_adapter import HttpIdentityAdapter

        adapter = HttpIdentityAdapter("https://example.supabase.co", "service-key", "anon-key")
        calls = []

        def fake_request(method, path, **kwargs):
            calls.append({"method": method, "path": path, **kwargs})
            return {}

        adapter._request = fake_request
        verify_link = "http://localhost:5173/login?verify=token-1"
        reset_link = "http://localhost:5173/login?reset=token-2"
        adapter.send_auth_email("user@example.test", "verify_email", verify_link)
        adapter.send_auth_email("user@example.test", "reset_password", reset_link)

        self.assertEqual(calls[0]["path"], "/auth/v1/magiclink")
        self.assertEqual(calls[0]["params"], {"redirect_to": verify_link})
        self.assertEqual(calls[0]["json"], {"email": "user@example.test"})
        self.assertNotIn("redirect_to", calls[0]["json"])
        self.assertEqual(calls[1]["path"], "/auth/v1/recover")
        self.assertEqual(calls[1]["params"], {"redirect_to": reset_link})
        self.assertEqual(calls[1]["json"], {"email": "user@example.test"})

    def test_http_establish_mailbox_session_verifies_generated_link(self):
        """
        @purpose 信箱驗證通過後必須建立使用者權杖，否則無法開始綁定驗證器
        @given HttpIdentityAdapter 攔截 _request
        @step establish_mailbox_session | 確認信箱、產生 magiclink hash、verify 換權杖
        @pass 依序呼叫 admin confirm、generate_link、verify；之後 snapshot 有 access_token
        @story US1.1
        @regression 點驗證連結後進入綁定頁，POST /api/auth/mfa/enroll 回 503，畫面顯示登入狀態已失效，請重新登入
        """
        from services.identity_adapter import HttpIdentityAdapter

        adapter = HttpIdentityAdapter("https://example.supabase.co", "service-key", "anon-key")
        calls = []

        def fake_request(method, path, **kwargs):
            calls.append({"method": method, "path": path, **kwargs})
            if path == "/auth/v1/admin/generate_link":
                return {"hashed_token": "hash-1"}
            if path == "/auth/v1/verify":
                return {
                    "access_token": "access-1",
                    "refresh_token": "refresh-1",
                    "user": {"id": "uid-1"},
                }
            return {}

        adapter._request = fake_request
        adapter.establish_mailbox_session("user@example.test", "uid-1")
        self.assertEqual(calls[0]["path"], "/auth/v1/admin/users/uid-1")
        self.assertEqual(calls[0]["json"], {"email_confirm": True})
        self.assertEqual(calls[1]["path"], "/auth/v1/admin/generate_link")
        self.assertEqual(calls[1]["json"], {"type": "magiclink", "email": "user@example.test"})
        self.assertEqual(calls[2]["path"], "/auth/v1/verify")
        self.assertEqual(calls[2]["json"], {"type": "magiclink", "token_hash": "hash-1"})
        self.assertEqual(adapter.snapshot_session("uid-1")["access_token"], "access-1")
