"""
@purpose IaC HTTP：D1/D2/D3 授權、缺 diagram_id、HIGH 仍可下載
@api POST /api/iac/generate
@api POST /api/iac/advice
@api POST /api/iac/scan-advice
@api POST /api/iac/scan
@api POST /api/iac/secrets/rewrite
@api GET /api/iac/session
@api GET /api/iac/download
@api GET /api/iac/readiness
@api POST /api/iac/save
@api POST /api/iac/files
@story US6.1 BR1.10
"""

from __future__ import annotations

import io
import json
import unittest
import zipfile
from types import SimpleNamespace
from unittest import mock

import tests.helpers  # noqa: F401  — mock psycopg2 before database/main
from database import get_db
from iac.iac_redact import SECRET_MANAGER_REFERENCE
from iac.iac_session import get_session, reset_session
from iac.iac_types import FileEntry, IacGateError, Resource
from main import app
from models import IacSavedDraft, ProjectShare, System
from services.auth import get_current_user
from services.hierarchy_facade import mint_principal
from services.membership_facade import MembershipFacade
from starlette.testclient import TestClient
from tests.helpers import close_session, make_diagram, make_session, make_user

_GENERATE = "/api/iac/generate"
_SCAN = "/api/iac/scan"
_REWRITE = "/api/iac/secrets/rewrite"
_SESSION = "/api/iac/session"
_DOWNLOAD = "/api/iac/download"
_READINESS = "/api/iac/readiness"
_SAVE = "/api/iac/save"
_FILES = "/api/iac/files"
_READY_XML = '<mxGraphModel><root><mxCell id="2" value="vpc" vertex="1"/></root></mxGraphModel>'
_DRAFT_FIELDS = {"draft_id", "diagram_id", "status", "module_tree", "created_at"}
_FILE_FIELDS = {"path", "content"}


