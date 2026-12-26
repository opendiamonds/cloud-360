"""第二因子挑戰、綁定與 Google。"""

from __future__ import annotations

import os
import unittest
from urllib.parse import parse_qs, urlparse

from models import AuthChallenge, User
from services.identity_adapter import (
    IdentityError,
    StubIdentityAdapter,
    TotpEnroll,
    reset_stub_identity,
    set_identity_adapter,
    stub_identity_adapter,
)
from tests.email_mfa_support import EmailMfaHarness, LOGIN_RESPONSE_FIELDS
from tests.helpers import make_user


class _SessionBoundStub(StubIdentityAdapter):
    def __init__(self) -> None:
        super().__init__()
        self.sessions: dict[str, str] = {}

    def verify_password(self, email: str, password: str):
        ident = super().verify_password(email, password)
        self.sessions[ident.supabase_user_id] = "session-" + ident.supabase_user_id
        return ident

    def snapshot_session(self, supabase_user_id: str) -> dict:
        token = self.sessions.get(supabase_user_id)
        return {"access_token": token} if token else {}

    def restore_session(self, supabase_user_id: str, snapshot: dict) -> None:
        token = str((snapshot or {}).get("access_token") or "")
        if token:
            self.sessions[supabase_user_id] = token

    def requires_user_session(self) -> bool:
        return True

    def has_user_session(self, supabase_user_id: str) -> bool:
        return bool(self.sessions.get(supabase_user_id))

    def verify_totp(self, supabase_user_id: str, totp: str) -> bool:
        if not self.has_user_session(supabase_user_id):
            raise IdentityError("identity session missing")
        return super().verify_totp(supabase_user_id, totp)


