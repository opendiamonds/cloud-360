"""
design_conversation.py — 產圖的設計脈絡，以及使用者對大腦說過的話的保存

職責：
  - `DesignContext`：一次產圖屬於誰、哪一張圖、從哪個入口來。四個欄位都必填、不可變。
  - `DesignConversationStore`：只在記憶體中保存使用者原話，以（使用者、對象、brain）為鍵。
  - `RunOutcome`：判定一次產圖是否成功；只有成功的大腦交辦才保存原話。

邊界：不讀資料庫、不連外、不寫檔案、不知道 HTTP，也不判斷權限（由路由負責）。

保存元件的操作都是同步的，中間沒有等待，所以在單一事件迴圈中不需要鎖。
**只能從事件迴圈呼叫**；日後若要從背景執行緒使用，必須先加鎖。
"""

from __future__ import annotations

import logging
from collections import OrderedDict
from dataclasses import dataclass
from typing import Literal, Union, get_args

logger = logging.getLogger("cloud360.design_conversation")

DesignEntry = Literal["dialog", "brain"]
TargetKind = Literal["diagram", "work"]

# 上限集中在這裡；前四個是建立元件時的參數，測試用較小的數字。
MAX_CHARS_PER_UTTERANCE = 2_000
MAX_UTTERANCES = 20
MAX_CONVERSATIONS_PER_USER = 20
MAX_CONVERSATIONS = 500
#: 一次產圖最多帶入的字數（所有原話合計）。
MAX_READ_CHARS = 8_000


@dataclass(frozen=True)
class DesignTarget:
    """產圖的對象。種類是鍵的一部分：圖 12 與工作編號 "12" 是不同的對象。"""

    kind: TargetKind
    value: Union[int, str]

    @classmethod
    def for_diagram(cls, diagram_id: int) -> "DesignTarget":
        return cls("diagram", diagram_id)

    @classmethod
    def for_work(cls, work_id: str) -> "DesignTarget":
        return cls("work", work_id)

    @property
    def diagram_id(self) -> int | None:
        return self.value if isinstance(self.value, int) else None


@dataclass(frozen=True)
class DesignContext:
    """一次產圖的脈絡，由路由依登入身分與請求對象組成。"""

    user_id: int
    target: DesignTarget
    entry: DesignEntry
    include_utterances: bool

    def __post_init__(self) -> None:
        if not isinstance(self.user_id, int) or not isinstance(self.target, DesignTarget):
            raise TypeError("設計脈絡必須指明使用者與對象")
        if self.entry not in get_args(DesignEntry):
            raise ValueError("設計脈絡的入口不正確")


#: 鍵的最後一項固定為 brain：只有對大腦說過的話會被保存，與這次請求的入口無關。
_Key = tuple[int, DesignTarget, Literal["brain"]]


def _key(user_id: int, target: DesignTarget) -> _Key:
    return (user_id, target, "brain")


class DesignConversationStore:
    """使用者原話的記憶體保存。只能以完整的使用者與對象讀寫。"""

    def __init__(
        self,
        *,
        max_chars_per_utterance: int = MAX_CHARS_PER_UTTERANCE,
        max_utterances: int = MAX_UTTERANCES,
        max_conversations_per_user: int = MAX_CONVERSATIONS_PER_USER,
        max_conversations: int = MAX_CONVERSATIONS,
    ) -> None:
        self.max_chars_per_utterance = max_chars_per_utterance
        self.max_utterances = max_utterances
        self.max_conversations_per_user = max_conversations_per_user
        self.max_conversations = max_conversations
        # 由最久沒用排到最近使用；讀取與寫入都算使用。
        self._conversations: OrderedDict[_Key, list[str]] = OrderedDict()

    def __len__(self) -> int:
        return len(self._conversations)

    def read(self, user_id: int, target: DesignTarget) -> list[str]:
        """回傳原話的複本，由舊到新；由最新的開始整則取捨，合計不超過 MAX_READ_CHARS。"""
        key = _key(user_id, target)
        utterances = self._conversations.get(key)
        if utterances is None:
            return []
        self._conversations.move_to_end(key)
        kept: list[str] = []
        total = 0
        for text in reversed(utterances):
            total += len(text)
            if total > MAX_READ_CHARS:
                break
            kept.append(text)
        kept.reverse()
        return kept

    def append(self, user_id: int, target: DesignTarget, text: str) -> bool:
        """加入一則原話，回傳是否已保存；空白內容不保存，與最後一則相同時不重複加入。"""
        if not text.strip():
            return False
        text = text[: self.max_chars_per_utterance]
        key = _key(user_id, target)
        utterances = self._conversations.setdefault(key, [])
        self._conversations.move_to_end(key)
        if not utterances or utterances[-1] != text:
            utterances.append(text)
            del utterances[: -self.max_utterances]
        self._evict(user_id)
        return True

    def _evict(self, user_id: int) -> None:
        mine = [key for key in self._conversations if key[0] == user_id]
        if len(mine) > self.max_conversations_per_user:
            del self._conversations[mine[0]]
        if len(self._conversations) > self.max_conversations:
            self._conversations.popitem(last=False)
            logger.info("design_conversation_evicted count=%d", len(self))


class RunOutcome:
    """一次產圖的結果：自然結束、沒有錯誤，而且有圖或非空白文字才算成功。"""

    def __init__(self) -> None:
        self._error = False
        self._tool_rejected = False
        self._xml = False
        self._text = False
        self._finished = False

    def observe(self, event: dict[str, str]) -> None:
        """記下一則送往畫面的事件。"""
        kind = event.get("type")
        content = event.get("content") or ""
        if kind == "error":
            self._error = True
        elif kind == "xml":
            self._xml = True
            # 工具參數不合格後重試成功：以產出的圖為準。
            self._tool_rejected = False
        elif kind == "message" and content.strip():
            self._text = True

    def tool_rejected(self) -> None:
        """工具參數不合格，工具沒有執行。"""
        self._tool_rejected = True

    def finish(self) -> None:
        """流程自然結束；中斷時不會呼叫。"""
        self._finished = True

    @property
    def succeeded(self) -> bool:
        return (
            self._finished
            and not self._error
            and not self._tool_rejected
            and (self._xml or self._text)
        )


#: 全程序共用的一份；重新啟動後是空的。
design_conversations = DesignConversationStore()
