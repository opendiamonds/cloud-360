"""
@purpose IaC session：槽隔離、失敗保留草稿、報告選取、16 MiB、同時產生上限
@story US2.3 BR1.5 BR1.9 BR1.13
"""

from __future__ import annotations

import io
import logging
import threading
import time
import unittest
import zipfile
from types import SimpleNamespace
from unittest import mock

from iac.iac_generate import generate_module_tree
from iac.iac_limits import SLOT_LIMIT_BYTES
from iac.iac_redact import SECRET_MANAGER_REFERENCE, redact_files
from iac.iac_session import IacWorkspaceSession
from iac.iac_types import Draft, FileEntry, IacGateError, Resource, ScanReport

_WEB = [Resource("web", "aws", "node")]


def _ok_runner(files, timeout):
    return SimpleNamespace(returncode=0, stdout='{"results":{"failed_checks":[]}}')


def _high_runner(files, timeout):
    payload = (
        '{"results":{"failed_checks":[{"check_id":"CKV_1","check_name":"wide",'
        '"severity":"HIGH","file_path":"main.tf"}]}}'
    )
    return SimpleNamespace(returncode=1, stdout=payload)


class IacSessionTests(unittest.TestCase):
    def setUp(self):
        self.session = IacWorkspaceSession()
        self.session.agent_invoke = lambda summary: "note"

    def test_slots_are_isolated_and_empty_snapshot_is_null(self):
        """
        @purpose (user, diagram) 隔離；沒有產物時快照欄位是 None
        @given 兩個使用者各產生一次，第三人沒有產物
        @step snapshot
        @pass 兩份 draft_id 不同；空快照三個產物欄位都是 None
        @story US2.2
        """
        first = self.session.generate(1, 1, _WEB)
        second = self.session.generate(2, 1, [Resource("fn", "gcp", "node")])
        empty = self.session.snapshot(3, 5)
        self.assertNotEqual(first.draft_id, second.draft_id)
        self.assertEqual(self.session.snapshot(1, 1).draft.draft_id, first.draft_id)
        self.assertEqual(self.session.snapshot(2, 1).draft.draft_id, second.draft_id)
        self.assertEqual(empty.diagram_id, 5)
        self.assertIsNone(empty.draft)
        self.assertIsNone(empty.latest_scan)
        self.assertIsNone(empty.latest_rewrite)

    def test_failure_keeps_previous_draft_and_does_not_retry(self):
        """
        @purpose 產生失敗或逾時保留上一份成功草稿，且只呼叫一次
        @given 已有成功草稿
        @step 注入丟例外的 generator，再注入睡眠超過 timeout 的 generator
        @pass 錯誤碼為 generate_failed 與 generate_timeout；draft_id 不變；呼叫次數各為 1
        @story US2.3 BR1.9
        """
        kept = self.session.generate(1, 1, _WEB)
        calls = {"n": 0}

        def _boom(resources):
            calls["n"] += 1
            raise RuntimeError("generator failed")

        self.session.generator = _boom
        with self.assertRaises(IacGateError) as failed:
            self.session.generate(1, 1, _WEB, timeout_s=2)
        self.assertEqual(failed.exception.code, "generate_failed")
        self.assertEqual(calls["n"], 1)
        self.assertEqual(self.session.snapshot(1, 1).draft.draft_id, kept.draft_id)

        calls["n"] = 0

        def _slow(resources):
            calls["n"] += 1
            time.sleep(0.4)
            return generate_module_tree(resources)

        self.session.generator = _slow
        with self.assertRaises(IacGateError) as timed:
            self.session.generate(1, 1, _WEB, timeout_s=0.05)
        self.assertEqual(timed.exception.code, "generate_timeout")
        self.assertEqual(calls["n"], 1)
        self.assertEqual(self.session.snapshot(1, 1).draft.draft_id, kept.draft_id)

    def test_scan_and_download_without_draft(self):
        """
        @purpose 沒有成功草稿時 scan 與 download 都是 missing_draft
        @given 空 session
        @step scan 與 download
        @pass 兩次錯誤碼都是 missing_draft
        @story US3.1
        """
        with self.assertRaises(IacGateError) as scanned:
            self.session.scan(1, 9, runner=_ok_runner)
        with self.assertRaises(IacGateError) as downloaded:
            self.session.download(1, 9)
        self.assertEqual(scanned.exception.code, "missing_draft")
        self.assertEqual(downloaded.exception.code, "missing_draft")

    def test_rewrite_without_succeeded_report(self):
        """
        @purpose 沒有成功掃描時 rewrite 是 missing_scan_report
        @given 只有草稿，以及一筆失敗掃描
        @step rewrite
        @pass 兩次錯誤碼都是 missing_scan_report
        @story US4.1
        """
        self.session.generate(1, 1, _WEB)
        with self.assertRaises(IacGateError) as missing:
            self.session.rewrite(1, 1)
        self.assertEqual(missing.exception.code, "missing_scan_report")

        def _missing_cli(files, timeout):
            raise FileNotFoundError("checkov")

        with self.assertRaises(IacGateError) as failed:
            self.session.scan(1, 1, runner=_missing_cli)
        self.assertEqual(failed.exception.code, "scan_failed")
        self.assertEqual(failed.exception.reason, "checkov_missing")
        with self.assertRaises(IacGateError) as still:
            self.session.rewrite(1, 1)
        self.assertEqual(still.exception.code, "missing_scan_report")

    def test_omitted_report_id_uses_latest_succeeded(self):
        """
        @purpose 省略 report_id 時用最新一筆成功報告
        @given 兩次成功掃描
        @step rewrite 不帶 report_id
        @pass rewrite.report_id 等於第二筆
        @story BR1.13
        """
        self.session.generate(1, 1, _WEB)
        first = self.session.scan(1, 1, runner=_ok_runner)
        second = self.session.scan(1, 1, runner=_high_runner)
        result, _draft = self.session.rewrite(1, 1)
        self.assertNotEqual(first.report_id, second.report_id)
        self.assertEqual(result.report_id, second.report_id)

    def test_diagram_change_stales_old_report(self):
        """
        @purpose 換 diagram 後舊 report_id 是 stale_report_id，舊圖下載是 missing_draft
        @given diagram 1 已掃描，再對 diagram 2 產生
        @step 用舊 report_id 改寫 diagram 2，再下載 diagram 1
        @pass 錯誤碼依序為 stale_report_id、missing_draft
        @story BR1.5
        """
        self.session.generate(1, 1, _WEB)
        report = self.session.scan(1, 1, runner=_ok_runner)
        self.session.generate(1, 2, _WEB)
        with self.assertRaises(IacGateError) as stale:
            self.session.rewrite(1, 2, report.report_id)
        self.assertEqual(stale.exception.code, "stale_report_id")
        with self.assertRaises(IacGateError) as missing:
            self.session.download(1, 1)
        self.assertEqual(missing.exception.code, "missing_draft")

    def test_slot_over_16_mib_keeps_previous_draft(self):
        """
        @purpose 超過 16 MiB 拒絕寫入，不截斷，舊草稿還在
        @given 一份小草稿，接著 generator 回傳超過上限的 main.tf
        @step 第二次 generate
        @pass 錯誤碼 slot_too_large，draft_id 不變
        @story NFR-SCALE-1.2
        """
        kept = self.session.generate(1, 1, _WEB)

        def _huge(resources):
            return [
                FileEntry("main.tf", "x" * (SLOT_LIMIT_BYTES + 1)),
                FileEntry("variables.tf", "variable \"n\" {}\n"),
                FileEntry("outputs.tf", "output \"o\" { value = true }\n"),
            ]

        self.session.generator = _huge
        with self.assertRaises(IacGateError) as too_big:
            self.session.generate(1, 1, _WEB, timeout_s=5)
        self.assertEqual(too_big.exception.code, "slot_too_large")
        self.assertEqual(self.session.snapshot(1, 1).draft.draft_id, kept.draft_id)

    def test_third_in_flight_generate_is_busy(self):
        """
        @purpose 同一進程第三個進行中的 generate 是 generate_busy
        @given 兩個不同使用者的 generate 停在 generator 裡
        @step 第三個使用者再 generate
        @pass 錯誤碼 generate_busy；前兩個執行緒在放開後結束
        @story NFR-SCALE-1.1
        """
        release = threading.Event()
        entered: list[int] = []
        lock = threading.Lock()

        def _hold(resources):
            with lock:
                entered.append(1)
            if not release.wait(5):
                raise TimeoutError("test stall")
            return generate_module_tree(resources)

        self.session.generator = _hold
        errors: list[str] = []

        def _run(user_id: int) -> None:
            try:
                self.session.generate(
                    user_id,
                    user_id,
                    _WEB,
                    timeout_s=5,
                )
            except IacGateError as exc:
                errors.append(exc.code)

        threads = [threading.Thread(target=_run, args=(user_id,)) for user_id in (1, 2)]
        for thread in threads:
            thread.start()
        deadline = time.time() + 3
        while time.time() < deadline and len(entered) < 2:
            time.sleep(0.01)
        self.assertEqual(len(entered), 2)
        try:
            with self.assertRaises(IacGateError) as busy:
                self.session.generate(3, 3, _WEB, timeout_s=5)
            self.assertEqual(busy.exception.code, "generate_busy")
        finally:
            release.set()
            for thread in threads:
                thread.join(timeout=5)
                self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])

    def test_fourth_diagram_evicts_the_oldest_slot(self):
        """
        @purpose 同一使用者第四個 diagram 會清掉最久未用的槽
        @given 依序產生 diagram 1、2、3、4
        @step 檢查槽鍵
        @pass 最多三個槽，且不含 diagram 1、含 diagram 4
        @story NFR-SCALE-1.1
        """
        for diagram_id in (1, 2, 3, 4):
            self.session.generate(1, diagram_id, _WEB, timeout_s=5)
        keys = [key for key in self.session._slots if key[0] == 1]
        self.assertLessEqual(len(keys), 3)
        self.assertNotIn((1, 1), self.session._slots)
        self.assertIn((1, 4), self.session._slots)

    def test_same_slot_second_writer_is_busy(self):
        """
        @purpose 同一槽第二個寫入不等候，直接 generate_busy
        @given 使用者 1 的 generate 停在 generator
        @step 同一使用者同一 diagram 再 generate
        @pass 錯誤碼 generate_busy
        @story NFR-SCALE-1.3
        """
        release = threading.Event()
        entered: list[int] = []

        def _hold(resources):
            entered.append(1)
            if not release.wait(5):
                raise TimeoutError("test stall")
            return generate_module_tree(resources)

        self.session.generator = _hold
        thread = threading.Thread(
            target=lambda: self.session.generate(4, 4, _WEB, timeout_s=5)
        )
        thread.start()
        deadline = time.time() + 3
        while time.time() < deadline and not entered:
            time.sleep(0.01)
        self.assertEqual(len(entered), 1)
        try:
            with self.assertRaises(IacGateError) as busy:
                self.session.generate(4, 4, _WEB, timeout_s=5)
            self.assertEqual(busy.exception.code, "generate_busy")
        finally:
            release.set()
            thread.join(timeout=5)
            self.assertFalse(thread.is_alive())


