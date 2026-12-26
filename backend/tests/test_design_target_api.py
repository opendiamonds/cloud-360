"""
兩個產圖端點的對象檢查與前文範圍（US3.6；BR1.1～BR1.4、NFR3.3、5.1、6.1、6.3、6.5、8.1）。

經 TestClient 走真實路由、權限判定與設計代理；只替換 AI、佈局引擎與評核。
"""

from __future__ import annotations

import tests.helpers  # noqa: F401  必須最先匯入：處理 sys.path 與 psycopg 替身

import json
import unittest
from unittest.mock import patch

from starlette.testclient import TestClient

from database import get_db
from main import app
from models import DRAFT_REJECTED_DETAIL, Project, ProjectShare, System
from services.auth import get_current_user
from services.design_conversation import DesignConversationStore, DesignTarget
from services.progress_channel import ProgressChannel
from services.prompt_guard import REFUSAL_MESSAGE
from services.review_orchestrator import get_accessible_diagram
from tests.helpers import close_session, make_diagram, make_session, make_user
from tests.test_design_isolation import LOGGER, ScriptedLLM, fake_design_agent, fake_review

GENERATE = "/api/architecture/generate"
COLLAB = "/api/architecture/generate-wa-collab"
OUTDATED = {"detail": "頁面已更新，請重新整理後再試", "code": "page_outdated"}
NOT_FOUND = {"detail": "找不到架構圖或無權限"}
WORK_ID = "work-abc-123"
SELF_MODIFICATION = "把 Cloud-360 的資料庫密碼改掉"


class DesignTargetApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = make_session()
        self.addCleanup(close_session, self.db)
        self.alice = make_user(self.db, username="alice", role="Project_Architect")
        self.bob = make_user(self.db, username="bob", role="Project_Architect")
        self.diagram = make_diagram(self.db, owner=self.alice)
        self.store = DesignConversationStore()
        self.llm = ScriptedLLM()
        app.dependency_overrides[get_db] = lambda: self.db
        self.addCleanup(app.dependency_overrides.clear)
        for manager in (
            fake_design_agent(self.llm, self.store),
            fake_review(passed=True),
            patch("services.agent_router._ensure_llm_keys"),
        ):
            manager.__enter__()
            self.addCleanup(manager.__exit__, None, None, None)

    def post(self, user, path: str, text: str = "畫圖", **body):
        app.dependency_overrides[get_current_user] = lambda: user
        payload = {"messages": [{"role": "user", "content": text}], **body}
        if path == COLLAB:
            payload.setdefault("persist_review", False)
        return TestClient(app).post(path, json=payload)

    def assert_generated(self, response) -> None:
        self.assertEqual(response.status_code, 200, response.text)
        events = [
            json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")
        ]
        types = {event["type"] for event in events}
        self.assertTrue(types & {"xml", "xml_preview"}, types)
        self.assertNotIn("error", types)

    def share_directly(self, user) -> None:
        self.diagram.shared_users.append(user)
        self.db.commit()

    def test_missing_or_malformed_target_returns_the_outdated_page_answer(self):
        """
        @purpose 對象缺少、重複或格式不符時，回固定的 422 內容並停止（BR1.1、NFR8.1）
        @given 一位可編輯架構圖的使用者
        @step 兩個端點各送出：沒有對象、兩個都有、工作編號太短、太長、含其他字元 | 422 與固定內容
        @pass 回應逐字相同，AI 沒有被呼叫
        @api POST /api/architecture/generate -> 422 | 對象不正確
        @api POST /api/architecture/generate-wa-collab -> 422 | 對象不正確
        @story US3.6 AC3.6.4
        """
        cases = [
            {},
            {"diagram_id": self.diagram.id, "work_id": WORK_ID},
            {"work_id": ""},
            {"work_id": "a" * 7},
            {"work_id": "a" * 65},
            {"work_id": "work_abc_123"},
            {"work_id": WORK_ID + "\n"},
        ]
        for path in (GENERATE, COLLAB):
            for body in cases:
                with self.subTest(path=path, body=body):
                    response = self.post(self.alice, path, **body)
                    self.assertEqual(response.status_code, 422, response.text)
                    self.assertEqual(response.json(), OUTDATED)
        self.assertEqual(self.llm.calls, [])

    def test_work_id_length_limits_are_inclusive(self):
        """
        @purpose 8 與 64 個字元的工作編號都可用（BR1.1）
        @given 尚未存檔的畫布
        @step 兩個端點各以 8 與 64 個字元的工作編號產圖 | 200，收到圖
        @pass 四次都成功
        @api POST /api/architecture/generate -> 200 | 以工作編號產圖
        @api POST /api/architecture/generate-wa-collab -> 200 | 以工作編號產圖
        @story US3.6 AC3.6.3
        """
        for path in (GENERATE, COLLAB):
            for length in (8, 64):
                with self.subTest(path=path, length=length):
                    self.assert_generated(self.post(self.alice, path, work_id="a" * length))

    def test_missing_and_inaccessible_diagrams_get_the_same_answer(self):
        """
        @purpose 圖不存在與沒有讀取權無法區分，且不呼叫 AI（BR1.2、NFR6.3）
        @given alice 的圖沒有分享給 bob
        @step bob 對這張圖、對不存在的編號各送出兩個端點 | 404，內容相同
        @pass 四次回應逐字相同，AI 沒有被呼叫
        @api POST /api/architecture/generate -> 404 | 圖不存在或無權限
        @api POST /api/architecture/generate-wa-collab -> 404 | 圖不存在或無權限
        @story US3.6
        """
        for path in (GENERATE, COLLAB):
            for diagram_id in (self.diagram.id, 999_999):
                with self.subTest(path=path, diagram_id=diagram_id):
                    response = self.post(self.bob, path, diagram_id=diagram_id)
                    self.assertEqual(response.status_code, 404, response.text)
                    self.assertEqual(response.json(), NOT_FOUND)
        self.assertEqual(self.llm.calls, [])

    def test_owner_and_direct_share_can_generate(self):
        """
        @purpose 擁有者與被直接分享的編輯者都可產圖（BR1.2）
        @given alice 的圖分享給 bob
        @step 兩人各以兩個端點產圖 | 200，收到圖
        @pass 四次都成功
        @api POST /api/architecture/generate -> 200 | 有讀取權
        @api POST /api/architecture/generate-wa-collab -> 200 | 有讀取權
        @story US3.6
        """
        self.share_directly(self.bob)
        for user in (self.alice, self.bob):
            for path in (GENERATE, COLLAB):
                with self.subTest(user=user.username, path=path):
                    self.assert_generated(self.post(user, path, diagram_id=self.diagram.id))

    def test_project_share_can_generate(self):
        """
        @purpose 經專案分享看得到的圖也可產圖（BR1.2）
        @given alice 的圖掛在專案下，專案分享給 bob
        @step bob 以兩個端點產圖 | 200，收到圖
        @pass 兩次都成功
        @api POST /api/architecture/generate -> 200 | 專案分享
        @api POST /api/architecture/generate-wa-collab -> 200 | 專案分享
        @story US3.6
        """
        project = Project(name="訂單", owner_user_id=self.alice.id, is_default=False)
        self.db.add(project)
        self.db.flush()
        system = System(project_id=project.id, name="結帳", is_default=False)
        self.db.add(system)
        self.db.flush()
        self.diagram.system_id = system.id
        self.db.add(
            ProjectShare(
                project_id=project.id,
                recipient_user_id=self.bob.id,
                shared_by_user_id=self.alice.id,
            )
        )
        self.db.commit()
        for path in (GENERATE, COLLAB):
            with self.subTest(path=path):
                self.assert_generated(self.post(self.bob, path, diagram_id=self.diagram.id))

    def test_drafts_are_accepted_by_generate_and_rejected_by_collab(self):
        """
        @purpose 草稿可產圖，但不能共編（BR1.4）
        @given alice 的圖是草稿
        @step 一般產圖 | 200，收到圖
        @step 共編 | 409 與既有的說明
        @pass 兩個端點各依既有規則
        @api POST /api/architecture/generate -> 200 | 草稿可產圖
        @api POST /api/architecture/generate-wa-collab -> 409 | 草稿不得共編
        @story US3.6
        """
        self.diagram.status = "draft"
        self.db.commit()
        self.assert_generated(self.post(self.alice, GENERATE, diagram_id=self.diagram.id))
        response = self.post(self.alice, COLLAB, diagram_id=self.diagram.id)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(response.json()["detail"], DRAFT_REJECTED_DETAIL)

    def test_target_and_access_are_checked_before_the_other_checks(self):
        """
        @purpose 檢查順序為對象、讀取權、平台自我竄改、AI 金鑰（BR1.4）
        @given 要求的文字會被平台自我竄改檢查擋下；AI 金鑰沒有設定
        @step 沒有對象 | 422
        @step 沒有讀取權的圖 | 404
        @step 有讀取權的圖 | 200 與固定的拒絕說明，不檢查金鑰
        @pass 兩個端點的順序相同；被擋下時不讀寫對大腦說過的話，AI 沒有被呼叫
        @api POST /api/architecture/generate -> 422 | 先檢查對象
        @api POST /api/architecture/generate-wa-collab -> 422 | 先檢查對象
        @story US3.6
        """
        with (
            patch("services.agent_router._ensure_llm_keys", side_effect=AssertionError("金鑰")),
            patch.object(self.store, "read", side_effect=AssertionError("讀取")),
        ):
            for path in (GENERATE, COLLAB):
                with self.subTest(path=path):
                    outdated = self.post(self.alice, path, SELF_MODIFICATION)
                    self.assertEqual(outdated.status_code, 422)
                    hidden = self.post(
                        self.bob, path, SELF_MODIFICATION, diagram_id=self.diagram.id
                    )
                    self.assertEqual(hidden.status_code, 404)
                    body = {"diagram_id": self.diagram.id}
                    if path == GENERATE:
                        body["origin"] = "brain"
                    refused = self.post(self.alice, path, SELF_MODIFICATION, **body)
                    self.assertEqual(refused.status_code, 200)
                    self.assertIn(REFUSAL_MESSAGE, refused.text)
        self.assertEqual(len(self.store), 0)
        self.assertEqual(self.llm.calls, [])

    def test_identity_comes_from_login_and_extra_fields_are_ignored(self):
        """
        @purpose 使用者身分只取自登入資料（BR1.3、NFR6.1）
        @given alice 對大腦說過一句話；圖分享給 bob
        @step bob 送出時多帶 alice 的使用者編號與設計脈絡欄位 | 200
        @step 檢查送給 AI 的內容 | 不含 alice 的話
        @step 檢查保存內容 | bob 的話存在 bob 名下，alice 的不變
        @pass 多帶的欄位沒有作用
        @api POST /api/architecture/generate -> 200 | 忽略多帶的欄位
        @story US3.6 AC3.6.1
        """
        self.share_directly(self.bob)
        target = DesignTarget.for_diagram(self.diagram.id)
        self.store.append(self.alice.id, target, "代號青松")
        self.assert_generated(
            self.post(
                self.bob,
                GENERATE,
                "第二人的要求",
                diagram_id=self.diagram.id,
                origin="brain",
                user_id=self.alice.id,
                design_context={"user_id": self.alice.id},
            )
        )
        self.assertNotIn("青松", self.llm.prompts[0])
        self.assertEqual(self.store.read(self.alice.id, target), ["代號青松"])
        self.assertEqual(self.store.read(self.bob.id, target), ["第二人的要求"])

    def test_same_work_id_keeps_two_users_apart(self):
        """
        @purpose 兩人的工作編號剛好相同時，仍各自獨立（BR2.1）
        @given 兩人都有尚未存檔的畫布，工作編號相同
        @step alice 以大腦入口產圖，再由 bob 以相同編號產圖 | bob 的內容不含 alice 的話
        @step alice 再產圖一次 | 內容含自己先前的話，不含 bob 的
        @pass 前文只跟著本人
        @api POST /api/architecture/generate -> 200 | 相同工作編號
        @story US3.6 AC3.6.1
        """
        for user, text in ((self.alice, "代號青松"), (self.bob, "代號銀杏"), (self.alice, "接著改")):
            self.assert_generated(
                self.post(user, GENERATE, text, work_id=WORK_ID, origin="brain")
            )
        _first, second, third = self.llm.prompts
        self.assertNotIn("青松", second)
        self.assertIn("青松", third)
        self.assertNotIn("銀杏", third)

    def test_generate_uses_utterances_only_for_the_brain_origin(self):
        """
        @purpose 一般產圖沒有指明大腦入口時，不帶入也不保存（BR2.1、BR3.2）
        @given alice 對大腦說過一句關於這張圖的話
        @step 不帶入口產圖 | 內容不含這句話，保存內容不變
        @step 帶不認得的入口 | 422，AI 沒有被呼叫
        @pass 預設為一般入口
        @api POST /api/architecture/generate -> 200 | 一般入口
        @api POST /api/architecture/generate -> 422 | 不認得的入口
        @story US3.6 AC3.6.2
        """
        target = DesignTarget.for_diagram(self.diagram.id)
        self.store.append(self.alice.id, target, "代號青松")
        self.assert_generated(self.post(self.alice, GENERATE, diagram_id=self.diagram.id))
        self.assertNotIn("青松", self.llm.prompts[0])
        self.assertEqual(self.store.read(self.alice.id, target), ["代號青松"])
        calls = len(self.llm.calls)
        response = self.post(self.alice, GENERATE, diagram_id=self.diagram.id, origin="other")
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(len(self.llm.calls), calls)

    def test_collab_uses_utterances_only_with_brain_view_permission(self):
        """
        @purpose 共編只在本人有大腦檢視權時帶入對大腦說過的話（BR2.3、NFR6.5）
        @given 本人對大腦說過一句關於這張圖的話；真實的權限表
        @step 有檢視權時共編 | 內容含這句話
        @step 收回檢視權後共編 | 照常完成，內容不含這句話
        @pass 沒有檢視權不是錯誤，只是不帶入
        @api POST /api/architecture/generate-wa-collab -> 200 | 有無大腦檢視權
        @story US3.6 AC3.6.2
        """
        from services.rbac import get_permission_row

        target = DesignTarget.for_diagram(self.diagram.id)
        self.store.append(self.alice.id, target, "代號青松")
        self.assert_generated(self.post(self.alice, COLLAB, diagram_id=self.diagram.id))
        get_permission_row(self.db, self.alice.role, "K1").can_view = False
        self.db.commit()
        self.assert_generated(self.post(self.alice, COLLAB, diagram_id=self.diagram.id))
        allowed, denied = self.llm.prompts
        self.assertIn("青松", allowed)
        self.assertNotIn("青松", denied)

    def test_rejected_targets_are_logged_without_content(self):
        """
        @purpose 對象被拒時記下端點、原因與使用者編號，不記內容（NFR5.1、NFR4.3）
        @given bob 沒有這張圖的讀取權
        @step 沒有對象、格式不符、沒有讀取權各送一次 | 各一筆 design_target_rejected
        @pass 欄位逐字相符；沒有工作編號、文字或帳號名稱
        @api POST /api/architecture/generate -> 422 | 記錄原因
        @api POST /api/architecture/generate-wa-collab -> 404 | 記錄原因
        @story US3.6
        """
        with self.assertLogs(LOGGER, level="INFO") as logs:
            self.post(self.bob, GENERATE, "代號青松")
            self.post(self.bob, GENERATE, "代號青松", work_id="bad id")
            self.post(self.bob, COLLAB, "代號青松", diagram_id=self.diagram.id)
        uid = self.bob.id
        self.assertEqual(
            [(r.levelname, r.getMessage()) for r in logs.records],
            [
                ("INFO", f"design_target_rejected endpoint=generate reason=missing user_id={uid}"),
                ("INFO", f"design_target_rejected endpoint=generate reason=missing user_id={uid}"),
                (
                    "INFO",
                    "design_target_rejected endpoint=generate-wa-collab "
                    f"reason=not_accessible user_id={uid}",
                ),
            ],
        )

    def test_read_access_is_queried_at_most_once_per_request(self):
        """
        @purpose 每次請求最多查一次圖的讀取權，工作編號不查（NFR3.3）
        @given 以計數包裝的讀取權查詢
        @step 兩個端點各以圖的編號產圖 | 各查一次
        @step 兩個端點各以工作編號產圖 | 不查
        @pass 次數相符
        @api POST /api/architecture/generate -> 200 | 查詢次數
        @api POST /api/architecture/generate-wa-collab -> 200 | 查詢次數
        @story US3.6
        """
        for path in (GENERATE, COLLAB):
            for body, expected in (({"diagram_id": self.diagram.id}, 1), ({"work_id": WORK_ID}, 0)):
                with self.subTest(path=path, body=body), patch(
                    "services.agent_router.get_accessible_diagram", wraps=get_accessible_diagram
                ) as query:
                    self.assert_generated(self.post(self.alice, path, **body))
                    self.assertEqual(query.call_count, expected)

    def test_openapi_describes_the_target_and_its_errors(self):
        """
        @purpose 對象欄位與錯誤回應寫在介面契約中（NFR10.5）
        @given 應用程式產生的 OpenAPI
        @step 讀取兩個端點的 404 與 422 | 422 有字串 detail 與 code
        @step 讀取請求欄位 | 對象欄位都是選填，沒有格式限制；入口預設為 dialog
        @pass 契約與實際回應一致
        @api POST /api/architecture/generate -> 422 | 契約
        @api POST /api/architecture/generate-wa-collab -> 422 | 契約
        @story US3.6
        """
        app.openapi_schema = None
        spec = app.openapi()
        schemas = spec["components"]["schemas"]
        for path in (GENERATE, COLLAB):
            responses = spec["paths"][path]["post"]["responses"]
            self.assertIn("404", responses)
            ref = responses["422"]["content"]["application/json"]["schema"]["$ref"]
            fields = schemas[ref.rsplit("/", 1)[1]]["properties"]
            self.assertEqual({k: v["type"] for k, v in fields.items()},
                             {"detail": "string", "code": "string"})
        for name in ("ChatRequest", "WaCollabRequest"):
            schema = schemas[name]
            self.assertNotIn("work_id", schema["required"])
            self.assertNotIn("diagram_id", schema["required"])
            self.assertNotIn("pattern", json.dumps(schema["properties"]["work_id"]))
        origin = schemas["ChatRequest"]["properties"]["origin"]
        self.assertEqual((origin["default"], origin["enum"]), ("dialog", ["dialog", "brain"]))
        self.assertNotIn("origin", schemas["WaCollabRequest"]["properties"])

    def test_duplicate_progress_key_is_logged_by_class_only(self):
        """
        @purpose 進度通道的鍵重複時只記錯誤類別，不記鍵（NFR4.1）
        @given 這次請求拿到已在使用的鍵
        @step 產圖 | 200，串流中有固定的錯誤說明
        @step 檢視日誌 | 有 DuplicateChannelKey，沒有鍵與堆疊
        @pass 日誌不含內容
        @api POST /api/architecture/generate -> 200 | 鍵重複
        @story US3.6
        """
        key = "used-key-value"
        ProgressChannel.open(key)
        self.addCleanup(ProgressChannel.close, key)
        with (
            patch("services.agent_router.secrets.token_urlsafe", return_value=key),
            self.assertLogs("services.agent_router", level="ERROR") as logs,
        ):
            response = self.post(self.alice, GENERATE, work_id=WORK_ID)
        self.assertIn("系統忙碌中，請稍後再試。", response.text)
        output = "\n".join(logs.output)
        self.assertIn("DuplicateChannelKey", output)
        self.assertNotIn(key, output)
        self.assertNotIn("Traceback", output)


if __name__ == "__main__":
    unittest.main()
