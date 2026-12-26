"""
產圖與共編的日誌、畫面錯誤訊息與評分結果不含內容（US3.6；BR5.1、NFR4.1、NFR4.3）。

把特定字串放進要求、圖、AI 回覆與例外，再檢查全部日誌都找不到。
"""

from __future__ import annotations

import logging
import unittest
from collections.abc import Awaitable, Callable
from typing import Any
from unittest.mock import MagicMock, patch

from langchain_core.messages import AIMessage

from tests.helpers import backend_dir  # noqa: F401 — 補上路徑與 psycopg 替身
from tests.test_design_isolation import (
    ScriptedLLM,
    ask,
    collab,
    context,
    draw_call,
    fake_design_agent,
    fake_review,
    run,
    score_payload,
)
from tests.test_diagram_icons import CATALOGUE, _client_returning, _response

from services import design_agent, wa_collab_orchestrator, wa_lens_engine, wa_score_service
from services import review_agent
from services.design_conversation import DesignConversationStore, DesignTarget
from services.diagram_builder import fetch_icon_from_n8n
from services.progress_channel import DuplicateChannelKey

#: 不得出現在任何日誌或錯誤訊息的字串。
IN_REQUEST = "要求內容甲"
IN_DIAGRAM = "圖面內容乙"
IN_REPLY = "回覆內容丙"
IN_ERROR = "例外內容丁"
NODE_NAME = "secretnode"
WORK_ID = "work-id-secret-01"
FORBIDDEN = (IN_REQUEST, IN_DIAGRAM, IN_REPLY, IN_ERROR, NODE_NAME, WORK_ID)

XML = f'<mxGraphModel><root><mxCell id="1" value="{IN_DIAGRAM}"/></root></mxGraphModel>'


class SecretError(Exception):
    """例外文字含有不得外流的內容。"""

    def __init__(self) -> None:
        super().__init__(IN_ERROR)