_PLAIN = "example-7x"
_SECRET_MAIN = f'db_password = "{_PLAIN}"\n'
_CLEAN_MAIN = "db_password = var.db_password\n"


def _files(main: str = _CLEAN_MAIN, variables: str = "", outputs: str = "") -> list[FileEntry]:
    return [
        FileEntry("main.tf", main),
        FileEntry("variables.tf", variables),
        FileEntry("outputs.tf", outputs),
    ]


def _saved(main: str, draft_id: str = "saved-1") -> tuple[Draft, ScanReport]:
    """資料庫存檔載入後的草稿，以及屬於它的掃描結果。"""
    draft = Draft(draft_id, 1, 1, "succeeded", _files(main), "")
    return draft, ScanReport("report-1", draft_id, 1, "succeeded", [], "NONE", "")


class IacSessionRedactionTests(unittest.TestCase):
    def setUp(self):
        self.session = IacWorkspaceSession()
        self.session.agent_invoke = lambda summary: "note"
        self.session.checkov_runner = _ok_runner

    def _stored(self) -> str:
        """目前草稿、下載檔與送去掃描的內容。"""
        seen: list[str] = []

        def _runner(files, timeout):
            seen.extend(entry.content for entry in files)
            return _ok_runner(files, timeout)

        self.session.scan(1, 1, runner=_runner)
        with zipfile.ZipFile(io.BytesIO(self.session.download(1, 1))) as archive:
            seen.extend(archive.read(name).decode("utf-8") for name in archive.namelist())
        draft = self.session.snapshot(1, 1).draft
        seen.extend(entry.content for entry in draft.files)
        return "\n".join(seen)

    def _use(self, how: str, main: str):
        if how == "generate":
            self.session.generator = lambda resources: _files(main)
            return self.session.generate(1, 1, _WEB)
        if how == "replace":
            self.session.generate(1, 1, _WEB)
            return self.session.replace_files(1, 1, _files(main))
        return self.session.remember_saved(1, 1, _saved(main)[0])

    def test_every_way_in_masks_the_draft(self):
        """
        @purpose 產生、存回與載入舊存檔後，草稿、下載檔與掃描的內容都已遮蔽
        @given main.tf 含虛構明文
        @step 以三種方式存入草稿，再掃描與下載
        @pass 都找不到明文，改為參照寫法
        @story US5.3 AC5.3.3 BR4.1 NFR4.1
        """
        for how in ("generate", "replace", "load"):
            self.setUp()
            with self.subTest(how=how):
                self._use(how, _SECRET_MAIN)
                stored = self._stored()
                self.assertNotIn(_PLAIN, stored)
                self.assertIn(SECRET_MANAGER_REFERENCE, stored)

    def test_masked_save_drops_scan_and_notes(self):
        """
        @purpose 舊存檔被遮蔽時，不帶入舊的掃描結果與 AI 文字
        @given 存檔含虛構明文，另有掃描結果與兩段 AI 文字
        @step 載入存檔並讀快照
        @pass 草稿在，掃描結果與 AI 文字都是空的
        @story US5.3 BR4.3 NFR4.5
        """
        draft, scan = _saved(_SECRET_MAIN)
        self.session.remember_saved(1, 1, draft, "說明", "掃描說明", scan)
        snapshot = self.session.snapshot(1, 1)
        self.assertEqual(snapshot.draft.draft_id, "saved-1")
        self.assertIsNone(snapshot.latest_scan)
        self.assertIsNone(snapshot.advice)
        self.assertIsNone(snapshot.scan_advice)

    def test_clean_save_keeps_scan_and_masks_notes(self):
        """
        @purpose 存檔的檔案不必遮蔽時，掃描結果照常帶入，AI 文字先遮蔽
        @given 檔案沒有明文，兩段 AI 文字夾帶虛構明文
        @step 載入存檔並讀快照
        @pass 掃描結果在；AI 文字保留說明，但找不到明文
        @story US5.3 BR4.3 BR4.6 NFR4.5
        """
        draft, scan = _saved(_CLEAN_MAIN)
        note = f"請檢查設定\npassword={_PLAIN}"
        self.session.remember_saved(1, 1, draft, note, note, scan)
        snapshot = self.session.snapshot(1, 1)
        self.assertEqual(snapshot.latest_scan.report_id, "report-1")
        for text in (snapshot.advice, snapshot.scan_advice):
            self.assertEqual(text, "請檢查設定\npassword=REDACTED")

    def test_loading_never_replaces_the_draft_in_memory(self):
        """
        @purpose 記憶體已有草稿時檔案不換；只有存檔不必遮蔽才補上缺少的 AI 文字與掃描
        @given 記憶體已有同一份草稿，存檔分別含與不含明文
        @step 載入存檔
        @pass 草稿內容不變；含明文的存檔什麼都不補，乾淨的存檔補上遮蔽後的 AI 文字與掃描
        @story US5.3 BR4.3 BR4.6
        """
        for main, expected in ((_SECRET_MAIN, None), (_CLEAN_MAIN, "token=REDACTED")):
            self.setUp()
            with self.subTest(main=main):
                self.session.remember_saved(1, 1, _saved("a = 1\n")[0])
                draft, scan = _saved(main)
                note = f"token={_PLAIN}"
                self.session.remember_saved(1, 1, draft, note, note, scan)
                snapshot = self.session.snapshot(1, 1)
                self.assertEqual(snapshot.draft.files[0].content, "a = 1\n")
                self.assertEqual(snapshot.advice, expected)
                self.assertEqual(snapshot.scan_advice, expected)
                self.assertEqual(snapshot.latest_scan is not None, expected is not None)

    def test_rewrite_lists_files_masked_earlier(self):
        """
        @purpose 執行改寫列出這份草稿被遮蔽過的檔案，重複執行也一樣
        @given 以三種方式存入 variables.tf 與 main.tf 含明文的草稿
        @step 掃描後連續執行改寫兩次
        @pass 兩次清單都依檔案順序列出這兩個檔案
        @story US5.3 BR4.4
        """
        files = _files(_SECRET_MAIN, 'variable "api_key" {\n  default = "example-8y"\n}\n')
        for how in ("generate", "replace", "load"):
            self.setUp()
            with self.subTest(how=how):
                if how == "load":
                    self.session.remember_saved(
                        1, 1, Draft("saved-1", 1, 1, "succeeded", files, "")
                    )
                else:
                    self.session.generator = lambda resources: list(files)
                    self.session.generate(1, 1, _WEB)
                if how == "replace":
                    self.session.replace_files(1, 1, list(files))
                self.session.scan(1, 1)
                for _ in range(2):
                    result, _draft = self.session.rewrite(1, 1)
                    self.assertEqual(result.rewritten_paths, ["main.tf", "variables.tf"])

    def test_new_draft_starts_a_new_list(self):
        """
        @purpose 換成乾淨的草稿或換圖後，改寫清單重新開始
        @given 先存入含明文的草稿，再存回乾淨的檔案；另一次改為換圖後載入乾淨的存檔
        @step 掃描後執行改寫
        @pass 清單是空的
        @story US5.3 BR4.4
        """
        for how in ("replace", "switch"):
            self.setUp()
            with self.subTest(how=how):
                self._use("generate", _SECRET_MAIN)
                if how == "replace":
                    self.session.replace_files(1, 1, _files())
                else:
                    self.session.snapshot(1, 2)
                    self.session.remember_saved(1, 1, _saved(_CLEAN_MAIN)[0])
                self.session.scan(1, 1)
                result, _draft = self.session.rewrite(1, 1)
                self.assertEqual(result.rewritten_paths, [])

    def test_masking_failure_keeps_the_draft_and_hides_the_cause(self):
        """
        @purpose 遮蔽失敗時操作失敗，原草稿不變，錯誤不帶出原因的文字
        @given 已有草稿；遮蔽丟出含明文的例外
        @step 產生、存回、載入、改寫，以及遮蔽 AI 文字
        @pass 代碼符合各操作；草稿不變；錯誤、連帶的例外與日誌都沒有明文
        @story US5.3 BR4.2 BR5.1 NFR4.3 NFR4.4
        """
        self.session.generate(1, 1, _WEB)
        self.session.scan(1, 1)
        before = self.session.snapshot(1, 1)
        note = _saved(_CLEAN_MAIN)[0]
        actions = [
            ("generate_failed", lambda: self.session.generate(1, 1, _WEB)),
            ("rewrite_failed", lambda: self.session.replace_files(1, 1, _files(_SECRET_MAIN))),
            ("rewrite_failed", lambda: self.session.rewrite(1, 1)),
            ("rewrite_failed", lambda: self.session.remember_saved(1, 1, note, "說明")),
            ("rewrite_failed", lambda: self.session.mask_note("說明")),
        ]
        broken = {"side_effect": RuntimeError(f"password = {_PLAIN}")}
        with (
            mock.patch("iac.iac_session.redact_files", **broken),
            mock.patch("iac.iac_session.redact_text", **broken),
            self.assertLogs(level="INFO") as captured,
        ):
            logging.getLogger("cloud360.iac").info("start")
            for index, (code, action) in enumerate(actions):
                with self.subTest(index=index):
                    with self.assertRaises(IacGateError) as failed:
                        action()
                    error = failed.exception
                    self.assertEqual(error.code, code)
                    self.assertIsNone(error.__cause__)
                    self.assertIsNone(error.__context__)
                    self.assertNotIn(_PLAIN, f"{error.message} {error.reason}")
        self.assertNotIn(_PLAIN, "\n".join(captured.output))
        after = self.session.snapshot(1, 1)
        self.assertEqual(after.draft, before.draft)
        self.assertEqual(after.latest_scan, before.latest_scan)

    def test_failed_load_is_not_an_empty_draft(self):
        """
        @purpose 空的工作區載入存檔失敗時回報錯誤，不留下半套草稿
        @given 記憶體沒有草稿；遮蔽丟出例外
        @step 載入存檔
        @pass 代碼 rewrite_failed；之後的快照沒有草稿
        @story US5.3 BR4.2
        """
        with mock.patch("iac.iac_session.redact_files", side_effect=RuntimeError("x")):
            with self.assertRaises(IacGateError) as failed:
                self.session.remember_saved(1, 1, _saved(_CLEAN_MAIN)[0])
        self.assertEqual(failed.exception.code, "rewrite_failed")
        self.assertIsNone(self.session.snapshot(1, 1).draft)

    def test_size_is_checked_before_and_after_masking(self):
        """
        @purpose 遮蔽前或遮蔽後超過大小都拒絕，太大的內容不執行遮蔽
        @given 上限縮小；一份原本就太大，另一份換成參照寫法後才太大
        @step 產生、存回、載入，以及改寫
        @pass 代碼都是 slot_too_large，原草稿不變；太大的內容沒有進入遮蔽
        @story US5.3 BR4.2 NFR7.3
        """
        grows = 'password = "a1"\n'
        kept = self.session.generate(1, 1, _WEB)
        self.session.scan(1, 1)
        for main, limit, reaches_masking in (
            ("x" * 400, 300, False),
            (grows, len(grows) + 60, True),
        ):
            actions = {
                "generate": lambda main=main: self._generate_with(main),
                "replace": lambda main=main: self.session.replace_files(1, 1, _files(main)),
                "load": lambda main=main: self.session.remember_saved(1, 1, _saved(main)[0]),
            }
            for name, action in actions.items():
                with (
                    self.subTest(name=name, reaches_masking=reaches_masking),
                    mock.patch("iac.iac_session.SLOT_LIMIT_BYTES", limit),
                    mock.patch(
                        "iac.iac_session.redact_files", side_effect=redact_files
                    ) as masking,
                ):
                    with self.assertRaises(IacGateError) as failed:
                        action()
                    self.assertEqual(failed.exception.code, "slot_too_large")
                    self.assertEqual(masking.called, reaches_masking)
        self.assertEqual(self.session.snapshot(1, 1).draft, kept)
        with mock.patch("iac.iac_session.SLOT_LIMIT_BYTES", 10):
            with self.assertRaises(IacGateError) as failed:
                self.session.rewrite(1, 1)
        self.assertEqual(failed.exception.code, "slot_too_large")

    def _generate_with(self, main: str):
        self.session.generator = lambda resources: _files(main)
        return self.session.generate(1, 1, _WEB)

    def test_masking_does_not_hold_the_lock(self):
        """
        @purpose 遮蔽進行時，其他人的操作不必等
        @given 使用者 1 的存回停在遮蔽步驟
        @step 使用者 2 讀快照
        @pass 遮蔽還沒結束，快照就回來了
        @story US5.3 NFR7.1
        """
        self.session.generate(1, 1, _WEB)
        entered, release = threading.Event(), threading.Event()

        def _slow(files):
            entered.set()
            release.wait(5)
            return redact_files(files)

        with mock.patch("iac.iac_session.redact_files", side_effect=_slow):
            writer = threading.Thread(target=lambda: self.session.replace_files(1, 1, _files()))
            reader = threading.Thread(target=lambda: self.session.snapshot(2, 2))
            writer.start()
            try:
                self.assertTrue(entered.wait(5))
                reader.start()
                reader.join(timeout=2)
                self.assertFalse(reader.is_alive())
            finally:
                release.set()
                writer.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