class _IacHttpCase(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.client = TestClient(app)
        self.session = reset_session()
        self.session.agent_invoke = lambda summary: "note"
        self.session.diagram_loader = lambda diagram_id, user, db: [
            Resource("web", "aws", "node")
        ]

        def _db():
            yield self.db

        app.dependency_overrides[get_db] = _db

    def tearDown(self):
        app.dependency_overrides.clear()
        reset_session()
        close_session(self.db)

    def _as(self, role: str, username: str):
        user = make_user(self.db, username=username, role=role)
        app.dependency_overrides[get_current_user] = lambda: user
        return user


class IacHttpTests(_IacHttpCase):
    def test_generate_without_d1_edit_is_403(self):
        """
        @purpose 沒有 D1 edit 時 POST /generate 是 403
        @given Security_Reviewer（D1 只能 view）與合法 diagram_id
        @step POST /api/iac/generate
        @pass status 403
        @api POST /api/iac/generate
        @story US6.1
        """
        self._as("Security_Reviewer", "iac-sec")
        response = self.client.post(_GENERATE, json={"diagram_id": 1})
        self.assertEqual(response.status_code, 403)

    def test_generate_with_d1_edit_returns_draft_fields(self):
        """
        @purpose 有 D1 edit 且 diagram_id 合法時回 200 與草稿欄位集合
        @given Project_Architect 與 stub generator
        @step POST /api/iac/generate
        @pass status 200；body 只有 draft；draft 欄位集合與三個 tf 檔一致
        @api POST /api/iac/generate
        @story US6.1 US2.2
        """
        self._as("Project_Architect", "iac-arch")
        response = self.client.post(_GENERATE, json={"diagram_id": 1})
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(set(body), {"draft"})
        draft = body["draft"]
        self.assertEqual(set(draft), _DRAFT_FIELDS)
        self.assertEqual(draft["status"], "succeeded")
        self.assertEqual(draft["diagram_id"], 1)
        self.assertEqual(set(draft["module_tree"]), {"files"})
        paths = set()
        for entry in draft["module_tree"]["files"]:
            self.assertEqual(set(entry), _FILE_FIELDS)
            paths.add(entry["path"])
        self.assertTrue({"main.tf", "variables.tf", "outputs.tf"} <= paths)

    def test_generate_stream_emits_draft_then_advice(self):
        """
        @purpose 串流先送出本機草稿，再送對該草稿的 AI 說明
        @given Project_Architect；agent 回傳「先回答」，且看得到 main.tf 內容
        @step POST /api/iac/generate，Accept 為 text/event-stream
        @pass progress 早於 main.tf，main.tf 早於「先回答」，agent 只被叫一次
        @api POST /api/iac/generate
        @story US2.1
        """
        calls = []

        def invoke(summary):
            calls.append(summary)
            return "先回答"

        self.session.agent_invoke = invoke
        self._as("Project_Architect", "iac-arch-stream")
        response = self.client.post(
            _GENERATE,
            json={"diagram_id": 1},
            headers={"Accept": "text/event-stream"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("text/event-stream", response.headers["content-type"])
        body = response.text
        self.assertLess(body.find("正在產生 IaC 草稿"), body.find("main.tf"))
        self.assertLess(body.find("main.tf"), body.find("先回答"))
        self.assertEqual(len(calls), 1)
        files = calls[0].get("files") or []
        self.assertIn("main.tf", {item.get("path") for item in files})

    def test_advice_stream_follows_saved_draft(self):
        """
        @purpose JSON 先回草稿，建議改走獨立串流
        @given Project_Architect 已有一份成功草稿
        @step POST /api/iac/generate，再 POST /api/iac/advice
        @pass 草稿回應不含建議文字；建議串流含「先回答」
        @api POST /api/iac/generate
        @api POST /api/iac/advice
        @story US2.1
        """
        self._as("Project_Architect", "iac-arch-advice")
        created = self.client.post(_GENERATE, json={"diagram_id": 1})
        self.assertEqual(created.status_code, 200, created.text)
        self.assertNotIn("先回答", created.text)
        calls = []

        def invoke(summary):
            calls.append(summary)
            return "先回答"

        self.session.agent_invoke = invoke
        response = self.client.post(
            "/api/iac/advice",
            json={"diagram_id": 1},
            headers={"Accept": "text/event-stream"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("text/event-stream", response.headers["content-type"])
        self.assertIn("先回答", response.text)
        self.assertEqual(len(calls), 1)

    def test_scan_advice_uses_the_latest_report_and_is_reloaded(self):
        """
        @purpose 掃描建議讀最新成功報告，並在重啟後從資料庫讀回
        @given Platform_Engineer 已儲存草稿，Checkov 有一項未通過
        @step POST /api/iac/scan-advice，重置記憶體後 GET /api/iac/session
        @pass 串流含「先處理公開存取」；session 的 scan_advice 等於該句
        @api POST /api/iac/scan-advice
        @api GET /api/iac/session
        @story US3.1
        """
        user = self._as("Platform_Engineer", "iac-pe-scan-advice")
        diagram = make_diagram(self.db, owner=user, title="掃描建議")
        created = self.client.post(_GENERATE, json={"diagram_id": diagram.id})
        self.assertEqual(created.status_code, 200, created.text)
        saved = self.client.post("/api/iac/save", json={"diagram_id": diagram.id})
        self.assertEqual(saved.status_code, 200, saved.text)

        def _failed(files, timeout):
            payload = {
                "results": {
                    "failed_checks": [
                        {
                            "check_id": "CKV_AWS_18",
                            "check_name": "Ensure the S3 bucket has access logging",
                            "severity": "HIGH",
                            "file_path": "main.tf",
                            "resource": "aws_s3_bucket.web",
                        }
                    ]
                }
            }
            return SimpleNamespace(returncode=1, stdout=json.dumps(payload))

        report = get_session().scan(user.id, diagram.id, runner=_failed)
        self.assertEqual(report.status, "succeeded")
        self.assertTrue(report.checks)

        def invoke(summary):
            self.assertEqual(summary.get("story"), "scan")
            self.assertEqual(summary["checks"][0]["status"], "failed")
            return "先處理公開存取。"

        self.session.agent_invoke = invoke
        response = self.client.post("/api/iac/scan-advice", json={"diagram_id": diagram.id})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("先處理公開存取。", response.text)

        reset_session()
        loaded = self.client.get(_SESSION, params={"diagram_id": str(diagram.id)})
        self.assertEqual(loaded.status_code, 200, loaded.text)
        self.assertEqual(loaded.json()["scan_advice"], "先處理公開存取。")

    def test_scan_advice_without_a_report_is_422(self):
        """
        @purpose 還沒有成功掃描時不能產生掃描建議
        @given Platform_Engineer 已產生草稿，尚未掃描
        @step POST /api/iac/scan-advice
        @pass status 422，error.code 為 missing_scan_report
        @api POST /api/iac/scan-advice
        @story US3.1
        """
        self._as("Platform_Engineer", "iac-pe-no-scan")
        created = self.client.post(_GENERATE, json={"diagram_id": 8})
        self.assertEqual(created.status_code, 200, created.text)
        response = self.client.post("/api/iac/scan-advice", json={"diagram_id": 8})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["code"], "missing_scan_report")

    def test_scan_without_d2_edit_is_403(self):
        """
        @purpose 沒有 D2 edit 時 POST /scan 是 403
        @given Project_Architect（D2 只能 view）
        @step POST /api/iac/scan
        @pass status 403
        @api POST /api/iac/scan
        @story US3.1
        """
        self._as("Project_Architect", "iac-arch-scan")
        response = self.client.post(_SCAN, json={"diagram_id": 1})
        self.assertEqual(response.status_code, 403)

    def test_rewrite_without_d3_edit_is_403(self):
        """
        @purpose 沒有 D3 edit 時 POST /secrets/rewrite 是 403
        @given Project_Architect（D3 只能 view）
        @step POST /api/iac/secrets/rewrite
        @pass status 403
        @api POST /api/iac/secrets/rewrite
        @story US4.1
        """
        self._as("Project_Architect", "iac-arch-rewrite")
        response = self.client.post(_REWRITE, json={"diagram_id": 1})
        self.assertEqual(response.status_code, 403)

    def test_session_without_d1_view_is_403(self):
        """
        @purpose 沒有 D1 view 時 GET /session 是 403
        @given FinOps_Analyst
        @step GET /api/iac/session?diagram_id=1
        @pass status 403
        @api GET /api/iac/session
        @story US6.1
        """
        self._as("FinOps_Analyst", "iac-finops")
        response = self.client.get(_SESSION, params={"diagram_id": "1"})
        self.assertEqual(response.status_code, 403)

    def test_download_with_view_only_is_403(self):
        """
        @purpose 只有 D1 view、沒有 edit 時 GET /download 是 403
        @given Project_Editor
        @step GET /api/iac/download?diagram_id=1
        @pass status 403
        @api GET /api/iac/download
        @story US5.2
        """
        self._as("Project_Editor", "iac-editor")
        response = self.client.get(_DOWNLOAD, params={"diagram_id": "1"})
        self.assertEqual(response.status_code, 403)

    def test_download_zip_when_max_severity_is_high(self):
        """
        @purpose maxSeverity 為 HIGH 時下載仍是 zip
        @given D1 edit 已產生草稿，掃描報告 max_severity 為 HIGH
        @step GET /api/iac/download
        @pass status 200，content-type 為 application/zip，內容以 PK 開頭
        @api GET /api/iac/download
        @story BR1.10 US5.1
        """
        user = self._as("Project_Architect", "iac-arch-zip")
        created = self.client.post(_GENERATE, json={"diagram_id": 7})
        self.assertEqual(created.status_code, 200, created.text)

        def _high(files, timeout):
            payload = {
                "results": {
                    "failed_checks": [
                        {
                            "check_id": "CKV_AWS_1",
                            "check_name": "wide",
                            "severity": "HIGH",
                            "file_path": "main.tf",
                        }
                    ]
                }
            }
            return SimpleNamespace(returncode=1, stdout=json.dumps(payload))

        report = get_session().scan(user.id, 7, runner=_high)
        self.assertEqual(report.max_severity, "HIGH")
        response = self.client.get(_DOWNLOAD, params={"diagram_id": "7"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.headers["content-type"].startswith("application/zip"))
        self.assertIn('filename="iac-7.zip"', response.headers["content-disposition"])
        self.assertTrue(response.content.startswith(b"PK"))

    def test_generate_missing_diagram_id_is_422(self):
        """
        @purpose 缺 diagram_id 是 422 missing_diagram_id，不是 404
        @given 有 D1 edit 的 Project_Architect 與空 body
        @step POST /api/iac/generate
        @pass status 422 且 error.code 為 missing_diagram_id
        @api POST /api/iac/generate
        @story US6.1
        """
        self._as("Project_Architect", "iac-arch-missing")
        response = self.client.post(_GENERATE, json={})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["code"], "missing_diagram_id")
        self.assertNotEqual(response.status_code, 404)

    def test_generate_busy_is_429(self):
        """
        @purpose session 回 generate_busy 時 HTTP 是 429，不是 200 或 404
        @given D1 edit，generate_http 丟出 generate_busy
        @step POST /api/iac/generate
        @pass status 429 且 error.code 為 generate_busy
        @api POST /api/iac/generate
        @story US6.1
        """
        self._as("Project_Architect", "iac-busy")

        def _busy(user, diagram_id, db, request_id=""):
            raise IacGateError("generate_busy", "Too many in-flight generate requests.")

        self.session.generate_http = _busy
        response = self.client.post(_GENERATE, json={"diagram_id": 1})
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()["error"]["code"], "generate_busy")

    def test_generate_timeout_is_504(self):
        """
        @purpose generate 逾時是 504，且不會改成 200
        @given D1 edit，session.generate_http 回 generate_timeout
        @step POST /api/iac/generate
        @pass status 504 且 error.code 為 generate_timeout
        @api POST /api/iac/generate
        @story US2.3
        """
        self._as("Project_Architect", "iac-timeout")

        def _timeout(user, diagram_id, db, request_id=""):
            raise IacGateError("generate_timeout", "Generate timed out. Retry the request.")

        self.session.generate_http = _timeout
        response = self.client.post(_GENERATE, json={"diagram_id": 1})
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()["error"]["code"], "generate_timeout")

    def test_generate_rejects_diagram_with_no_nodes(self):
        """
        @purpose 沒有節點的架構圖在產生前被拒絕，不會進入模型
        @given D1 edit，diagram loader 回傳空資源
        @step POST /api/iac/generate
        @pass status 422 且 error.code 為 diagram_empty
        @api POST /api/iac/generate
        @story US2.1
        """
        self._as("Project_Architect", "iac-empty")
        self.session.diagram_loader = lambda diagram_id, user, db: []
        response = self.client.post(_GENERATE, json={"diagram_id": 1})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["code"], "diagram_empty")

    def test_readiness_classifies_visible_diagrams(self):
        """
        @purpose 產生前可以分辨可產生、沒有節點、無法解析的架構圖
        @given 三張自己的架構圖，分別有節點、空白、壞掉的 XML
        @step GET /api/iac/readiness
        @pass status 200；三張圖的 status 分別是 ready、empty、unreadable
        @api GET /api/iac/readiness
        @story US2.1
        """
        user = self._as("Project_Architect", "iac-ready")
        make_diagram(self.db, owner=user, title="有節點", xml_data=_READY_XML)
        make_diagram(self.db, owner=user, title="空白", xml_data="<mxGraphModel/>")
        make_diagram(self.db, owner=user, title="壞掉", xml_data="not-xml")
        response = self.client.get(_READINESS)
        self.assertEqual(response.status_code, 200, response.text)
        by_title = {row["title"]: row["status"] for row in response.json()["diagrams"]}
        self.assertEqual(by_title["有節點"], "ready")
        self.assertEqual(by_title["空白"], "empty")
        self.assertEqual(by_title["壞掉"], "unreadable")

    def test_save_persists_succeeded_draft_for_session(self):
        """
        @purpose 產生完成後可把草稿和 AI 建議存進資料庫，清掉記憶體後 session 仍讀得到 main.tf 與建議
        @given Project_Architect 已產生 diagram 1 的草稿
        @step POST /api/iac/save，body 含 advice，接著重置記憶體並 GET /api/iac/session
        @pass save 為 200；session 的 draft 含 main.tf，advice 等於存入的句子
        @api POST /api/iac/save
        @api GET /api/iac/session
        @story US6.1
        """
        user = self._as("Project_Architect", "iac-save")
        diagram = make_diagram(self.db, owner=user, title="可儲存")
        generated = self.client.post(_GENERATE, json={"diagram_id": diagram.id})
        self.assertEqual(generated.status_code, 200, generated.text)
        saved = self.client.post(
            _SAVE,
            json={"diagram_id": diagram.id, "advice": "使用前請確認資源類型。"},
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["diagram_id"], diagram.id)
        reset_session()
        session = self.client.get(_SESSION, params={"diagram_id": str(diagram.id)})
        self.assertEqual(session.status_code, 200, session.text)
        body = session.json()
        files = body["draft"]["module_tree"]["files"]
        self.assertIn("main.tf", {item["path"] for item in files})
        self.assertEqual(body["advice"], "使用前請確認資源類型。")

    def test_save_persists_the_scan_with_the_draft(self):
        """
        @purpose 儲存會把這份草稿的掃描結果一起寫入，換草稿後不再讀回舊掃描
        @given Platform_Engineer 已產生草稿且 Checkov 有一項未通過
        @step POST /api/iac/save，重置記憶體後 GET /api/iac/session；再改檔並儲存
        @pass 第一次 session 的 latest_scan 含 CKV_AWS_18；第二次 latest_scan 為 null
        @api POST /api/iac/save
        @api GET /api/iac/session
        @story US3.1
        """
        user = self._as("Platform_Engineer", "iac-save-scan")
        diagram = make_diagram(self.db, owner=user, title="連掃描一起存")
        created = self.client.post(_GENERATE, json={"diagram_id": diagram.id})
        self.assertEqual(created.status_code, 200, created.text)

        def _failed(files, timeout):
            payload = {
                "results": {
                    "failed_checks": [
                        {
                            "check_id": "CKV_AWS_18",
                            "check_name": "Ensure the S3 bucket has access logging",
                            "severity": "HIGH",
                            "file_path": "main.tf",
                            "resource": "aws_s3_bucket.web",
                        }
                    ]
                }
            }
            return SimpleNamespace(returncode=1, stdout=json.dumps(payload))

        report = get_session().scan(user.id, diagram.id, runner=_failed)
        self.assertEqual(report.status, "succeeded")
        self.session.agent_invoke = lambda summary: "先處理公開存取。"
        advice = self.client.post("/api/iac/scan-advice", json={"diagram_id": diagram.id})
        self.assertEqual(advice.status_code, 200, advice.text)
        saved = self.client.post(_SAVE, json={"diagram_id": diagram.id, "advice": "使用前請確認資源類型。"})
        self.assertEqual(saved.status_code, 200, saved.text)

        reset_session()
        loaded = self.client.get(_SESSION, params={"diagram_id": str(diagram.id)})
        self.assertEqual(loaded.status_code, 200, loaded.text)
        body = loaded.json()
        self.assertEqual(body["latest_scan"]["status"], "succeeded")
        self.assertEqual(body["latest_scan"]["max_severity"], "HIGH")
        self.assertEqual(body["latest_scan"]["checks"][0]["id"], "CKV_AWS_18")
        self.assertEqual(body["scan_advice"], "先處理公開存取。")
        self.assertEqual(body["advice"], "使用前請確認資源類型。")

        files = body["draft"]["module_tree"]["files"]
        edited = [
            {"path": item["path"], "content": "# edited after scan\n" if item["path"] == "main.tf" else item["content"]}
            for item in files
        ]
        replaced = self.client.post(_FILES, json={"diagram_id": diagram.id, "files": edited})
        self.assertEqual(replaced.status_code, 200, replaced.text)
        saved_again = self.client.post(_SAVE, json={"diagram_id": diagram.id})
        self.assertEqual(saved_again.status_code, 200, saved_again.text)
        reset_session()
        again = self.client.get(_SESSION, params={"diagram_id": str(diagram.id)})
        self.assertEqual(again.status_code, 200, again.text)
        self.assertIsNone(again.json()["latest_scan"])

    def test_replace_files_updates_the_draft_and_drops_the_scan(self):
        """
        @purpose 直接改三個 .tf 後，session 讀到新內容，舊掃描不再沿用
        @given Project_Architect 已產生草稿
        @step POST /api/iac/files，main.tf 換成一行註解，再 GET /api/iac/session
        @pass files 為 200；session 的 main.tf 含該註解，latest_scan 為 null
        @api POST /api/iac/files
        @api GET /api/iac/session
        @story US2.2
        """
        user = self._as("Project_Architect", "iac-edit")
        diagram = make_diagram(self.db, owner=user, title="可編輯")
        generated = self.client.post(_GENERATE, json={"diagram_id": diagram.id})
        self.assertEqual(generated.status_code, 200, generated.text)
        files = generated.json()["draft"]["module_tree"]["files"]
        edited = [
            {"path": item["path"], "content": "# edited by hand\n" if item["path"] == "main.tf" else item["content"]}
            for item in files
        ]
        replaced = self.client.post(_FILES, json={"diagram_id": diagram.id, "files": edited})
        self.assertEqual(replaced.status_code, 200, replaced.text)
        session = self.client.get(_SESSION, params={"diagram_id": str(diagram.id)})
        self.assertEqual(session.status_code, 200, session.text)
        body = session.json()
        main = next(item["content"] for item in body["draft"]["module_tree"]["files"] if item["path"] == "main.tf")
        self.assertIn("# edited by hand", main)
        self.assertIsNone(body["latest_scan"])

    def test_replace_files_rejects_a_partial_set(self):
        """
        @purpose 少檔或改檔名不能取代草稿
        @given Project_Architect 已產生草稿
        @step POST /api/iac/files，只送 main.tf
        @pass status 422 且 error.code 為 invalid_files
        @api POST /api/iac/files
        @story US2.2
        """
        user = self._as("Project_Architect", "iac-edit-bad")
        diagram = make_diagram(self.db, owner=user, title="拒絕缺檔")
        generated = self.client.post(_GENERATE, json={"diagram_id": diagram.id})
        self.assertEqual(generated.status_code, 200, generated.text)
        rejected = self.client.post(
            _FILES,
            json={"diagram_id": diagram.id, "files": [{"path": "main.tf", "content": "# only one\n"}]},
        )
        self.assertEqual(rejected.status_code, 422, rejected.text)
        self.assertEqual(rejected.json()["error"]["code"], "invalid_files")

    def test_scan_uses_saved_draft_after_memory_reset(self):
        """
        @purpose 記憶體清空後，掃描會用資料庫裡該架構圖已存的 IaC
        @given Platform_Engineer 已產生並儲存 diagram 的草稿，接著重置記憶體
        @step POST /api/iac/scan，body 只有 diagram_id
        @pass status 200，report.status 為 succeeded
        @api POST /api/iac/scan
        @story US3.1
        """
        user = self._as("Platform_Engineer", "iac-scan-saved")
        diagram = make_diagram(self.db, owner=user, title="可掃描")
        generated = self.client.post(_GENERATE, json={"diagram_id": diagram.id})
        self.assertEqual(generated.status_code, 200, generated.text)
        saved = self.client.post(_SAVE, json={"diagram_id": diagram.id})
        self.assertEqual(saved.status_code, 200, saved.text)
        fresh = reset_session()
        fresh.agent_invoke = lambda summary: "note"
        fresh.checkov_runner = lambda files, timeout: SimpleNamespace(returncode=0, stdout="")
        response = self.client.post(_SCAN, json={"diagram_id": diagram.id})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["report"]["status"], "succeeded")

    def test_scan_uploaded_tf_does_not_require_a_diagram(self):
        """
        @purpose 上傳 .tf 文字可以掃描，不必先有架構圖草稿
        @given Platform_Engineer，Checkov runner 回傳空結果
        @step POST /api/iac/scan，body 只有 files
        @pass 合法 main.tf 為 200；路徑跳出目錄的檔案為 422 且 code 為 scan_failed
        @api POST /api/iac/scan
        @story US3.1
        """
        self._as("Platform_Engineer", "iac-scan-upload")
        self.session.checkov_runner = lambda files, timeout: SimpleNamespace(returncode=0, stdout="")
        accepted = self.client.post(
            _SCAN,
            json={"files": [{"path": "main.tf", "content": 'resource "null_resource" "x" {}'}]},
        )
        self.assertEqual(accepted.status_code, 200, accepted.text)
        self.assertEqual(accepted.json()["report"]["status"], "succeeded")
        rejected = self.client.post(
            _SCAN,
            json={"files": [{"path": "../main.tf", "content": "x"}]},
        )
        self.assertEqual(rejected.status_code, 422, rejected.text)
        self.assertEqual(rejected.json()["error"]["code"], "scan_failed")

    def test_scan_failure_names_the_checkov_reason(self):
        """
        @purpose 掃描失敗時回應帶出可顯示的原因代碼
        @given Platform_Engineer 已產生草稿，Checkov 指令不存在
        @step POST /api/iac/scan
        @pass status 422，error.code 為 scan_failed，error.reason 為 checkov_missing
        @api POST /api/iac/scan
        @story US3.1
        """
        user = self._as("Platform_Engineer", "iac-scan-missing")
        diagram = make_diagram(self.db, owner=user, title="缺掃描器")
        generated = self.client.post(_GENERATE, json={"diagram_id": diagram.id})
        self.assertEqual(generated.status_code, 200, generated.text)

        def _missing(files, timeout):
            raise FileNotFoundError("checkov")

        self.session.checkov_runner = _missing
        response = self.client.post(_SCAN, json={"diagram_id": diagram.id})
        self.assertEqual(response.status_code, 422, response.text)
        error = response.json()["error"]
        self.assertEqual(error["code"], "scan_failed")
        self.assertEqual(error["reason"], "checkov_missing")


