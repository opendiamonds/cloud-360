"""
設計代理與共編只使用本人、同一張圖的前文（US3.6；BR1.3、BR2、BR3.2、BR3.3）。

以替身取代 AI，直接檢查「實際送給 AI 的內容」。本檔的替身也供
`test_design_logging.py` 與 `test_design_target_api.py` 使用。
"""

from __future__ import annotations

import asyncio
import contextlib
import secrets
import unittest
from collections.abc import Iterator
from typing import Any
from unittest.mock import patch

from hypothesis import given, settings
from hypothesis import strategies as st
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage

from tests.helpers import backend_dir  # noqa: F401 — 補上路徑與 psycopg 替身

from services import design_agent, wa_collab_orchestrator
from services.design_conversation import (
    DesignContext,
    DesignConversationStore,
    DesignTarget,
)
from services.progress_channel import ProgressChannel

LOGGER = "cloud360.design_conversation"
DIAGRAM_XML = "<mxGraphModel><root/></mxGraphModel>"


def draw_call(**overrides: Any) -> AIMessage:
    """AI 要求產圖；`overrides` 可換掉參數，值為 None 代表少給該參數。"""
    args = {"provider": "AWS", "groups": [], "nodes": [], "edges": [], **overrides}
    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": "draw_architecture_diagram",
                "id": f"call-{secrets.token_hex(4)}",
                "args": {k: v for k, v in args.items() if v is not None},
            }
        ],
    )


class ScriptedLLM:
    """AI 替身。依序使用指定的回覆；用完後每次要求都先產圖，再以文字說明。"""

    def __init__(self, *replies: AIMessage | BaseException, explanation: str = "圖已更新") -> None:
        self.replies = list(replies)
        self.explanation = explanation
        self.calls: list[list[BaseMessage]] = []

    def bind_tools(self, _tools: Any) -> "ScriptedLLM":
        return self

    async def ainvoke(self, messages: list[BaseMessage]) -> AIMessage:
        self.calls.append(list(messages))
        if self.replies:
            reply = self.replies.pop(0)
            if isinstance(reply, BaseException):
                raise reply
            return reply
        if isinstance(messages[-1], ToolMessage):
            return AIMessage(content=self.explanation)
        return draw_call()

    @property
    def prompts(self) -> list[str]:
        """每次執行第一次送給 AI 的全部內容，合成一個字串。"""
        return [
            "\n".join(str(m.content) for m in call)
            for call in self.calls
            if not any(isinstance(m, ToolMessage) for m in call)
        ]


async def fake_build_xml(groups, nodes, edges, on_progress=None, provider=None) -> str:
    return DIAGRAM_XML


@contextlib.contextmanager
def fake_design_agent(
    llm: ScriptedLLM,
    store: DesignConversationStore | Any,
    build_xml: Any = fake_build_xml,
) -> Iterator[None]:
    """換掉 AI、佈局引擎與保存元件；設計代理本身走真實程式。"""
    with (
        patch("services.design_agent.ChatAnthropic", side_effect=lambda **_: llm),
        patch("services.design_agent.configure_provider_env"),
        patch("services.design_agent.llm_auth_ready", return_value=True),
        patch("services.design_agent.get_design_model_name", return_value="fake-model"),
        patch("services.design_agent.build_mxgraph_xml", build_xml),
        patch("services.design_agent.design_conversations", store),
    ):
        yield


def score_payload(*, passed: bool) -> dict[str, Any]:
    return {
        "overall_score": 90 if passed else 50,
        "pillar_scores": {},
        "findings": [],
        "high_risk_count": 0,
        "passed": passed,
        "summary": {},
    }