class ChallengeMfaTest(EmailMfaHarness, unittest.TestCase):
    def _challenge_id(self) -> str:
        self.seed_bound_user()
        res = self.client.post(
            "/api/auth/login",
            json={"email": "bound@example.test", "password": "secret1"},
        )
        return res.json()["challenge_id"]

    def test_totp_success_issues_session(self):
        """
        @purpose 正確 TOTP 後才發完整 JWT
        @api POST /api/auth/mfa/challenge -> 200 | next=session
        @given 有效挑戰
        @step 送 totp 123456 | 200
        @pass 欄位含 session 集合且 access_token 非空
        @story US3.2
        """
        cid = self._challenge_id()
        res = self.client.post(
            "/api/auth/mfa/challenge",
            json={"challenge_id": cid, "totp": "123456"},
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(set(body.keys()), LOGIN_RESPONSE_FIELDS)
        self.assertEqual(body["next"], "session")
        self.assertTrue(body["access_token"])

    def test_wrong_totp_stays_on_challenge(self):
        """
        @purpose 錯誤 TOTP 留在同一未逾時挑戰
        @api POST /api/auth/mfa/challenge -> 401 | 驗證碼不正確或已過期
        @given 有效挑戰
        @step 送錯誤 totp | 401
        @pass 挑戰仍 open
        @story US3.2
        """
        cid = self._challenge_id()
        res = self.client.post(
            "/api/auth/mfa/challenge",
            json={"challenge_id": cid, "totp": "000000"},
        )
        self.assertEqual(res.status_code, 401)
        self.assertIn("驗證碼不正確或已過期", res.json()["detail"])
        row = self.db.query(AuthChallenge).filter(AuthChallenge.id == cid).first()
        self.assertEqual(row.status, "open")

    def test_expired_challenge_requires_relogin(self):
        """
        @purpose 挑戰超過 5 分鐘須重新登入
        @api POST /api/auth/mfa/challenge -> 410 | 請重新登入
        @given 已過期挑戰
        @step 送正確 totp | 410
        @pass 不發 session
        @story US3.2
        """
        cid = self._challenge_id()
        self.expire_challenge(cid)
        res = self.client.post(
            "/api/auth/mfa/challenge",
            json={"challenge_id": cid, "totp": "123456"},
        )
        self.assertEqual(res.status_code, 410)

    def test_five_failures_lock_challenge(self):
        """
        @purpose 同一挑戰錯滿 5 次作廢
        @api POST /api/auth/mfa/challenge -> 410 | 第五次失敗後作廢
        @given 有效挑戰
        @step 連續錯誤 5 次 | 最後一次 410
        @pass 挑戰 locked
        @story US3.2
        """
        cid = self._challenge_id()
        last = None
        for _ in range(5):
            last = self.client.post(
                "/api/auth/mfa/challenge",
                json={"challenge_id": cid, "totp": "000000"},
            )
        self.assertEqual(last.status_code, 410)
        row = self.db.query(AuthChallenge).filter(AuthChallenge.id == cid).first()
        self.assertEqual(row.status, "locked")

    def test_enroll_confirm_returns_ten_recovery_codes(self):
        """
        @purpose 一次成功 TOTP 完成綁定後列出 10 枚恢復碼，尚未 session
        @api POST /api/auth/mfa/enroll -> 200 | otpauth_url 的 issuer 為 Cloud-360
        @api POST /api/auth/mfa/enroll/confirm -> 200 | recovery_codes 長度 10
        @given 尚未啟用 MFA 的已驗證帳號
        @step enroll 後 confirm | 200
        @pass mfa_enabled true，回應無 access_token
        @story US3.1
        """
        user = self.seed_bound_user(mfa_enabled=False, username="newbie", email="newbie@example.test")
        login = self.client.post(
            "/api/auth/login",
            json={"email": user.email, "password": "secret1"},
        )
        self.assertEqual(login.json()["next"], "enroll")
        cid = login.json()["challenge_id"]
        start = self.client.post("/api/auth/mfa/enroll", json={"challenge_id": cid})
        self.assertEqual(start.status_code, 200)
        self.assertEqual(
            set(start.json().keys()),
            {"next", "challenge_id", "secret", "otpauth_url", "qr_svg", "mfa_enabled"},
        )
        again = self.client.post("/api/auth/mfa/enroll", json={"challenge_id": cid})
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.json()["secret"], start.json()["secret"])
        self.assertTrue(again.json()["otpauth_url"])
        self.assertIn("issuer=Cloud-360", start.json()["otpauth_url"])
        self.assertNotIn("localhost", start.json()["otpauth_url"])
        confirm = self.client.post(
            "/api/auth/mfa/enroll/confirm",
            json={"challenge_id": cid, "totp": "123456"},
        )
        self.assertEqual(confirm.status_code, 200)
        body = confirm.json()
        self.assertEqual(set(body.keys()), {"next", "challenge_id", "recovery_codes", "mfa_enabled"})
        self.assertEqual(len(body["recovery_codes"]), 10)
        self.assertTrue(all(len(code) >= 20 for code in body["recovery_codes"]))
        ack = self.client.post("/api/auth/mfa/recovery/ack", json={"challenge_id": cid})
        self.assertEqual(ack.status_code, 200)
        self.assertEqual(set(ack.json().keys()), LOGIN_RESPONSE_FIELDS)
        self.assertEqual(ack.json()["next"], "session")
        self.assertTrue(ack.json()["access_token"])

    def test_enroll_rewrites_localhost_issuer_from_identity_service(self):
        """
        @purpose 綁定 API 不得把身分服務回傳的 localhost 發行者交給驗證器
        @api POST /api/auth/mfa/enroll -> 200 | otpauth_url issuer=Cloud-360 且 qr_svg 空白
        @given 身分轉接回傳 issuer=localhost 的 otpauth 與 QR
        @step 開始綁定 | otpauth_url 含 Cloud-360，不含 localhost
        @pass 畫面掃到的 QR 會以 Cloud-360 當驗證器標籤
        @story US3.1
        @note 回歸：真實 Supabase 會把 Site URL localhost 寫進 TOTP URI；先前自動化只打 stub。
        """

        class _LocalhostIssuerStub(StubIdentityAdapter):
            def enroll_totp(self, supabase_user_id: str, email: str) -> TotpEnroll:
                secret = "LOCALSECRET"
                return TotpEnroll(
                    secret=secret,
                    otpauth_url=(
                        f"otpauth://totp/localhost:{email}?secret={secret}&issuer=localhost"
                    ),
                    qr_svg="<svg></svg>",
                )

        user = self.seed_bound_user(
            mfa_enabled=False, username="issueruser", email="issuer@example.test"
        )
        adapter = _LocalhostIssuerStub()
        adapter.users = stub_identity_adapter().users
        set_identity_adapter(adapter)
        login = self.client.post(
            "/api/auth/login",
            json={"email": user.email, "password": "secret1"},
        )
        self.assertEqual(login.json()["next"], "enroll")
        start = self.client.post(
            "/api/auth/mfa/enroll",
            json={"challenge_id": login.json()["challenge_id"]},
        )
        self.assertEqual(start.status_code, 200)
        body = start.json()
        self.assertEqual(body["secret"], "LOCALSECRET")
        self.assertIn("issuer=Cloud-360", body["otpauth_url"])
        self.assertNotIn("localhost", body["otpauth_url"])
        self.assertEqual(body["qr_svg"], "")

    def test_google_cancel_returns_incomplete(self):
        """
        @purpose Google 取消明示未完成
        @api GET /api/auth/google/callback -> 400 | 未完成 Google 登入
        @given Accept application/json
        @step callback error=access_denied | 400
        @pass detail 含未完成 Google 登入
        @story US2.2
        """
        res = self.client.get(
            "/api/auth/google/callback?error=access_denied",
            headers={"Accept": "application/json"},
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("未完成 Google 登入", res.json()["detail"])

    def test_google_start_redirects(self):
        """
        @purpose Google 開始由後端轉送
        @api GET /api/auth/google/start -> 302 | Location 導向授權
        @given stub 轉接
        @step GET google/start | 302
        @pass Location 非空
        @story US2.1
        """
        res = self.client.get("/api/auth/google/start", follow_redirects=False)
        self.assertEqual(res.status_code, 302)
        self.assertTrue(res.headers.get("location"))

    def _google_state(self) -> str:
        start = self.client.get("/api/auth/google/start", follow_redirects=False)
        location = start.headers.get("location") or ""
        state = parse_qs(urlparse(location).query).get("state", [""])[0]
        self.assertTrue(state)
        return state

    def test_local_google_start_goes_to_accounts_google(self):
        """
        @purpose 本機設好 Google 用戶端後，開始登入必須離開本站並前往 Google 帳戶頁
        @api GET /api/auth/google/start -> 302 | Location 主機為 accounts.google.com
        @given APP_ENV=local 且已設 GOOGLE_CLIENT_ID／GOOGLE_CLIENT_SECRET，未強制 stub
        @step GET google/start | 302
        @pass Location 以 https://accounts.google.com/o/oauth2/v2/auth 開頭，且含 client_id 與 redirect_uri
        @story US2.1
        @note 回歸：先前 stub 把 Location 指回本站 callback，畫面直接進入補 username，從未出現 Google 帳戶頁
        """
        previous = {
            key: os.environ.get(key)
            for key in (
                "APP_ENV",
                "AUTH_IDENTITY_STUB",
                "GOOGLE_CLIENT_ID",
                "GOOGLE_CLIENT_SECRET",
                "SUPABASE_URL",
            )
        }
        try:
            os.environ["APP_ENV"] = "local"
            os.environ.pop("AUTH_IDENTITY_STUB", None)
            os.environ.pop("SUPABASE_URL", None)
            os.environ["GOOGLE_CLIENT_ID"] = "cid.apps.googleusercontent.com"
            os.environ["GOOGLE_CLIENT_SECRET"] = "csecret"
            reset_stub_identity()
            res = self.client.get("/api/auth/google/start", follow_redirects=False)
            self.assertEqual(res.status_code, 302)
            location = res.headers.get("location") or ""
            parsed = urlparse(location)
            self.assertEqual(parsed.scheme, "https")
            self.assertEqual(parsed.netloc, "accounts.google.com")
            self.assertEqual(parsed.path, "/o/oauth2/v2/auth")
            query = parse_qs(parsed.query)
            self.assertEqual(query.get("client_id"), ["cid.apps.googleusercontent.com"])
            self.assertTrue(query.get("redirect_uri", [""])[0].endswith("/api/auth/google/callback"))
            self.assertEqual(query.get("response_type"), ["code"])
        finally:
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            reset_stub_identity()

    def test_local_supabase_google_start_leaves_site(self):
        """
        @purpose 本機接上 Supabase 後，Google 開始必須離開本站前往託管身分授權
        @api GET /api/auth/google/start -> 302 | Location 指向 Supabase authorize 且 provider=google
        @given APP_ENV=local 且已設 SUPABASE_URL，未強制 stub
        @step GET google/start | 302
        @pass Location 主機為專案網域、路徑為 /auth/v1/authorize、provider=google，並帶 PKCE code_challenge
        @story US2.1
        """
        previous = {
            key: os.environ.get(key)
            for key in (
                "APP_ENV",
                "AUTH_IDENTITY_STUB",
                "SUPABASE_URL",
                "SUPABASE_SERVICE_ROLE_KEY",
                "SUPABASE_ANON_KEY",
            )
        }
        try:
            os.environ["APP_ENV"] = "local"
            os.environ.pop("AUTH_IDENTITY_STUB", None)
            os.environ["SUPABASE_URL"] = "https://example-project.supabase.co"
            os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "service-role"
            os.environ["SUPABASE_ANON_KEY"] = "anon-key"
            reset_stub_identity()
            res = self.client.get("/api/auth/google/start", follow_redirects=False)
            self.assertEqual(res.status_code, 302)
            parsed = urlparse(res.headers.get("location") or "")
            self.assertEqual(parsed.scheme, "https")
            self.assertEqual(parsed.netloc, "example-project.supabase.co")
            self.assertEqual(parsed.path, "/auth/v1/authorize")
            query = parse_qs(parsed.query)
            self.assertEqual(query.get("provider"), ["google"])
            self.assertTrue(query.get("code_challenge", [""])[0])
            self.assertEqual(query.get("code_challenge_method"), ["s256"])
            self.assertIn("/api/auth/google/callback", query.get("redirect_to", [""])[0])
        finally:
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            reset_stub_identity()

    def test_google_new_account_needs_username(self):
        """
        @purpose Google 新帳號先補 username
        @api GET /api/auth/google/callback -> 200 | next=complete_username
        @given stub 回傳尚未對應的 Google 身分
        @step callback code=ok | 200
        @pass next 為 complete_username
        @story US1.2
        """
        state = self._google_state()
        res = self.client.get(
            f"/api/auth/google/callback?code=ok&state={state}",
            headers={"Accept": "application/json"},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(set(res.json().keys()), {"next", "challenge_id"})
        self.assertEqual(res.json()["next"], "complete_username")
        done = self.client.post(
            "/api/auth/google/complete-username",
            json={"challenge_id": res.json()["challenge_id"], "username": "guser1"},
        )
        self.assertEqual(done.status_code, 200)
        self.assertEqual(set(done.json().keys()), LOGIN_RESPONSE_FIELDS)
        self.assertEqual(done.json()["next"], "enroll")
        user = self.db.query(User).filter(User.username == "guser1").first()
        self.assertEqual(user.authorization_status, "pending")
        self.assertTrue(user.email_verified)

    def test_new_login_supersedes_open_challenge(self):
        """
        @purpose 同一帳號再次通過第一因子時舊挑戰作廢
        @api POST /api/auth/mfa/challenge -> 410 | 舊挑戰須重新登入
        @given 已有一張未完成挑戰
        @step 再次登入取得新挑戰 | 200
        @step 用舊 challenge_id 送正確 totp | 410
        @pass 舊挑戰不再接受
        @story US3.2
        """
        first = self._challenge_id()
        second = self.client.post(
            "/api/auth/login",
            json={"email": "bound@example.test", "password": "secret1"},
        )
        self.assertEqual(second.status_code, 200)
        self.assertNotEqual(second.json()["challenge_id"], first)
        stale = self.client.post(
            "/api/auth/mfa/challenge",
            json={"challenge_id": first, "totp": "123456"},
        )
        self.assertEqual(stale.status_code, 410)

    def test_enroll_confirm_restores_identity_session_after_memory_wipe(self):
        """
        @purpose 後端重載後仍能用挑戰上保存的身分權杖核對 TOTP，不得把正確碼判成錯誤
        @api POST /api/auth/mfa/enroll/confirm -> 200 | recovery_codes 長度 10
        @given 身分轉接需要使用者權杖，且記憶體 session 已被清空
        @step 登入並開始綁定 | 挑戰列保存 identity_access_token
        @step 清空轉接記憶體後送正確 totp | 200
        @pass 綁定完成且回應無 access_token
        @story US3.1
        @note 回歸：後端重載後，驗證器上的正確六位數被畫面拒絕。畫面預設錯誤文字為「驗證碼不正確或已過期」。根因是身分工作階段只放在行程記憶體，重載後核對失敗被對成錯誤碼。既有 stub 測試在同一行程內跑完，重載不會發生，所以自動化層沒抓到這條真實路徑。
        """
        adapter = _SessionBoundStub()
        set_identity_adapter(adapter)
        ident = adapter.create_password_user("reload@example.test", "secret1")
        user = make_user(
            self.db,
            username="reloaduser",
            role="Developer",
            password_hash=None,
            authorization_status="approved",
            is_active=True,
        )
        user.email = "reload@example.test"
        user.email_verified = True
        user.mfa_enabled = False
        user.supabase_user_id = ident.supabase_user_id
        self.db.commit()

        login = self.client.post(
            "/api/auth/login",
            json={"email": user.email, "password": "secret1"},
        )
        self.assertEqual(login.status_code, 200)
        cid = login.json()["challenge_id"]
        start = self.client.post("/api/auth/mfa/enroll", json={"challenge_id": cid})
        self.assertEqual(start.status_code, 200)
        row = self.db.query(AuthChallenge).filter(AuthChallenge.id == cid).first()
        self.assertTrue(row.identity_access_token)

        adapter.sessions.clear()
        confirm = self.client.post(
            "/api/auth/mfa/enroll/confirm",
            json={"challenge_id": cid, "totp": "123 456"},
        )
        self.assertEqual(confirm.status_code, 200)
        self.assertEqual(len(confirm.json()["recovery_codes"]), 10)
        self.assertNotIn("access_token", confirm.json())

    def test_enroll_confirm_missing_identity_session_asks_relogin(self):
        """
        @purpose 遺失身分權杖時不得把正確 TOTP 說成驗證碼錯誤
        @api POST /api/auth/mfa/enroll/confirm -> 503 | 登入狀態已失效，請重新登入
        @given 挑戰未保存身分權杖，且轉接記憶體也沒有 session
        @step enroll confirm | 503
        @pass detail 要求重新登入，failed_attempts 不增加
        @story US3.1
        """
        adapter = _SessionBoundStub()
        set_identity_adapter(adapter)
        ident = adapter.create_password_user("missing@example.test", "secret1")
        user = make_user(
            self.db,
            username="missinguser",
            role="Developer",
            password_hash=None,
            authorization_status="approved",
            is_active=True,
        )
        user.email = "missing@example.test"
        user.email_verified = True
        user.mfa_enabled = False
        user.supabase_user_id = ident.supabase_user_id
        self.db.commit()

        login = self.client.post(
            "/api/auth/login",
            json={"email": user.email, "password": "secret1"},
        )
        cid = login.json()["challenge_id"]
        start = self.client.post("/api/auth/mfa/enroll", json={"challenge_id": cid})
        self.assertEqual(start.status_code, 200)
        row = self.db.query(AuthChallenge).filter(AuthChallenge.id == cid).first()
        row.identity_access_token = None
        row.identity_refresh_token = None
        self.db.commit()
        adapter.sessions.clear()

        confirm = self.client.post(
            "/api/auth/mfa/enroll/confirm",
            json={"challenge_id": cid, "totp": "123456"},
        )
        self.assertEqual(confirm.status_code, 503)
        self.assertIn("請重新登入", confirm.json()["detail"])
        self.db.refresh(row)
        self.assertEqual(int(row.failed_attempts or 0), 0)

    def test_existing_verified_totp_skips_enroll(self):
        """
        @purpose 身分服務上已有已驗證 TOTP 時，本庫即使尚未標記 MFA 也走挑戰而不是再次綁定
        @api POST /api/auth/login -> 200 | next=challenge
        @api POST /api/auth/mfa/challenge -> 200 | next=session
        @given 同一信箱已在共用身分服務綁定 TOTP，但本庫 mfa_enabled 仍為 false
        @step 信箱密碼登入 | 200 且 next=challenge，不得 next=enroll
        @step 送正確 totp | 200 且核發 session，並把 mfa_enabled 標成 true
        @pass 不再呼叫 enroll；畫面不會出現「身分服務暫時無法使用」
        @story US3.2
        @note 回歸：本機與 staging 共用同一個 Supabase 專案。本機綁定後，staging 資料庫沒有 mfa_enabled，
              再次 enroll 會被身分服務拒絕，畫面顯示「身分服務暫時無法使用」。既有測試各自使用乾淨 stub，沒有跨庫已綁定因子。
        """
        user = self.seed_bound_user(
            mfa_enabled=False, username="sharedmfa", email="sharedmfa@example.test"
        )
        stub_identity_adapter().verified_totp_users.add(user.supabase_user_id)
        login = self.client.post(
            "/api/auth/login",
            json={"email": user.email, "password": "secret1"},
        )
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.json()["next"], "challenge")
        cid = login.json()["challenge_id"]
        done = self.client.post(
            "/api/auth/mfa/challenge",
            json={"challenge_id": cid, "totp": "123456"},
        )
        self.assertEqual(done.status_code, 200)
        self.assertEqual(done.json()["next"], "session")
        self.assertTrue(done.json()["access_token"])
        self.db.refresh(user)
        self.assertTrue(user.mfa_enabled)

    def test_enroll_start_redirects_when_totp_already_verified(self):
        """
        @purpose 綁定開始時若發現身分服務已有已驗證 TOTP，改回挑戰而不是 503
        @api POST /api/auth/mfa/enroll -> 200 | next=challenge
        @given 登入當下尚未看到已驗證因子，綁定開始前因子已存在
        @step 登入取得 enroll 挑戰 | next=enroll
        @step 將該身分標成已驗證 TOTP 後呼叫 enroll | 200 且 next=challenge
        @pass 回應不含新密鑰，後續可用挑戰送 TOTP
        @story US3.1
        @note 回歸：staging 上 Gmail 登入後進入綁定頁，POST /api/auth/mfa/enroll 回 503，
              畫面逐字顯示「身分服務暫時無法使用」。根因是共用 Supabase 使用者已有 Cloud-360 TOTP，再次 enroll 被拒。
        """
        user = self.seed_bound_user(
            mfa_enabled=False, username="latebind", email="latebind@example.test"
        )
        login = self.client.post(
            "/api/auth/login",
            json={"email": user.email, "password": "secret1"},
        )
        self.assertEqual(login.json()["next"], "enroll")
        cid = login.json()["challenge_id"]
        stub_identity_adapter().verified_totp_users.add(user.supabase_user_id)
        start = self.client.post("/api/auth/mfa/enroll", json={"challenge_id": cid})
        self.assertEqual(start.status_code, 200)
        body = start.json()
        self.assertEqual(body["next"], "challenge")
        self.assertEqual(body["challenge_id"], cid)
        self.assertEqual(body["secret"], "")
        challenge = self.client.post(
            "/api/auth/mfa/challenge",
            json={"challenge_id": cid, "totp": "123456"},
        )
        self.assertEqual(challenge.status_code, 200)
        self.assertEqual(challenge.json()["next"], "session")

    def test_google_complete_username_uses_existing_totp(self):
        """
        @purpose Google 新帳號若身分服務已綁定 TOTP，補完 username 後走挑戰
        @api POST /api/auth/google/complete-username -> 200 | next=challenge
        @given stub Google 身分已有已驗證 TOTP
        @step callback 後補 username | 200 且 next=challenge
        @pass 不得要求再次掃描綁定
        @story US1.2
        """
        stub_identity_adapter().verified_totp_users.add("stub-google-ok")
        state = self._google_state()
        res = self.client.get(
            f"/api/auth/google/callback?code=ok&state={state}",
            headers={"Accept": "application/json"},
        )
        self.assertEqual(res.status_code, 200)
        done = self.client.post(
            "/api/auth/google/complete-username",
            json={"challenge_id": res.json()["challenge_id"], "username": "gshared1"},
        )
        self.assertEqual(done.status_code, 200)
        self.assertEqual(done.json()["next"], "challenge")
        self.assertTrue(done.json()["challenge_id"])
