"""
設計對話的保存規則（US3.6；BR3.1～BR3.5）。

保存元件是純記憶體元件：不需要資料庫、網路或 AI。上限以較小的數字測試，
預設值另外核對一次。
"""

from __future__ import annotations

import ast
import dataclasses
import unittest
from collections import OrderedDict
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

import services.design_conversation as dc
from services.design_conversation import (
    DesignContext,
    DesignConversationStore,
    DesignTarget,
    RunOutcome,
)

LOGGER = "cloud360.design_conversation"

DIAGRAM_12 = DesignTarget.for_diagram(12)
DIAGRAM_13 = DesignTarget.for_diagram(13)
WORK_12 = DesignTarget.for_work("12")


def _store(**limits: int) -> DesignConversationStore:
    return DesignConversationStore(**limits)


class DesignContextTests(unittest.TestCase):
    def test_context_is_immutable_and_every_field_is_required(self):
        """
        @purpose 設計脈絡沒有預設值，建立後不能更改（BR1.3）
        @given 四個欄位：使用者、對象、入口、是否帶入先前的話
        @step 逐一少給一個欄位建立 | 每次都拋出 TypeError
        @step 使用者編號或對象給 None | 拋出 TypeError
        @step 建立後更改欄位 | 拋出 FrozenInstanceError
        @pass 沒有任何方式得到缺少使用者或對象的脈絡
        @story US3.6 AC3.6.4
        """
        full = {
            "user_id": 1,
            "target": DIAGRAM_12,
            "entry": "brain",
            "include_utterances": True,
        }
        for name in full:
            with self.subTest(missing=name), self.assertRaises(TypeError):
                DesignContext(**{k: v for k, v in full.items() if k != name})
        for name in ("user_id", "target"):
            with self.subTest(none=name), self.assertRaises(TypeError):
                DesignContext(**{**full, name: None})
        with self.assertRaises(ValueError):
            DesignContext(**{**full, "entry": "other"})
        context = DesignContext(**full)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            context.user_id = 2  # type: ignore[misc]