class DesignLoggingTests(unittest.IsolatedAsyncioTestCase):
    async def _capture(self, action: Callable[[], Awaitable[Any]]) -> tuple[Any, str]:
        """執行並收集所有記錄器的輸出（含堆疊），確認不含任何特定字串。"""
        with self.assertLogs(level=logging.DEBUG) as logs:
            logging.getLogger("cloud360.test").info("開始")
            result = await action()
        output = "\n".join(logs.output)
        for text in FORBIDDEN:
            self.assertNotIn(text, output)
        return result, output

    def _assert_messages_are_clean(self, events: list[dict[str, Any]]) -> list[str]:
        """錯誤與進度訊息不含例外內容；回傳錯誤訊息。"""
        shown = [e for e in events if e["type"] in ("error", "progress")]
        for event in shown:
            self.assertNotIn(IN_ERROR, event["content"])
        return [e["content"] for e in shown if e["type"] == "error"]

    async def test_design_run_logs_contain_no_content(self):
        """
        @purpose 產圖成功與失敗的日誌都不含要求、圖、AI 回覆、例外與工作編號（NFR4.1、NFR4.3）
        @given 要求、目前的圖、AI 回覆、例外與工作編號各含特定字串
        @step 成功產圖 | 日誌找不到任何特定字串
        @step 產圖工具失敗、AI 呼叫失敗 | 畫面是固定文字；日誌只有錯誤類別
        @step 以未存檔的工作編號產圖 | 日誌找不到工作編號
        @pass 四種情況的日誌與錯誤訊息都乾淨
        @story US3.6
        """

        async def broken_xml(*_args: Any, **_kwargs: Any) -> str:
            raise SecretError()

        async def design(llm: ScriptedLLM, target: DesignTarget, **fakes: Any) -> list[dict]:
            ctx = design_agent.DesignContext(1, target, "brain", True)
            with fake_design_agent(llm, DesignConversationStore(), **fakes):
                return await run(ask(f"{IN_REQUEST}{XML}"), ctx)

        diagram, work = DesignTarget.for_diagram(12), DesignTarget.for_work(WORK_ID)
        reply = AIMessage(content=IN_REPLY)

        events, _ = await self._capture(lambda: design(ScriptedLLM(draw_call(), reply), diagram))
        self.assertIn(IN_REPLY, [e["content"] for e in events])

        events, output = await self._capture(
            lambda: design(ScriptedLLM(draw_call(), reply), diagram, build_xml=broken_xml)
        )
        self.assertEqual(self._assert_messages_are_clean(events), ["產圖發生錯誤"])
        self.assertIn("SecretError", output)

        events, output = await self._capture(lambda: design(ScriptedLLM(SecretError()), diagram))
        self.assertEqual(
            self._assert_messages_are_clean(events), ["發生未預期錯誤，請稍後再試。"]
        )
        self.assertIn("SecretError", output)

        await self._capture(lambda: design(ScriptedLLM(), work))

    async def test_scoring_failures_show_fixed_messages(self):
        """
        @purpose 評分失敗時，畫面用固定文字，日誌只記錯誤類別（NFR4.1）
        @given 評分拋出含特定字串的例外
        @step 第 1 輪評分失敗 | 顯示「評核失敗，請稍後再試。」
        @step 第 2 輪評分失敗 | 顯示「第 2 輪評核失敗，沿用第 1 輪分數。」，仍以第 1 輪分數完成
        @pass 兩輪的訊息固定，日誌只有錯誤類別
        @story US3.6
        """
        for fail_on, expected in (
            (1, "評核失敗，請稍後再試。"),
            (2, "第 2 輪評核失敗，沿用第 1 輪分數。"),
        ):
            with self.subTest(round=fail_on):
                calls = {"n": 0}

                async def score(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
                    calls["n"] += 1
                    if calls["n"] == fail_on:
                        raise SecretError()
                    return score_payload(passed=False)

                async def action() -> list[dict[str, Any]]:
                    with (
                        fake_design_agent(ScriptedLLM(), DesignConversationStore()),
                        fake_review(),
                        patch.object(wa_collab_orchestrator, "score_xml", score),
                    ):
                        return await collab(IN_REQUEST, context(entry="dialog"))

                events, output = await self._capture(action)
                self.assertIn(expected, [e.get("content") for e in events])
                self._assert_messages_are_clean(events)
                self.assertIn("SecretError", output)
                self.assertEqual(events[-1]["type"] == "complete", fail_on == 2)

    async def test_review_speech_and_persist_failures_log_error_class_only(self):
        """
        @purpose 評核發言失敗與保存評核失敗的日誌只記錯誤類別（NFR4.1）
        @given 評核代理與資料庫寫入都拋出含特定字串的例外
        @step 執行評核發言 | 改用規則產生的建議
        @step 保存評核 | 回傳 None 並復原交易
        @pass 兩者的日誌都只有錯誤類別
        @story US3.6
        """

        async def broken(*_args: Any, **_kwargs: Any):
            raise SecretError()
            yield ""

        async def speak() -> list[dict[str, Any]]:
            with patch.object(wa_collab_orchestrator, "run_review_agent", broken):
                return [
                    e
                    async for e in wa_collab_orchestrator._review_speak(
                        {}, score_payload(passed=False), round_no=1
                    )
                ]

        events, output = await self._capture(speak)
        self.assertTrue(events[-1]["content"])
        self.assertIn("SecretError", output)

        db = MagicMock()
        db.commit.side_effect = SecretError()

        async def persist() -> Any:
            return wa_collab_orchestrator._persist_review(
                db,
                MagicMock(id=1),
                diagram=None,
                xml=XML,
                provider="aws",
                score_payload=score_payload(passed=True),
                status_note="note",
            )

        result, output = await self._capture(persist)
        self.assertIsNone(result)
        db.rollback.assert_called_once()
        self.assertIn("SecretError", output)

    async def test_duplicate_progress_key_logs_error_class_only(self):
        """
        @purpose 進度通道的鍵重複時，日誌只記錯誤類別，畫面用固定文字（NFR4.1）
        @given 開啟進度通道時拋出重複的例外
        @step 執行共編 | 收到「系統忙碌中，請稍後再試。」
        @pass 日誌沒有堆疊
        @story US3.6
        """

        async def action() -> list[dict[str, Any]]:
            with patch.object(
                wa_collab_orchestrator.ProgressChannel,
                "open",
                side_effect=DuplicateChannelKey(IN_ERROR),
            ):
                return await collab(IN_REQUEST, context(entry="dialog"))

        events, output = await self._capture(action)
        self.assertEqual(events[-1], {"type": "error", "content": "系統忙碌中，請稍後再試。"})
        self.assertIn("DuplicateChannelKey", output)
        self.assertNotIn("Traceback", output)

    async def test_review_and_lens_agents_log_error_class_only(self):
        """
        @purpose 評核代理與評分代理失敗時，日誌只記錯誤類別（NFR4.1）
        @given AI 呼叫拋出含特定字串的例外
        @step 執行評核代理 | 例外照常往外拋
        @step 執行評分代理 | 例外照常往外拋
        @pass 日誌只有錯誤類別，沒有堆疊
        @story US3.6
        """

        class BrokenGraph:
            async def ainvoke(self, *_args: Any, **_kwargs: Any) -> Any:
                raise SecretError()

            async def astream(self, *_args: Any, **_kwargs: Any):
                raise SecretError()
                yield None

        async def review() -> None:
            with (
                patch.object(review_agent, "_compile_review_graph", return_value=BrokenGraph()),
                self.assertRaises(SecretError),
            ):
                async for _ in review_agent.run_review_agent({}, {"findings": []}):
                    pass

        async def lens() -> None:
            with (
                patch("services.llm_provider.llm_auth_ready", return_value=True),
                patch.object(wa_lens_engine, "_compile_lens_graph", return_value=BrokenGraph()),
                self.assertRaises(SecretError),
            ):
                await wa_lens_engine.answer_lens_with_agent({}, wa_lens_engine.load_lens())

        for action in (review, lens):
            with (
                self.subTest(action.__name__),
                patch("services.langgraph_runtime.chat_model", return_value=MagicMock()),
            ):
                _, output = await self._capture(action)
                self.assertIn("SecretError", output)
                self.assertNotIn("Traceback", output)

    async def test_score_fallback_note_is_fixed(self):
        """
        @purpose 評分改用備援時，評分結果只留固定的說明（NFR4.1）
        @given 評分代理拋出含特定字串的例外
        @step 對含特定字串的圖評分 | 以規則完成評分，lens_note 為 agent_fallback_heuristic
        @pass 評分的說明與日誌都不含例外內容
        @story US3.6
        """

        async def broken(*_args: Any, **_kwargs: Any) -> Any:
            raise SecretError()

        async def action() -> dict[str, Any]:
            with (
                patch.object(wa_score_service, "answer_lens_with_agent", broken),
                patch.object(
                    wa_score_service,
                    "resolve_active_lens",
                    return_value=wa_lens_engine.load_lens(),
                ),
            ):
                return await wa_score_service.score_xml(MagicMock(), XML, provider="aws")

        payload, output = await self._capture(action)
        self.assertEqual(payload["lens_note"], "agent_fallback_heuristic")
        self.assertIn("SecretError", output)

    async def test_icon_lookup_logs_contain_no_node_name(self):
        """
        @purpose 取得圖示的日誌只有供應商、狀態碼、目錄筆數與錯誤類別（NFR4.1）
        @given 節點名稱與圖示服務的回應各含特定字串
        @step 依序遇到成功、HTTP 錯誤、目錄查無、沒有 SVG、不是 JSON、連線失敗 | 都回傳圖示或佔位圖
        @step 供應商是 AI 自行填寫的其他文字 | 日誌記為 other
        @pass 每一種情況的日誌都不含節點名稱、回應內容與例外內容
        @story US3.6
        """
        named = [{"icon_name": NODE_NAME}]
        not_json = _response(text=IN_REPLY)
        not_json.json.side_effect = SecretError()
        broken = _client_returning(_response())
        broken.post.side_effect = SecretError()
        cases = [
            ("成功", _client_returning(_response(text="<svg>ok</svg>")), "aws"),
            ("HTTP 錯誤", _client_returning(_response(status_code=503)), "503"),
            ("目錄查無", _client_returning(_response(payload=CATALOGUE)), str(len(CATALOGUE))),
            ("沒有 SVG", _client_returning(_response(payload=named)), "SVG"),
            ("不是 JSON", _client_returning(not_json), "SecretError"),
            ("連線失敗", broken, "SecretError"),
        ]
        env = {"N8N_WEBHOOK_URL": "https://n8n.example/webhook", "DISABLE_ICON_CACHE": "1"}
        for label, client, expected in cases:
            with self.subTest(label), patch.dict("os.environ", env), patch(
                "httpx.AsyncClient", return_value=client
            ):
                svg, output = await self._capture(lambda: fetch_icon_from_n8n(NODE_NAME, "AWS"))
                self.assertIn("<svg", svg)
                self.assertIn(expected, output)
        with patch.dict("os.environ", {**env, "N8N_WEBHOOK_URL": ""}):
            _, output = await self._capture(lambda: fetch_icon_from_n8n("Lambda", IN_REPLY))
        self.assertIn("other", output)


if __name__ == "__main__":
    unittest.main()