@contextlib.contextmanager
def fake_review(speech: str = "請加強備援", *, passed: bool = False) -> Iterator[None]:
    """換掉評分與評核發言。"""

    async def score(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        return score_payload(passed=passed)

    async def speak(*_args: Any, **_kwargs: Any):
        yield speech

    with (
        patch("services.wa_collab_orchestrator.score_xml", score),
        patch("services.wa_collab_orchestrator.run_review_agent", speak),
    ):
        yield


def context(
    user_id: int = 1,
    diagram_id: int = 12,
    entry: str = "brain",
    include: bool | None = None,
) -> DesignContext:
    return DesignContext(
        user_id=user_id,
        target=DesignTarget.for_diagram(diagram_id),
        entry=entry,  # type: ignore[arg-type]
        include_utterances=entry == "brain" if include is None else include,
    )


def ask(text: str) -> list[dict[str, str]]:
    return [{"role": "user", "content": text}]


async def run(messages: list[dict[str, str]], ctx: Any, **kwargs: Any) -> list[dict[str, str]]:
    key = secrets.token_urlsafe(8)
    ProgressChannel.open(key)
    try:
        return [
            event
            async for event in design_agent.run_design_agent(
                messages, DIAGRAM_XML, request_key=key, design_context=ctx, **kwargs
            )
        ]
    finally:
        ProgressChannel.close(key)


async def collab(text: str, ctx: DesignContext) -> list[dict[str, Any]]:
    return [
        event
        async for event in wa_collab_orchestrator.run_wa_collab(
            None,  # type: ignore[arg-type]
            None,  # type: ignore[arg-type]
            messages=ask(text),
            current_xml=DIAGRAM_XML,
            provider="aws",
            persist_review=False,
            design_context=ctx,
        )
    ]


class DesignAgentIsolationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.store = DesignConversationStore()
        self.target = DesignTarget.for_diagram(12)

    async def test_missing_context_fails_before_calling_ai(self):
        """
        @purpose 沒有指明使用者與對象時立即失敗，不使用共用的對話（BR1.3、NFR6.4）
        @given AI 替身與已有一句話的保存元件
        @step 不給設計脈絡執行 | TypeError
        @step 設計脈絡給 None 執行 | TypeError
        @pass AI 沒有被呼叫
        @story US3.6 AC3.6.4
        """
        self.store.append(1, self.target, "既有的話")
        llm = ScriptedLLM()
        with fake_design_agent(llm, self.store):
            with self.assertRaises(TypeError):
                design_agent.run_design_agent(ask("畫圖"), None, request_key="k")
            with self.assertRaises(TypeError):
                await run(ask("畫圖"), None)
        self.assertEqual(llm.calls, [])

    async def test_runs_do_not_share_anything_beyond_the_stored_utterances(self):
        """
        @purpose 使用者或圖不同時，前一次的要求與回覆都不會送給 AI（BR2.1、BR3.1）
        @given 使用者 1 對圖 12 成功產圖一次
        @step 使用者 2 對圖 12 產圖 | 內容不含使用者 1 的話
        @step 使用者 1 對圖 13 產圖 | 內容不含圖 12 的話
        @step 使用者 1 再對圖 12 產圖 | 內容含先前的話，但不含 AI 先前的回覆
        @pass 只有同一人、同一張圖接得上
        @story US3.6 AC3.6.1、AC3.6.2
        """
        llm = ScriptedLLM(explanation="代號紫藤已完成")
        with fake_design_agent(llm, self.store):
            await run(ask("加上代號青松的快取"), context(1, 12))
            await run(ask("第二人"), context(2, 12))
            await run(ask("另一張圖"), context(1, 13))
            await run(ask("接著改"), context(1, 12))
        first, other_user, other_diagram, same = llm.prompts
        self.assertIn("青松", first)
        self.assertNotIn("青松", other_user)
        self.assertNotIn("青松", other_diagram)
        self.assertIn("青松", same)
        self.assertNotIn("紫藤", same)

    async def test_brain_prompt_separates_earlier_requests_from_this_one(self):
        """
        @purpose 先前的話標明為先前的要求，排在目前的圖與這次的要求之前（BR3.3）
        @given 先前說過一句話；這次的請求附有三則訊息
        @step 以大腦入口執行 | 依序為先前的要求、目前的圖、這次的要求
        @step 檢查指示 | 說明衝突時以這次的要求與目前的圖為準
        @step 檢查這次附上的較早訊息 | 大腦入口只取最後一則使用者訊息
        @step 計算 AI 呼叫次數 | 產圖與說明各 1 次，帶入與保存不另外呼叫（NFR3.1）
        @pass 順序、內容與次數都符合
        @story US3.6 AC3.6.2
        """
        self.store.append(1, self.target, "先前要快取")
        llm = ScriptedLLM()
        messages = [
            {"role": "user", "content": "附上的舊訊息"},
            {"role": "assistant", "content": "附上的舊回覆"},
            {"role": "user", "content": "這次要佇列"},
        ]
        with fake_design_agent(llm, self.store):
            await run(messages, context())
        prompt = llm.prompts[0]
        order = [prompt.index(s) for s in ("先前要快取", DIAGRAM_XML, "這次要佇列")]
        self.assertEqual(order, sorted(order))
        self.assertIn("以這次的要求與目前的圖為準", prompt)
        self.assertNotIn("附上的舊訊息", prompt)
        self.assertNotIn("附上的舊回覆", prompt)
        self.assertEqual(len(llm.calls), 2)

    async def test_dialog_entry_uses_only_the_attached_conversation(self):
        """
        @purpose 一般入口只使用這次附上的對話，不帶入也不保存（BR2.1、BR3.2）
        @given 本人對大腦說過一句話
        @step 以一般入口執行，附上兩則對話 | 內容含附上的對話，不含對大腦說過的話
        @step 檢查保存內容 | 沒有增加
        @pass 一般入口不讀也不寫
        @story US3.6 AC3.6.2
        """
        self.store.append(1, self.target, "對大腦說的")
        llm = ScriptedLLM()
        messages = [
            {"role": "user", "content": "附上的第一句"},
            {"role": "user", "content": "附上的第二句"},
        ]
        with fake_design_agent(llm, self.store):
            await run(messages, context(entry="dialog"))
        prompt = llm.prompts[0]
        self.assertIn("附上的第一句", prompt)
        self.assertIn("附上的第二句", prompt)
        self.assertNotIn("對大腦說的", prompt)
        self.assertEqual(self.store.read(1, self.target), ["對大腦說的"])

    async def test_only_successful_brain_runs_store_the_raw_request(self):
        """
        @purpose 只有成功的大腦交辦會保存，而且只存使用者原話（BR3.2、NFR7.7）
        @given 每種情況各用一份空的保存元件
        @step 產出圖、以文字回問 | 各保存一則原話
        @step 工具失敗後 AI 仍以文字回覆、AI 呼叫失敗、工具參數不合格 | 都不保存
        @step 工具參數不合格，重試後產出圖 | 保存一則
        @step 失敗後以相同的話重試兩次都成功 | 仍只有一則
        @pass 每一種情況的保存內容都符合
        @story US3.6
        """

        async def broken_xml(*_args: Any, **_kwargs: Any) -> str:
            raise RuntimeError("layout")

        bad_args = draw_call(groups=None, nodes="不是清單")
        text = AIMessage(content="需要幾個可用區？")
        cases = [
            ("產出圖", (), fake_build_xml, ["原話"]),
            ("文字回問", (text,), fake_build_xml, ["原話"]),
            ("工具失敗", (), broken_xml, []),
            ("AI 失敗", (RuntimeError("down"),), fake_build_xml, []),
            ("參數不合格", (bad_args, text), fake_build_xml, []),
            ("參數不合格後重試成功", (bad_args, draw_call()), fake_build_xml, ["原話"]),
        ]
        for label, replies, build_xml, expected in cases:
            with self.subTest(label):
                store = DesignConversationStore()
                with fake_design_agent(ScriptedLLM(*replies), store, build_xml):
                    await run(ask("原話"), context())
                self.assertEqual(store.read(1, self.target), expected)

        llm = ScriptedLLM(RuntimeError("down"))
        with fake_design_agent(llm, self.store):
            for _ in range(3):
                await run(ask("原話"), context())
        self.assertEqual(self.store.read(1, self.target), ["原話"])

    async def test_interrupted_run_is_not_stored_and_is_logged_as_failure(self):
        """
        @purpose 連線中斷時不保存原話，並記為一次失敗（NFR7.7、NFR5.2）
        @given 大腦交辦的產圖已送出圖
        @step 在流程結束前關閉串流 | 沒有保存
        @step 檢視日誌 | 一筆 design_run，success=false、saved=false
        @pass 中斷不留下前文，但看得到這次執行
        @story US3.6
        """
        key = "interrupted"
        ProgressChannel.open(key)
        self.addCleanup(ProgressChannel.close, key)
        with fake_design_agent(ScriptedLLM(), self.store), self.assertLogs(
            LOGGER, level="INFO"
        ) as logs:
            stream = design_agent.run_design_agent(
                ask("原話"), None, request_key=key, design_context=context()
            )
            async for event in stream:
                if event["type"] == "xml":
                    break
            await stream.aclose()
        self.assertEqual(self.store.read(1, self.target), [])
        runs = [r.getMessage() for r in logs.records if "design_run" in r.getMessage()]
        self.assertEqual(len(runs), 1)
        self.assertIn("success=false", runs[0])
        self.assertIn("saved=false", runs[0])

    async def test_storage_failure_does_not_affect_the_diagram(self):
        """
        @purpose 保存元件失敗時照常產圖，只記動作與錯誤類別（NFR7.6、NFR7.8）
        @given 讀取與寫入都會拋出例外的保存元件，例外文字含特定字串
        @step 以大腦入口產圖 | 收到圖與說明，沒有錯誤事件
        @step 檢視日誌 | 讀取與寫入各一筆 design_conversation_error，只有錯誤類別
        @pass 使用者看不出差別，日誌沒有例外文字
        @story US3.6
        """

        class BrokenStore:
            def read(self, *_args: Any) -> list[str]:
                raise RuntimeError("例外內容")

            def append(self, *_args: Any) -> bool:
                raise ValueError("例外內容")

        with fake_design_agent(ScriptedLLM(), BrokenStore()), self.assertLogs(
            LOGGER, level="INFO"
        ) as logs:
            events = await run(ask("畫圖"), context())
        self.assertIn({"type": "xml", "content": DIAGRAM_XML}, events)
        self.assertNotIn("error", {e["type"] for e in events})
        warnings = [r.getMessage() for r in logs.records if r.levelname == "WARNING"]
        self.assertEqual(len(warnings), 2)
        self.assertIn("action=read error=RuntimeError", warnings[0])
        self.assertIn("action=write error=ValueError", warnings[1])
        self.assertNotIn("例外內容", "\n".join(logs.output))

    async def test_each_run_logs_exactly_one_design_run(self):
        """
        @purpose 每次執行恰好一筆 design_run，欄位齊全且不含內容（NFR5.2、NFR4.3）
        @given 使用者 1 對圖 12 說過兩句話
        @step 以大腦入口成功執行 | 記入口、使用者編號、圖的編號、成功、帶入 2 則、已保存
        @step 以未存檔的工作編號執行 | 圖的編號記為 -，不出現工作編號
        @pass 兩次執行各一筆，欄位相符
        @story US3.6
        """
        self.store.append(1, self.target, "一")
        self.store.append(1, self.target, "二")
        work = DesignContext(1, DesignTarget.for_work("work-abc-123"), "dialog", False)
        with fake_design_agent(ScriptedLLM(), self.store), self.assertLogs(
            LOGGER, level="INFO"
        ) as logs:
            await run(ask("三"), context())
            await run(ask("四"), work)
        runs = [r.getMessage() for r in logs.records]
        self.assertEqual(
            runs,
            [
                "design_run entry=brain user_id=1 diagram_id=12 success=true included=2 saved=true",
                "design_run entry=dialog user_id=1 diagram_id=- success=true included=0 saved=false",
            ],
        )


class DesignAgentSequenceTests(unittest.TestCase):
    @settings(max_examples=50, deadline=None)
    @given(
        st.lists(
            st.tuples(
                st.sampled_from(["brain", "dialog"]),
                st.integers(1, 2),
                st.sampled_from(["diagram", "work"]),
                st.integers(1, 2),
                st.booleans(),
            ),
            max_size=8,
        )
    )
    def test_any_run_sequence_only_sends_own_successful_brain_requests(self, runs):
        """
        @purpose 任何執行順序下，送給 AI 的只有本人對同一對象成功交辦過的話（BR2.1、BR3.2）
        @given 隨機的執行序列：入口、使用者、圖或未存檔工作、成功或失敗
        @step 依序執行設計代理，每次的要求都有唯一代號 | 大腦入口恰好帶入符合條件的先前要求
        @step 檢查一般入口 | 只有這次的要求
        @pass 沒有任何一次看到別人、別的對象或失敗的要求
        @story US3.6 AC3.6.1、AC3.6.2、AC3.6.4
        """
        store = DesignConversationStore()
        # 圖與工作編號刻意用相同的數字，兩者不能混在一起。
        targets = {
            "diagram": lambda n: DesignTarget.for_diagram(n),
            "work": lambda n: DesignTarget.for_work(str(n) * 8),
        }
        stored: dict[tuple[int, str, int], list[str]] = {}
        codes = [f"代號<{i}>" for i in range(len(runs))]
        for code, (entry, user, kind, number, succeeds) in zip(codes, runs):
            llm = ScriptedLLM() if succeeds else ScriptedLLM(RuntimeError("down"))
            ctx = DesignContext(user, targets[kind](number), entry, entry == "brain")
            with fake_design_agent(llm, store):
                asyncio.run(run(ask(code), ctx))
            earlier = stored.setdefault((user, kind, number), [])
            expected = [*(earlier if entry == "brain" else []), code]
            self.assertEqual([c for c in codes if c in llm.prompts[0]], expected)
            if entry == "brain" and succeeds:
                earlier.append(code)


class CollabIsolationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.store = DesignConversationStore()
        self.target = DesignTarget.for_diagram(12)

    async def test_second_round_continues_the_first_and_the_next_request_does_not(self):
        """
        @purpose 第 2 輪接得上第 1 輪，而且只存在於本次請求（BR2.2）
        @given 第 1 輪未達標，會進入第 2 輪
        @step 執行一次共編 | 第 2 輪依序含原本的要求、第 1 輪的設計說明、評核發言
        @step 另一位使用者對同一張圖執行共編 | 兩輪都不含前一次的要求與說明
        @pass 第 1 輪的說明只在同一次請求內使用
        @story US3.6 AC3.6.1、AC3.6.2
        """
        llm = ScriptedLLM(
            draw_call(), AIMessage(content="已加入代號銀杏的負載平衡")
        )
        with fake_design_agent(llm, self.store), fake_review("請加強備援"):
            await collab("要求代號青松", context(1, entry="dialog"))
            await collab("第二人的要求", context(2, entry="dialog"))
        round1, round2, next1, next2 = llm.prompts
        self.assertNotIn("銀杏", round1)
        order = [round2.index(s) for s in ("青松", "銀杏", "請加強備援")]
        self.assertEqual(order, sorted(order))
        for prompt in (next1, next2):
            self.assertNotIn("青松", prompt)
            self.assertNotIn("銀杏", prompt)

    async def test_empty_design_explanation_is_skipped_in_second_round(self):
        """
        @purpose 第 1 輪沒有設計說明時，第 2 輪不放入空白的訊息（BR2.2）
        @given 第 1 輪只產圖，說明為空
        @step 執行共編到第 2 輪 | 助理的訊息只有評核發言一則
        @pass 沒有空白的助理訊息
        @story US3.6
        """
        llm = ScriptedLLM(draw_call(), AIMessage(content=""))
        with fake_design_agent(llm, self.store), fake_review("請加強備援"):
            await collab("要求", context(entry="dialog"))
        self.assertEqual(llm.prompts[1].count("助理："), 1)

    async def test_collab_reads_brain_utterances_in_both_rounds_without_writing(self):
        """
        @purpose 共編帶入本人對大腦說過、關於這張圖的話，但不寫入（BR2.3）
        @given 使用者 1 對大腦說過一句關於圖 12 的話
        @step 使用者 1 對圖 12 共編 | 兩輪都含這句話；保存內容不變
        @step 不帶入時共編 | 兩輪都不含
        @step 使用者 2 對圖 12 共編 | 兩輪都不含
        @step 計算 AI 呼叫次數 | 帶入與不帶入都是兩輪共 4 次（NFR3.1）
        @pass 只有本人且允許帶入時才讀得到
        @story US3.6 AC3.6.1、AC3.6.2
        """
        self.store.append(1, self.target, "代號青松")
        for user, include, expected in ((1, True, True), (1, False, False), (2, True, False)):
            with self.subTest(user=user, include=include):
                llm = ScriptedLLM()
                with fake_design_agent(llm, self.store), fake_review():
                    await collab("優化", context(user, entry="dialog", include=include))
                self.assertEqual(
                    ["青松" in prompt for prompt in llm.prompts], [expected, expected]
                )
                self.assertEqual(len(llm.calls), 4)
                self.assertEqual(self.store.read(1, self.target), ["代號青松"])
                self.assertEqual(self.store.read(2, self.target), [])

    async def test_each_collab_round_logs_one_design_run(self):
        """
        @purpose 共編每輪各一筆 design_run（NFR5.2）
        @given 第 1 輪未達標
        @step 執行一次共編 | 兩筆 design_run，入口都是 dialog、都沒有保存
        @pass 筆數與輪數相同
        @story US3.6
        """
        with (
            fake_design_agent(ScriptedLLM(), self.store),
            fake_review(),
            self.assertLogs(LOGGER, level="INFO") as logs,
        ):
            await collab("優化", context(entry="dialog"))
        runs = [r.getMessage() for r in logs.records]
        self.assertEqual(len(runs), 2)
        for message in runs:
            self.assertIn("design_run entry=dialog", message)
            self.assertIn("saved=false", message)


if __name__ == "__main__":
    unittest.main()