class DesignConversationStoreTests(unittest.TestCase):
    def test_conversations_are_kept_apart_by_user_and_target(self):
        """
        @purpose 使用者、圖、對象種類任一不同，就是另一份對話（BR3.1）
        @given 使用者 1 對圖 12 說過一句話
        @step 以使用者 2 讀圖 12 | 空清單
        @step 以使用者 1 讀圖 13 | 空清單
        @step 以使用者 1 讀工作編號 "12" | 空清單
        @step 以使用者 1 讀圖 12 | 讀到那一句
        @pass 只有完全相同的鍵讀得到
        @story US3.6 AC3.6.1、AC3.6.2、AC3.6.3
        """
        store = _store()
        store.append(1, DIAGRAM_12, "加上快取")
        self.assertEqual(store.read(2, DIAGRAM_12), [])
        self.assertEqual(store.read(1, DIAGRAM_13), [])
        self.assertEqual(store.read(1, WORK_12), [])
        self.assertEqual(store.read(1, DIAGRAM_12), ["加上快取"])

    def test_default_limits(self):
        """
        @purpose 預設上限是核可的數字（NFR7.1～7.4、NFR3.2）
        @given 沒有指定參數的保存元件
        @step 檢視四個上限與讀取的字數上限 | 2,000 字、20 則、20 份、500 份、8,000 字
        @pass 五個數字都相符
        @story US3.6
        """
        store = _store()
        self.assertEqual(
            (
                store.max_chars_per_utterance,
                store.max_utterances,
                store.max_conversations_per_user,
                store.max_conversations,
                dc.MAX_READ_CHARS,
            ),
            (2_000, 20, 20, 500, 8_000),
        )

    def test_long_utterance_is_truncated_before_duplicate_check(self):
        """
        @purpose 先截斷再與最後一則比對，同一句長話不會存成兩則（NFR7.1、BR3.2）
        @given 每則上限 5 字
        @step 寫入兩次只有第 6 字以後不同的內容 | 只留一則，長度 5
        @step 再寫入不同的話，之後重複第一句 | 不相鄰的重複會保留
        @pass 相鄰重複只留一則
        @story US3.6 AC3.6.2
        """
        store = _store(max_chars_per_utterance=5)
        store.append(1, DIAGRAM_12, "一二三四五六")
        store.append(1, DIAGRAM_12, "一二三四五七")
        self.assertEqual(store.read(1, DIAGRAM_12), ["一二三四五"])
        store.append(1, DIAGRAM_12, "改用佇列")
        store.append(1, DIAGRAM_12, "一二三四五")
        self.assertEqual(
            store.read(1, DIAGRAM_12), ["一二三四五", "改用佇列", "一二三四五"]
        )

    def test_blank_utterance_is_not_stored(self):
        """
        @purpose 空白內容不佔用保存空間（BR3.2）
        @given 空的保存元件
        @step 寫入空字串與只有空白的字串 | 沒有保存
        @pass 讀到空清單
        @story US3.6
        """
        store = _store()
        self.assertFalse(store.append(1, DIAGRAM_12, ""))
        self.assertFalse(store.append(1, DIAGRAM_12, " \n "))
        self.assertEqual(store.read(1, DIAGRAM_12), [])

    def test_oldest_utterance_is_dropped_first(self):
        """
        @purpose 一份對話超過則數上限時，丟掉最舊的（NFR7.2、BR3.4）
        @given 每份上限 3 則
        @step 寫入 5 句 | 留下最後 3 句，順序不變
        @pass 讀到第 3～5 句
        @story US3.6
        """
        store = _store(max_utterances=3)
        for n in range(1, 6):
            store.append(1, DIAGRAM_12, f"第{n}句")
        self.assertEqual(store.read(1, DIAGRAM_12), ["第3句", "第4句", "第5句"])

    def test_per_user_limit_evicts_that_users_least_recently_used(self):
        """
        @purpose 每人份數有上限，只影響本人，而且丟掉最久沒用的（NFR7.3、BR3.4）
        @given 每人上限 2 份；使用者 2 有一份更早的對話
        @step 使用者 1 寫圖 1、圖 2，讀圖 1，再寫圖 3 | 圖 2 被丟掉；圖 1 因為剛讀過而保留
        @step 檢視使用者 2 的對話與日誌 | 對話仍在；沒有淘汰紀錄
        @pass 讀取算使用；別人的對話不受影響
        @story US3.6
        """
        store = _store(max_conversations_per_user=2)
        d1, d2, d3 = (DesignTarget.for_diagram(n) for n in (1, 2, 3))
        store.append(2, d1, "別人的話")
        with self.assertNoLogs(LOGGER):
            store.append(1, d1, "圖一")
            store.append(1, d2, "圖二")
            store.read(1, d1)
            store.append(1, d3, "圖三")
        self.assertEqual(store.read(1, d1), ["圖一"])
        self.assertEqual(store.read(1, d2), [])
        self.assertEqual(store.read(1, d3), ["圖三"])
        self.assertEqual(store.read(2, d1), ["別人的話"])

    def test_total_limit_evicts_least_recently_used_and_logs_count_only(self):
        """
        @purpose 總份數有上限，丟掉最久沒用的一份，並記下目前份數（NFR7.4、NFR5.3）
        @given 總上限 2 份
        @step 三位使用者各寫一句 | 第一位的對話被丟掉
        @step 檢視日誌 | 一筆 design_conversation_evicted，只有份數，沒有內容
        @pass 其餘兩份仍在，日誌不含任何一句話
        @story US3.6
        """
        store = _store(max_conversations=2)
        with self.assertLogs(LOGGER, level="INFO") as logs:
            for user in (1, 2, 3):
                store.append(user, DIAGRAM_12, f"內容{user}")
        self.assertEqual(
            [store.read(u, DIAGRAM_12) for u in (1, 2, 3)], [[], ["內容2"], ["內容3"]]
        )
        self.assertEqual(len(logs.records), 1)
        message = logs.records[0].getMessage()
        self.assertIn("design_conversation_evicted", message)
        self.assertIn("count=2", message)
        self.assertNotIn("內容", message)

    def test_read_returns_a_copy_and_overlapping_writes_are_both_kept(self):
        """
        @purpose 兩個請求重疊時，各自以開始時的內容為前文，兩句話都留下（NFR7.5、BR3.5）
        @given 已有一句話
        @step 兩個請求先後讀取，其中一個更改自己讀到的清單 | 保存的內容不變
        @step 兩個請求依序完成並寫入 | 三句話依完成順序排列
        @pass 讀到的是複本，寫入是附加
        @story US3.6 AC3.6.2
        """
        store = _store()
        store.append(1, DIAGRAM_12, "起點")
        first = store.read(1, DIAGRAM_12)
        second = store.read(1, DIAGRAM_12)
        first.append("只在請求內")
        store.append(1, DIAGRAM_12, "後開始先完成")
        store.append(1, DIAGRAM_12, "先開始後完成")
        self.assertEqual(second, ["起點"])
        self.assertEqual(
            store.read(1, DIAGRAM_12), ["起點", "後開始先完成", "先開始後完成"]
        )

    def test_read_keeps_newest_whole_items_within_character_budget(self):
        """
        @purpose 帶入的原話最多 8,000 字，由最新的開始整則取捨（NFR3.2）
        @given 五則各 2,000 字的話，最舊的先寫入
        @step 讀取 | 得到最新的 4 則，共 8,000 字，由舊到新排列，每則完整
        @step 再寫入一則 1 字的話後讀取 | 只剩最新 4 則，沒有被截斷的內容
        @pass 不超過字數上限，且沒有半則
        @story US3.6
        """
        store = _store()
        for ch in "甲乙丙丁戊":
            store.append(1, DIAGRAM_12, ch * 2_000)
        self.assertEqual(
            store.read(1, DIAGRAM_12), [ch * 2_000 for ch in "乙丙丁戊"]
        )
        store.append(1, DIAGRAM_12, "己")
        self.assertEqual(
            store.read(1, DIAGRAM_12), [ch * 2_000 for ch in "丙丁戊"] + ["己"]
        )

    @settings(max_examples=200, deadline=None)
    @given(
        st.lists(
            st.tuples(
                st.integers(min_value=1, max_value=4),
                st.one_of(
                    st.integers(min_value=1, max_value=4).map(DesignTarget.for_diagram),
                    st.sampled_from(["1", "2", "3", "4"]).map(DesignTarget.for_work),
                ),
                st.sampled_from(["read", "append"]),
            ),
            max_size=60,
        )
    )
    def test_any_sequence_only_reads_same_user_and_same_target(self, operations):
        """
        @purpose 任意的使用者、對象與讀寫順序，只讀得到同一人、同一對象的話（BR3.1、NFR10.4）
        @given 隨機產生的讀寫序列，每句話標明是誰對哪個對象說的
        @step 依序執行，對照獨立計算的預期內容 | 每次讀取都是該鍵最近寫入的內容
        @pass 沒有任何一次讀到別的鍵的內容；份數不超過上限
        @story US3.6 AC3.6.1、AC3.6.2、AC3.6.3
        """
        store = _store(
            max_utterances=3, max_conversations_per_user=3, max_conversations=7
        )
        model: OrderedDict[tuple, list[str]] = OrderedDict()
        for n, (user, target, action) in enumerate(operations):
            key = (user, target.kind, str(target.value))
            if action == "append":
                store.append(user, target, f"{key}#{n}")
                model.setdefault(key, []).append(f"{key}#{n}")
                model[key] = model[key][-3:]
                model.move_to_end(key)
                mine = [k for k in model if k[0] == user]
                if len(mine) > 3:
                    del model[mine[0]]
                if len(model) > 7:
                    model.popitem(last=False)
            else:
                got = store.read(user, target)
                self.assertTrue(all(text.startswith(f"{key}#") for text in got))
                self.assertEqual(got, model.get(key, []))
                if key in model:
                    model.move_to_end(key)
            self.assertEqual(len(store), len(model))

    def test_module_depends_only_on_the_standard_library_in_memory(self):
        """
        @purpose 對話只留在記憶體，元件不匯入資料庫、Redis、檔案或網路模組（NFR4.2、NFR10.4）
        @given 保存元件的原始碼
        @step 列出全部匯入的頂層模組 | 只有允許清單內的標準函式庫
        @step 檢視公開方法 | 只有讀取與寫入，沒有列出全部或只用使用者查詢的方法（NFR6.2）
        @pass 沒有清單以外的匯入與方法
        @story US3.6
        """
        tree = ast.parse(Path(dc.__file__).read_text(encoding="utf-8"))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        self.assertLessEqual(
            imported, {"__future__", "collections", "dataclasses", "logging", "typing"}
        )
        public = {
            name
            for name, value in vars(DesignConversationStore).items()
            if callable(value) and not name.startswith("_")
        }
        self.assertEqual(public, {"read", "append"})