_PLAIN = "example-7x"
_SECRET_MAIN = f'db_password = "{_PLAIN}"\n'


def _module(main: str) -> list[dict]:
    return [
        {"path": "main.tf", "content": main},
        {"path": "variables.tf", "content": ""},
        {"path": "outputs.tf", "content": ""},
    ]


class IacHttpRedactionTests(_IacHttpCase):
    def setUp(self):
        super().setUp()
        self.session.checkov_runner = lambda files, timeout: SimpleNamespace(
            returncode=0, stdout=""
        )

    def _diagram(self, role: str = "Platform_Engineer"):
        user = self._as(role, f"iac-redact-{role}")
        return user, make_diagram(self.db, owner=user, title="遮蔽")

    def _shared_diagram(self):
        """圖主的架構圖，掛在分享給成員的專案上；目前登入的是成員。"""
        owner = make_user(self.db, username="iac-owner", role="Project_Architect")
        project = MembershipFacade(self.db).create_project_with_owner(
            mint_principal(owner), name="共用專案"
        )
        system = System(project_id=project.id, name="結帳", is_default=False)
        self.db.add(system)
        self.db.commit()
        diagram = make_diagram(self.db, owner=owner, title="結帳架構")
        diagram.system_id = system.id
        member = self._as("Platform_Engineer", "iac-member")
        self.db.add(
            ProjectShare(
                project_id=project.id, recipient_user_id=member.id, shared_by_user_id=owner.id
            )
        )
        self.db.commit()
        return owner, member, diagram

    def _store(self, user, diagram, main: str, **columns):
        """直接放一筆舊存檔，不經過儲存端點。"""
        row = IacSavedDraft(
            user_id=user.id,
            diagram_id=diagram.id,
            draft_id="saved-1",
            files_json=json.dumps(_module(main)),
            **columns,
        )
        self.db.add(row)
        self.db.commit()
        return row

    def _everything(self, diagram) -> str:
        """這張圖的工作區、下載檔、儲存後的資料，以及送給 AI 的內容。"""
        prompts = []

        def _invoke(summary):
            prompts.append(json.dumps(summary, ensure_ascii=False))
            return "建議"

        self.session.agent_invoke = _invoke
        params = {"diagram_id": str(diagram.id)}
        session = self.client.get(_SESSION, params=params)
        download = self.client.get(_DOWNLOAD, params=params)
        advice = self.client.post("/api/iac/advice", json={"diagram_id": diagram.id})
        saved = self.client.post(
            _SAVE, json={"diagram_id": diagram.id, "advice": session.json()["advice"]}
        )
        for response in (session, download, advice, saved):
            self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(len(prompts), 1)
        with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
            unzipped = [archive.read(name).decode("utf-8") for name in archive.namelist()]
        self.db.expire_all()
        rows = [
            f"{row.files_json}{row.advice_text}{row.scan_advice_text}{row.scan_json}"
            for row in self.db.query(IacSavedDraft).all()
        ]
        return "\n".join([session.text, advice.text, saved.text, *unzipped, *rows, *prompts])

    def _replace(self, diagram, main: str):
        return self.client.post(_FILES, json={"diagram_id": diagram.id, "files": _module(main)})

    def test_generated_plaintext_reaches_no_output(self):
        """
        @purpose 產生草稿後，回應、下載檔、存檔、日誌與送給 AI 的內容都找不到明文
        @given 替身產生器回傳含虛構明文的檔案
        @step 產生（一般與串流各一次），再開啟工作區、下載、取得建議與儲存
        @pass 全部找不到明文，內容為參照寫法
        @api POST /api/iac/generate
        @api GET /api/iac/session
        @api GET /api/iac/download
        @api POST /api/iac/advice
        @api POST /api/iac/save
        @story US5.3 AC5.3.3 BR4.1 BR5.1 NFR4.1 NFR4.2
        """
        _user, diagram = self._diagram()
        self.session.generator = lambda resources: [
            FileEntry(item["path"], item["content"]) for item in _module(_SECRET_MAIN)
        ]
        for headers in ({}, {"Accept": "text/event-stream"}):
            with self.subTest(headers=headers), self.assertLogs(level="INFO") as captured:
                created = self.client.post(
                    _GENERATE, json={"diagram_id": diagram.id}, headers=headers
                )
                self.assertEqual(created.status_code, 200, created.text)
                self.assertIn("main.tf", created.text)
                seen = created.text + self._everything(diagram)
                self.assertNotIn(_PLAIN, seen)
                self.assertIn(SECRET_MANAGER_REFERENCE, seen)
                self.assertNotIn(_PLAIN, "\n".join(captured.output))

    def test_replaced_plaintext_reaches_no_output(self):
        """
        @purpose 存回含明文的檔案後，各種輸出都找不到明文；只有 D1 編輯權的人存回也會遮蔽
        @given Platform_Engineer（D1 可編輯、D3 只能檢視）已有草稿
        @step 存回含虛構明文的 main.tf，再查看各種輸出
        @pass 存回的回應為 200 且已是參照寫法；其他輸出也找不到明文
        @api POST /api/iac/files
        @api GET /api/iac/download
        @story US5.3 AC5.3.3 AC5.3.5 BR4.1 BR4.5 NFR4.1 NFR4.2
        """
        _user, diagram = self._diagram()
        self.client.post(_GENERATE, json={"diagram_id": diagram.id})
        with self.assertLogs(level="INFO") as captured:
            replaced = self._replace(diagram, _SECRET_MAIN)
            self.assertEqual(replaced.status_code, 200, replaced.text)
            self.assertEqual(set(replaced.json()["draft"]), _DRAFT_FIELDS)
            self.assertIn(SECRET_MANAGER_REFERENCE, replaced.text)
            self.assertNotIn(_PLAIN, replaced.text + self._everything(diagram))
        self.assertNotIn(_PLAIN, "\n".join(captured.output))

    def test_saved_plaintext_is_masked_on_both_ways_in(self):
        """
        @purpose 開啟工作區與直接掃描都會遮蔽舊存檔，並捨棄舊的 AI 文字
        @given 資料庫有一份含虛構明文的舊存檔，兩段 AI 文字也抄到同一個值
        @step 重置記憶體後，分別以開啟工作區與直接掃描載入，再查看各種輸出
        @pass 找不到明文；兩段 AI 文字都是空的；重新儲存後資料庫也沒有明文
        @api GET /api/iac/session
        @api POST /api/iac/scan
        @api GET /api/iac/download
        @api POST /api/iac/save
        @story US5.3 AC5.3.3 BR4.1 BR4.3 NFR4.1 NFR4.5
        """
        user, diagram = self._diagram()
        note = f"密碼是 {_PLAIN}"
        row = self._store(user, diagram, _SECRET_MAIN, advice_text=note, scan_advice_text=note)
        loads = {
            "session": lambda: self.client.get(_SESSION, params={"diagram_id": str(diagram.id)}),
            "scan": lambda: self.client.post(_SCAN, json={"diagram_id": diagram.id}),
        }
        for name, load in loads.items():
            with self.subTest(name=name):
                self.session = reset_session()
                self.session.checkov_runner = lambda files, timeout: SimpleNamespace(
                    returncode=0, stdout=""
                )
                row.files_json = json.dumps(_module(_SECRET_MAIN))
                row.advice_text = row.scan_advice_text = note
                self.db.commit()
                loaded = load()
                self.assertEqual(loaded.status_code, 200, loaded.text)
                opened = self.client.get(_SESSION, params={"diagram_id": str(diagram.id)})
                self.assertIsNone(opened.json()["advice"])
                self.assertIsNone(opened.json()["scan_advice"])
                seen = loaded.text + self._everything(diagram)
                self.assertNotIn(_PLAIN, seen)
                self.assertIn(SECRET_MANAGER_REFERENCE, seen)

    def test_project_member_never_sees_the_owners_plaintext(self):
        """
        @purpose 專案成員開啟圖主的舊存檔時，也找不到明文
        @given 圖主的舊存檔含虛構明文，架構圖掛在分享給成員的專案上
        @step 成員開啟工作區並下載
        @pass 兩者都是 200，找不到明文；圖主的存檔沒有被改動
        @api GET /api/iac/session
        @api GET /api/iac/download
        @story US5.3 AC5.3.3 BR4.1 NFR4.2
        """
        owner, _member, diagram = self._shared_diagram()
        row = self._store(owner, diagram, _SECRET_MAIN)
        params = {"diagram_id": str(diagram.id)}
        opened = self.client.get(_SESSION, params=params)
        self.assertEqual(opened.status_code, 200, opened.text)
        self.assertIn(SECRET_MANAGER_REFERENCE, opened.text)
        self.assertNotIn(_PLAIN, opened.text)
        download = self.client.get(_DOWNLOAD, params=params)
        self.assertEqual(download.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
            for name in archive.namelist():
                self.assertNotIn(_PLAIN.encode(), archive.read(name))
        self.db.refresh(row)
        self.assertEqual(json.loads(row.files_json), _module(_SECRET_MAIN))

    def test_member_save_never_touches_the_owners_row(self):
        """
        @purpose 專案成員開啟圖主的存檔再儲存時，只存成自己的一份
        @given 圖主有一份含 AI 文字的存檔，架構圖掛在分享給成員的專案上
        @step 成員開啟工作區，帶自己的說明按儲存，儲存兩次
        @step 清空記憶體後，成員與圖主分別開啟工作區
        @pass 圖主那列的檔案、AI 文字與更新時間都不變；成員只有一列自己的
        @pass 兩人各自讀到自己的說明
        @api GET /api/iac/session
        @api POST /api/iac/save
        @story US5.3 BR4.1
        """
        owner, member, diagram = self._shared_diagram()
        row = self._store(owner, diagram, "a = 1\n", advice_text="圖主的說明")
        stored = (row.files_json, row.advice_text, row.draft_id, row.updated_at)
        params = {"diagram_id": str(diagram.id)}
        opened = self.client.get(_SESSION, params=params)
        self.assertEqual(opened.json()["advice"], "圖主的說明", opened.text)
        for _ in range(2):
            saved = self.client.post(
                _SAVE, json={"diagram_id": diagram.id, "advice": "成員的說明"}
            )
            self.assertEqual(saved.status_code, 200, saved.text)
        self.db.refresh(row)
        self.assertEqual((row.files_json, row.advice_text, row.draft_id, row.updated_at), stored)
        rows = self.db.query(IacSavedDraft).filter_by(diagram_id=diagram.id).all()
        self.assertEqual(
            {(item.user_id, item.advice_text) for item in rows},
            {(owner.id, "圖主的說明"), (member.id, "成員的說明")},
        )
        for user, note in ((member, "成員的說明"), (owner, "圖主的說明")):
            reset_session()
            app.dependency_overrides[get_current_user] = lambda user=user: user
            seen = self.client.get(_SESSION, params=params)
            self.assertEqual(seen.status_code, 200, seen.text)
            self.assertEqual(seen.json()["advice"], note)

    def test_notes_are_masked_on_load_and_save(self):
        """
        @purpose 檔案乾淨、只有 AI 文字夾帶明文時，載入與儲存後都找不到明文
        @given 乾淨的舊存檔，兩段 AI 文字夾帶虛構明文；瀏覽器也送出一段
        @step 開啟工作區，再以含明文的 advice 儲存
        @pass 回應與資料庫的 AI 文字都是 REDACTED，其餘說明保留
        @api GET /api/iac/session
        @api POST /api/iac/save
        @story US5.3 BR4.6 NFR4.5
        """
        user, diagram = self._diagram()
        note = f"請確認\npassword={_PLAIN}"
        masked = "請確認\npassword=REDACTED"
        row = self._store(user, diagram, "a = 1\n", advice_text=note, scan_advice_text=note)
        params = {"diagram_id": str(diagram.id)}
        opened = self.client.get(_SESSION, params=params).json()
        self.assertEqual((opened["advice"], opened["scan_advice"]), (masked, masked))
        # 掃描建議可能來自這次的 AI 回覆，儲存前同樣要遮蔽。
        self.session.remember_scan_advice(user.id, diagram.id, note)
        saved = self.client.post(_SAVE, json={"diagram_id": diagram.id, "advice": note})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.db.refresh(row)
        self.assertEqual((row.advice_text, row.scan_advice_text), (masked, masked))
        self.assertEqual(self.client.get(_SESSION, params=params).json()["advice"], masked)

    def test_masking_failure_is_422_and_changes_nothing(self):
        """
        @purpose 遮蔽失敗時回 422 與指定代碼，草稿與存檔不變，回應與日誌沒有明文
        @given 已有草稿、掃描與存檔；遮蔽丟出含明文的例外
        @step 產生、存回、儲存，以及清空記憶體後開啟工作區與直接掃描
        @pass 狀態碼都是 422，代碼符合各操作；草稿與存檔不變；找不到明文
        @api POST /api/iac/generate
        @api POST /api/iac/files
        @api POST /api/iac/save
        @api GET /api/iac/session
        @api POST /api/iac/scan
        @story US5.3 BR4.2 BR5.1 NFR4.3 NFR4.4
        """
        user, diagram = self._diagram()
        body = {"diagram_id": diagram.id}
        self.client.post(_GENERATE, json=body)
        self.client.post(_SAVE, json={**body, "advice": "原本的說明"})
        row = self.db.query(IacSavedDraft).one()
        stored = (row.files_json, row.advice_text, row.updated_at)
        kept = self.session.snapshot(user.id, diagram.id)
        params = {"diagram_id": str(diagram.id)}
        in_memory = [
            ("generate_failed", lambda: self.client.post(_GENERATE, json=body)),
            ("rewrite_failed", lambda: self._replace(diagram, _SECRET_MAIN)),
            (
                "rewrite_failed",
                lambda: self.client.post(_SAVE, json={**body, "advice": f"token={_PLAIN}"}),
            ),
        ]
        after_restart = [
            ("rewrite_failed", lambda: self.client.get(_SESSION, params=params)),
            ("rewrite_failed", lambda: self.client.post(_SCAN, json=body)),
        ]
        broken = {"side_effect": RuntimeError(f"password = {_PLAIN}")}
        with (
            mock.patch("iac.iac_session.redact_files", **broken),
            mock.patch("iac.iac_session.redact_text", **broken),
            self.assertLogs(level="INFO") as captured,
        ):
            for code, call in in_memory:
                self._assert_refused(call(), code)
            streamed = self.client.post(
                _GENERATE, json=body, headers={"Accept": "text/event-stream"}
            )
            self.assertIn('"code": "generate_failed"', streamed.text)
            self.assertNotIn(_PLAIN, streamed.text)
            self.assertEqual(self.session.snapshot(user.id, diagram.id), kept)
            for code, call in after_restart:
                reset_session()
                self._assert_refused(call(), code)
        self.assertNotIn(_PLAIN, "\n".join(captured.output))
        self.db.refresh(row)
        self.assertEqual((row.files_json, row.advice_text, row.updated_at), stored)

    def _assert_refused(self, response, code: str) -> None:
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(response.json()["error"]["code"], code)
        self.assertNotIn(_PLAIN, response.text)

    def test_own_save_failure_does_not_fall_back_to_the_owners(self):
        """
        @purpose 自己的存檔載入失敗時回報錯誤，不改讀圖主的存檔
        @given 自己的存檔存在；遮蔽丟出例外
        @step 開啟工作區
        @pass status 422，代碼 rewrite_failed；沒有查詢共用專案的存檔
        @api GET /api/iac/session
        @story US5.3 BR4.2
        """
        user, diagram = self._diagram()
        self._store(user, diagram, "a = 1\n")
        with (
            mock.patch("iac.iac_session.redact_files", side_effect=RuntimeError("x")),
            mock.patch("iac.iac_router._saved_draft_on_shared_project") as shared,
        ):
            opened = self.client.get(_SESSION, params={"diagram_id": str(diagram.id)})
        self._assert_refused(opened, "rewrite_failed")
        shared.assert_not_called()

    def test_oversized_save_is_reported(self):
        """
        @purpose 舊存檔太大時回報 slot_too_large，不當成沒有草稿
        @given 大小上限縮小到比存檔小
        @step 開啟工作區與直接掃描
        @pass 兩者都是 422，代碼 slot_too_large
        @api GET /api/iac/session
        @api POST /api/iac/scan
        @story US5.3 BR4.2 NFR7.3
        """
        user, diagram = self._diagram()
        self._store(user, diagram, "a = 1\n")
        with mock.patch("iac.iac_session.SLOT_LIMIT_BYTES", 10):
            opened = self.client.get(_SESSION, params={"diagram_id": str(diagram.id)})
            scanned = self.client.post(_SCAN, json={"diagram_id": diagram.id})
        self._assert_refused(opened, "slot_too_large")
        self._assert_refused(scanned, "slot_too_large")

    def test_rewrite_allows_d3_edit_and_lists_masked_files(self):
        """
        @purpose 有 D3 編輯權可以執行改寫，連續兩次都列出被遮蔽的檔案；沒有則 403
        @given Security_Reviewer（D3 可編輯）的草稿存回時被遮蔽且已掃描
        @step 執行改寫兩次，再改用 Platform_Engineer 與 FinOps_Analyst 呼叫
        @pass 兩次都是 200 且清單為 main.tf，回應欄位不變；其他角色是 403
        @api POST /api/iac/secrets/rewrite
        @story US5.3 AC5.3.5 BR4.4 BR4.5 NFR6.1
        """
        user, diagram = self._diagram("Security_Reviewer")
        body = {"diagram_id": diagram.id}
        self.session.generate(user.id, diagram.id, [Resource("web", "aws", "node")])
        self.session.replace_files(
            user.id,
            diagram.id,
            [FileEntry(item["path"], item["content"]) for item in _module(_SECRET_MAIN)],
        )
        scanned = self.client.post(_SCAN, json=body)
        self.assertEqual(scanned.status_code, 200, scanned.text)
        for _ in range(2):
            done = self.client.post(_REWRITE, json=body)
            self.assertEqual(done.status_code, 200, done.text)
            self.assertEqual(set(done.json()), {"rewrite", "draft"})
            self.assertEqual(done.json()["rewrite"]["rewritten_paths"], ["main.tf"])
            self.assertEqual(set(done.json()["draft"]), _DRAFT_FIELDS)
            self.assertNotIn(_PLAIN, done.text)
        for role in ("Platform_Engineer", "FinOps_Analyst"):
            self._as(role, f"iac-no-d3-{role}")
            self.assertEqual(self.client.post(_REWRITE, json=body).status_code, 403)


if __name__ == "__main__":
    unittest.main()