class RunOutcomeTests(unittest.TestCase):
    def _succeeded(self,*steps: object, finished: bool = True) -> bool:
        outcome = RunOutcome()
        for step in steps:
            if step == "invalid_args":
                outcome.tool_rejected()
            else:
                outcome.observe(step)  # type: ignore[arg-type]
        if finished:
            outcome.finish()
        return outcome.succeeded

    def test_success_needs_a_clean_finish_with_a_diagram_or_text(self):
        """
        @purpose 只有自然結束、沒有錯誤，而且有圖或文字時才算成功（BR3.2、NFR7.7）
        @given 各種事件序列
        @step 有圖、有文字回問 | 成功
        @step 產圖錯誤後仍有文字、沒有內容、只有空白文字、未結束 | 不成功
        @step 工具參數不合格後只有文字 | 不成功
        @step 工具參數不合格後重試產出圖 | 成功
        @pass 每一種情況都符合
        @story US3.6
        """
        xml = {"type": "xml", "content": "<mxfile/>"}
        text = {"type": "message", "content": "需要幾個可用區？"}
        blank = {"type": "message", "content": " \n"}
        error = {"type": "error", "content": "產圖發生錯誤"}
        progress = {"type": "progress", "content": "規劃中"}
        cases = [
            ("圖與文字", (progress, xml, text), True, True),
            ("只有文字", (text,), True, True),
            ("只有圖", (xml,), True, True),
            ("工具失敗後有文字", (error, text), True, False),
            ("錯誤之後仍有圖", (error, xml, text), True, False),
            ("只有進度", (progress,), True, False),
            ("空白文字", (blank,), True, False),
            ("沒有內容", (), True, False),
            ("沒有自然結束", (xml, text), False, False),
            ("參數不合格後只有文字", ("invalid_args", text), True, False),
            ("參數不合格後重試成功", ("invalid_args", xml, text), True, True),
        ]
        for label, steps, finished, expected in cases:
            with self.subTest(label):
                self.assertEqual(self._succeeded(*steps, finished=finished), expected)


if __name__ == "__main__":
    unittest.main()
