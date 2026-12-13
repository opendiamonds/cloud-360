"""
brain_gateway.py — `U13 brain-gateway`：大腦唯一的 WebSocket 端點（`/api/brain/ws`）

契約（前端與同進程元件依賴，請勿變更；`K-12`、`ADR-0020`）：

| 項目 | 值 |
|---|---|
| 路徑 | `/api/brain/ws`（`main.py` 以 `prefix="/api/brain"` 掛載本模組的 `router`） |
| 請求子協定 | `cloud360.brain.v1` ＋ `bearer.<jwt>`（順序不限；**不讀 query string**） |
| 回應子協定 | 只回送 `cloud360.brain.v1`——token 不進回應標頭（`BR61.4`） |
| 首則訊息 | `hello{v:1}`，10 秒內；載入成功後回 `ready{protocolVersion:1}` |
| 關閉碼 | 4401 認證失敗或到期／4403 無 `K1`／4400 版本不相容／1011 內部錯誤 |
| 未 accept（HTTP 403） | 未提供協定名、全域額滿（200）、每位使用者額滿（10）、握手過頻 |
| `U12` 的 sink | `GatewaySink.emit_session`／`emit_in_turn`／`emit_turn` |
| `U11` 的記憶轉接器 | `MemoryPrefetchAdapter.search`（只讀 `ContextVar`，**無 I/O**） |

本模組的禁令（皆有測試鎖住，見 `tests/test_brain_gateway_limits.py`）：

1. **時間只經 `GatewayTiming`**：`time.monotonic`／`time.time`／`time.sleep`／`asyncio.sleep`／
   `asyncio.wait_for` 只允許出現在 `GatewayTiming` 的預設值（帶入項 9）。
2. **事件迴圈上沒有同步 I/O**：認證、session、對象目錄一律 `asyncio.to_thread`；會呼叫嵌入的
   工作一律走 `MemoryWorker` 的專用執行器（`BR67.5`、`BR67.12`）。
3. **不新增 LLM 呼叫、不直讀表、不碰進度通道與需求欄位**（`NFR13.6`、`NFR13.16`）。
4. **log 只經 `_log`**，欄位只限 `_ALLOWED`：不含 token、使用者文字、回覆、referent、候選標籤
   （`BR67.3`）；例外只記類別名。
5. **送出一律經契約模型**（`NFR13.40`）：不手組訊息 dict。
6. **唯一的成員關係依賴經注入**（ADR-0022 D-6）：本模組不 import 任何成員關係符號；名稱推送、
   對象目錄與直接設定作業對象三條讀取路徑所需的可見性判定，一律由建構時注入的
   `membership_facade_factory(db).project_visibility(principal)` 取得（唯一組裝點 `main.py`）。

單一行程假設（`BR63.1`）：連線登錄與限流都在行程記憶體內；多 worker 會讓扇出與推播**靜默**
失效。守門見 `tests/test_brain_gateway_startup.py`（Dockerfile、compose、範本不得設 worker 數）。
"""

from __future__ import annotations

import asyncio
import contextvars
import enum
import json
import logging
import os
import secrets
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Mapping, Optional, Tuple

from fastapi import APIRouter, HTTPException, WebSocket
from pydantic import ValidationError
from starlette.websockets import WebSocketDisconnect

from services import brain_diagram_creation as creation
from services import brain_entry_services as entry
from services import brain_gateway_rules as rules
from services.auth import get_user_from_token
from services.brain_ws_contract import (
    ClarifyCandidate,
    ClarifyPayload,
    CostCardPayload,
    DonePayload,
    ErrorPayload,
    ReadyPayload,
    SharingModePayload,
    TokenPayload,
    WorkItemsPayload,
    WorkTargetPayload,
    WsClientEnvelope,
    WsClientMessageType,
    WsEnvelope,
    WsServerMessageType,
    WsUnvalidatedEnvelope,
)
from services.embedding_port import EMBEDDING_TIMEOUT_SEC, EmbeddingProviderUnavailable
from services.hierarchy_facade import (
    HierarchyFacade,
    HierarchyForbidden,
    HierarchyNotFound,
    mint_principal,
)
from services.intent_routing import IntentRouter
from services.intent_routing_errors import PlatformSelfModificationRefused
from services.intent_routing_predicate import intents_after_choice
from services.intent_routing_types import Intent, IntentDecision
from services.memory_errors import MemoryForbidden
from services.memory_facade import MemoryFacade
from services.memory_router import memory_session_scope
from services.prompt_guard import REFUSAL_MESSAGE, is_platform_self_modification
from services.rbac import user_can
from services.redis_gateway import RedisGateway, build_redis_client, redis_py_error_types
from services.session_errors import SessionBackendUnavailable
from services.session_store import DEFAULT_MESSAGE_MAX_CHARS, SessionStore, resolve_history_max
from services.session_types import (
    PAGE_SCOPES,
    SEGMENT_IDS,
    SEGMENT_SHARED,
    BrainSession,
    default_page_modes,
)
from services.work_orchestrator import WorkOrchestrator
from services.work_orchestrator_capabilities import KIND_HTTP, CapabilityClient, CapabilityError
from services.work_orchestrator_rules import CAP_ARCHITECTURE

logger = logging.getLogger("cloud360.brain_gateway")

# ---------------------------------------------------------------------------
# 模組常數（NFR13.44：一律常數，不新增環境變數）
# ---------------------------------------------------------------------------

HELLO_WAIT_SEC = 10.0
REVALIDATE_INTERVAL_SEC = 60.0
SEND_TIMEOUT_SEC = 10.0
MEMORY_WORKERS = 4
#: `NFR13.3`：預取等待上限。定值程序與量測表見 code-generation 的 `code-summary.md`。
PREFETCH_WAIT_SEC = 3.0
#: 帶入項 8：寫入路徑等待 = 嵌入逾時 + 5 秒（預設 15 秒，與 functional-design 一致）。
EPISODIC_WAIT_SEC = EMBEDDING_TIMEOUT_SEC + 5.0
#: 261116-brain-create-diagram 修訂 1（契約 C5 錯誤表「建圖逾時」）：建草稿呼叫的期限。
#: 同一連線的訊息依序處理，建圖卡住會擋住該連線後續所有訊息，故必須有上限。逾時視為
#: 「結果不明」：不重試、不交辦。建圖是同進程 ASGI 呼叫加一次 INSERT，15 秒已遠高於正常值。
DIAGRAM_CREATE_TIMEOUT_SEC = 15.0
#: 與 `U11` 的取用值相同（`intent_routing.py` 的 `_REFERENT_MEMORY_KINDS`／`_MEMORY_SEARCH_LIMIT`）；
#: 兩邊一致由 `tests/test_brain_gateway_memory.py` 的契約測試鎖住。
PREFETCH_KINDS: Tuple[str, ...] = ("semantic", "procedure")
PREFETCH_LIMIT = 5
#: 執行器滿而跳過時，每這麼多次記一筆 WARNING 計數（不逐則記，NFR13.37）。
BUSY_LOG_EVERY = 100

CLOSE_REASONS: Mapping[int, str] = {
    4401: "credentials-expired-or-invalid",
    4403: "forbidden",
    1011: "internal-error",
}

TOO_MANY_PROJECTS_MESSAGE = "專案太多，請先在脈絡列選定專案"
CONFLICTING_TARGETS_MESSAGE = "這句話提到了不同的對象，請一次只針對一個對象交辦，或先在脈絡列選定。"

# 261116-brain-create-diagram：大腦新建架構圖的固定回覆（不含使用者原文與圖名）。
#: FR4.1：有 K1 但沒有架構編輯權。
NEED_ARCH_EDIT_MESSAGE = (
    "建立架構圖需要架構編輯權。請向平台管理者申請角色變更（管理者在「使用者角色」頁調整）。"
)
#: FR3.3：名下沒有任何系統；不自動建立專案或系統。
NO_SYSTEM_MESSAGE = (
    "你目前還沒有任何系統，新圖需要掛在系統底下。請先到專案頁（/projects）建立專案與系統，"
    "再請我畫圖。"
)
#: 契約 C5 錯誤表：建圖傳輸錯誤或逾時——結果未知，不重試、不交辦。
CREATE_UNKNOWN_MESSAGE = "新圖是否建立成功不確定，請到工作區確認後再試一次。"
#: 建圖收到明確的非 403 錯誤（4xx／5xx）：沒有建立，不交辦。
CREATE_FAILED_MESSAGE = "新圖沒有建立成功，請稍後再試一次。"
#: 修訂 1（FR4.1）：建圖 403 但不是缺架構編輯權（K2 edit、擁有權、帳號狀態）。
#: repo 內沒有對應 K2 的既有文字（`PHRASES["forbidden"]` 會寫成「沒有使用架構設計的權限」，
#: 又指回架構權限），故另寫；不含系統名或使用者原文。
#: build-and-test（使用者於 code-generation 閘門裁決）：K2 來自角色權限矩陣，專案管理者
#: 改不了，故指向平台管理者檢查角色權限，而不是專案管理者；也不提「架構編輯權」，
#: 以免與 NEED_ARCH_EDIT_MESSAGE 指向同一個原因。
CREATE_FORBIDDEN_MESSAGE = (
    "你沒有在這個系統下建立架構圖的權限。"
    "請改選你可以編輯的系統，或請平台管理者檢查你的角色權限。"
)
#: build-and-test（審查 Minor）：建圖回 404＝系統已不存在或已無法存取；這是永久性的，
#: 不能套「請稍後再試一次」。
CREATE_NOT_FOUND_MESSAGE = (
    "這個系統已不存在或你已無法存取，新圖沒有建立。請重新選取作業對象後再說一次。"
)
#: 契約 C5 錯誤表：切換作業對象失敗——不交辦、草稿保留。
SWITCH_FAILED_MESSAGE = "新圖已建立為草稿，但無法切換到新圖。請在脈絡列選取它後再說一次。"
#: 系統下沒有圖可改、使用者卻選了「修改」（候選失效後重新判定時才可能走到）。
NOTHING_TO_MODIFY_MESSAGE = "這個系統下目前沒有架構圖可以修改。"
#: 路由沒有提供門檻設定時的預設（與 `BRAIN_ROUTER_CONFIDENCE_THRESHOLD` 的現值相同）。
DEFAULT_DIAGRAM_THRESHOLD = 0.7
#: 261213-brain-entry-ux FR4.4：分析後沒有任何有權限且相關的子服務可推薦。不含使用者原文。
NO_RECOMMENDATION_MESSAGE = (
    "我沒辦法從這句話判斷你想使用哪一項功能，也沒有找到你可以使用的相關功能。"
    "你可以換個方式直接告訴我要做什麼，或從側欄選擇功能。"
)
#: 261213-brain-entry-ux FR2.2：入口點選的能力，但使用者沒有對應功能的檢視權限。
ENTRY_FORBIDDEN_MESSAGE = "你目前沒有使用這項功能的權限，請向平台管理者申請角色變更。"
#: 契約 C6 的四種新反問。
DIAGRAM_CLARIFY_KINDS = frozenset(
    {"pick_system", "pick_diagram", "resume_draft_or_new", "new_or_modify"}
)


def not_found_message(referent: str) -> str:
    return f"找不到名為「{referent}」的系統或專案。請在上方脈絡列選定作業對象後再說一次。"


# ---------------------------------------------------------------------------
# log 的唯一出口（BR67.3；observability-design.md §一）
# ---------------------------------------------------------------------------

_ALLOWED = frozenset(
    {
        "connId",
        "sessionKey",
        "turnId",
        "type",
        "code",
        "closeCode",
        "reason",
        "exc",
        "elapsedMs",
        "preClassifyMs",
        "classifyMs",
        "toFirstContentMs",
        "outcome",
        "prefetch",
        "count",
        "skipped",
        # 261116-brain-create-diagram（NFR4）：判定類別與識別碼／類別名——**不含**使用者原文與圖名。
        "category",
        "decision",
        "targetKind",
        "diagramId",
        "kind",
        "status",
        "error",
        # 261213-brain-entry-ux（NFR5）：路由動作分類（delegate／navigate／recommend）——**不含**使用者原文。
        "action",
    }
)


def _log(level: int, event: str, **fields: Any) -> None:
    unknown = set(fields) - _ALLOWED
    if unknown:
        raise ValueError(f"log 欄位不在白名單內：{sorted(unknown)}")
    logger.log(level, "%s " + " ".join(f"{k}=%s" for k in fields), event, *fields.values())


# ---------------------------------------------------------------------------
# 時間注入（帶入項 9；reliability-design.md §一）
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GatewayTiming:
    """全部計時路徑的唯一注入點。只有這裡可以引用真正的時鐘與睡眠。"""

    monotonic: Callable[[], float] = time.monotonic
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    wait_for: Callable[..., Awaitable[Any]] = asyncio.wait_for


def _ms(start: Optional[float], end: Optional[float]) -> Optional[int]:
    if start is None or end is None:
        return None
    return int(round((end - start) * 1000))


# ---------------------------------------------------------------------------
# 認證（BR61.4／BR62.1）
# ---------------------------------------------------------------------------


class AuthStatus(enum.Enum):
    OK = "ok"
    UNAUTHENTICATED = "unauthenticated"
    FORBIDDEN = "forbidden"


@dataclass(frozen=True)
class AuthResult:
    status: AuthStatus
    user_id: Optional[int] = None
    principal: Any = None


# ---------------------------------------------------------------------------
# 連線與登錄（BR63；scalability-design.md §一）
# ---------------------------------------------------------------------------


class Phase(enum.Enum):
    LOADING = "loading"
    READY = "ready"


@dataclass(eq=False)
class Connection:
    """一條已 accept 的連線。token 不進 `repr`（`BR62.2`）。"""

    gateway: "BrainGateway" = field(repr=False)
    ws: Any = field(repr=False)
    conn_id: str = ""
    session_key: str = ""
    user_id: int = 0
    token: str = field(default="", repr=False)
    principal: Any = field(default=None, repr=False)
    phase: Phase = Phase.LOADING
    pending: deque = field(default_factory=deque, repr=False)
    overflowed: bool = False
    dead: bool = False
    registered: bool = False
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)
    revalidate_task: Optional[asyncio.Task] = field(default=None, repr=False)
    pending_clarify: Optional["PendingClarify"] = field(default=None, repr=False)
    # 目前這則訊息開啟（或接續）的輪次：`user_message` 建立 `Turn`、`select_clarify_candidate`
    # 取出待選反問時設定；每則訊息處理前清空。未預期例外時據以判斷錯誤屬於哪一輪（BR2.8 T9）。
    open_turn: Optional["Turn"] = field(default=None, repr=False)

    async def send(self, envelope: WsEnvelope) -> bool:
        """經契約模型序列化後送出；失敗即移出登錄、標記 dead 並主動以 1011 關閉（帶入項 21）。"""
        if self.dead:
            return False
        frame_json = envelope.model_dump_json()
        async with self.send_lock:
            if self.dead:
                return False
            try:
                await self.gateway.timing.wait_for(self.ws.send_text(frame_json), SEND_TIMEOUT_SEC)
                return True
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # 外部邊界（socket）：降級並記 log，不向上拋（BR63.4）
                self._on_send_failure(exc)
                return False

    def _on_send_failure(self, exc: BaseException) -> None:
        gw = self.gateway
        gw.registry.unregister(self)
        self.dead = True
        _log(logging.DEBUG, "send_failed", connId=self.conn_id, exc=type(exc).__name__)
        gw.spawn(gw.close_ws(self.ws, 1011))


class ConnectionRegistry:
    """全域／每 key 佔位計數與已登錄連線。只在事件迴圈執行緒存取；方法皆同步、無 `await`。

    佔位與登錄是兩件事：**佔位**在 handler 一開始（全域）與認證之後、accept 之前（每 key）取得，
    `finally` 釋放；**登錄**在 hello 通過時（phase=loading）建立，是扇出的唯一依據。
    """

    def __init__(
        self,
        *,
        max_total: int = rules.MAX_TOTAL_CONNECTIONS,
        max_per_key: int = rules.MAX_CONNECTIONS_PER_KEY,
    ) -> None:
        self.max_total = max_total
        self.max_per_key = max_per_key
        self.total_slots = 0
        self.key_slots: Dict[str, int] = {}
        self._by_key: Dict[str, List[Connection]] = {}

    def try_reserve_total(self) -> bool:
        if self.total_slots >= self.max_total:
            return False
        self.total_slots += 1
        return True

    def release_total(self) -> None:
        self.total_slots = max(0, self.total_slots - 1)

    def try_reserve_key(self, key: str) -> bool:
        if self.key_slots.get(key, 0) >= self.max_per_key:
            return False
        self.key_slots[key] = self.key_slots.get(key, 0) + 1
        return True

    def release_key(self, key: str) -> None:
        remaining = self.key_slots.get(key, 0) - 1
        if remaining <= 0:
            self.key_slots.pop(key, None)
        else:
            self.key_slots[key] = remaining

    def register(self, conn: Connection) -> None:
        if conn.registered:
            return
        self._by_key.setdefault(conn.session_key, []).append(conn)
        conn.registered = True

    def unregister(self, conn: Connection) -> None:
        if not conn.registered:
            return
        conn.registered = False
        conns = self._by_key.get(conn.session_key, [])
        if conn in conns:
            conns.remove(conn)
        if not conns:
            self._by_key.pop(conn.session_key, None)
        conn.pending.clear()

    def snapshot(self, key: str) -> List[Connection]:
        return list(self._by_key.get(key, ()))

    def registered_count(self) -> int:
        return sum(len(v) for v in self._by_key.values())


# ---------------------------------------------------------------------------
# 記憶預取與執行器（BR67.10／BR67.12；帶入項 5、15、18、19、22）
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MemoryPrefetch:
    user_id: int
    query: str = field(repr=False)
    kinds: Tuple[str, ...]
    hits: Optional[Tuple[Any, ...]] = field(default=None, repr=False)
    #: 合併前必修第 13 項：facade 以 `MemoryForbidden` 拒絕時的 `reason`。非 None 時
    #: 轉接器對同一個 principal 重拋 `MemoryForbidden`，而**不是**當成預取失敗降級。
    forbidden_reason: Optional[str] = None

    @property
    def failed(self) -> bool:
        return self.hits is None


_PREFETCH: contextvars.ContextVar[Optional[MemoryPrefetch]] = contextvars.ContextVar(
    "brain_memory_prefetch", default=None
)


class PrefetchUnavailable(RuntimeError):
    """預取失敗、熔斷、或請求與預取不符。`U11` 依其既有設計降級為不帶記憶分類。"""


@dataclass(frozen=True)
class _PrefetchForbidden:
    """預取工作的回傳值：facade 以 `MemoryForbidden` 拒絕（只帶 `reason`，不帶任何記憶內容）。"""

    reason: str


@dataclass(frozen=True)
class _WriteRefused:
    """語意記憶寫入工作的回傳值：facade 拒絕（`forbidden`）或設定為 fulltext（`fulltext`）。不帶內容。"""

    kind: str
    reason: str


class MemoryPrefetchAdapter:
    """注入 `IntentRouter(memory_facade=...)` 的轉接器。**內部無任何 I/O**：只讀 `ContextVar`。"""

    def search(self, principal: Any, query: str, kinds: Any = None, limit: Optional[int] = None):
        prefetch = _PREFETCH.get()
        if (
            prefetch is not None
            and prefetch.forbidden_reason is not None
            and getattr(principal, "user_id", None) == prefetch.user_id
        ):
            # 授權拒絕不是預取失敗：原樣交給 `U11`，由它向上傳遞（合併前必修第 13 項）。
            raise MemoryForbidden(reason=prefetch.forbidden_reason)
        if prefetch is None or prefetch.failed:
            raise PrefetchUnavailable("no-prefetch")
        if getattr(principal, "user_id", None) != prefetch.user_id or query != prefetch.query:
            raise PrefetchUnavailable("mismatch")
        wanted = tuple(kinds) if kinds is not None else prefetch.kinds
        if not set(wanted) <= set(prefetch.kinds):
            raise PrefetchUnavailable("kinds")
        hits = [h for h in prefetch.hits or () if getattr(h, "kind", None) in wanted]
        return hits[:limit] if limit is not None else hits


class Outcome(enum.Enum):
    OK = "ok"
    FAILED = "failed"
    BREAKER_OPEN = "breaker_open"
    BUSY_SKIPPED = "busy_skipped"


@dataclass(frozen=True)
class MemoryResult:
    outcome: Outcome
    value: Any = None
    exc_name: Optional[str] = None


class MemoryWorker:
    """會呼叫嵌入的工作專用的有界執行器＋熔斷。**執行器與號誌是實例屬性**（帶入項 22）。

    在途上限以「工作執行緒實際結束」計數：號誌在工作函式的 `finally` 歸還，而非 `wait_for`
    逾時之時（帶入項 15）——故執行器的內部佇列恆為空，滿時新工作立即 `BUSY_SKIPPED`。
    """

    def __init__(
        self,
        timing: GatewayTiming,
        *,
        max_workers: int = MEMORY_WORKERS,
        breaker_open_sec: float = rules.BREAKER_OPEN_SEC,
    ) -> None:
        self._timing = timing
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="brain-memory")
        self._slots = threading.BoundedSemaphore(max_workers)
        self.breaker = rules.BreakerState(open_sec=breaker_open_sec)
        self.busy_count = 0

    async def run(self, fn: Callable[[], Any], *, wait_sec: float) -> MemoryResult:
        breaker = self.breaker
        admitted = breaker.admit(self._timing.monotonic())
        if admitted == rules.ADMIT_SKIP:
            return MemoryResult(Outcome.BREAKER_OPEN)
        probing = admitted == rules.ADMIT_PROBE
        if not self._slots.acquire(blocking=False):
            if probing:
                breaker.release_probe()
            self._note_busy()
            return MemoryResult(Outcome.BUSY_SKIPPED)

        slots = self._slots

        def _job():
            try:
                return fn()
            finally:
                slots.release()

        def _release_if_never_ran(done) -> None:
            # 等待逾時或取消時若工作**尚未開始**，執行器的 future 會被成功取消、`_job` 永遠不跑——
            # 位子必須在這裡歸還，否則永久洩漏。已開始的工作取消不了，由 `_job` 的 finally 歸還（恰一次）。
            if done.cancelled():
                slots.release()

        try:
            submitted = self._executor.submit(_job)
        except Exception as exc:  # 例如 shutdown 後的 RuntimeError：位子必須歸還
            slots.release()
            if probing:
                breaker.release_probe()
            self._record_failure(exc)
            return MemoryResult(Outcome.FAILED, exc_name=type(exc).__name__)
        submitted.add_done_callback(_release_if_never_ran)
        future = asyncio.wrap_future(submitted)

        try:
            value = await self._timing.wait_for(future, wait_sec)
        except asyncio.CancelledError:
            # 取消不是記憶失敗：清除探測者身分後原樣重拋（帶入項 19）。
            if probing:
                breaker.release_probe()
            raise
        except Exception as exc:  # 外部依賴邊界：記入熔斷判定，呼叫端降級
            self._record_failure(exc)
            return MemoryResult(Outcome.FAILED, exc_name=type(exc).__name__)

        skipped = breaker.on_success()
        if skipped is not None:
            _log(logging.INFO, "memory_breaker_close", skipped=skipped)
        return MemoryResult(Outcome.OK, value=value)

    def _record_failure(self, exc: BaseException) -> None:
        if self.breaker.on_failure(exc, self._timing.monotonic()):
            _log(logging.WARNING, "memory_breaker_open", exc=type(exc).__name__)

    def _note_busy(self) -> None:
        self.busy_count += 1
        if self.busy_count == 1 or self.busy_count % BUSY_LOG_EVERY == 0:
            _log(logging.WARNING, "memory_busy", count=self.busy_count)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)


# ---------------------------------------------------------------------------
# 一輪與反問（BR64；TurnLedger 在 rules）
# ---------------------------------------------------------------------------


@dataclass(eq=False)
class Turn:
    turn_id: str
    segment: str = SEGMENT_SHARED
    utterance: str = field(default="", repr=False)
    ledger: rules.TurnLedger = field(default_factory=rules.TurnLedger)
    texts: List[str] = field(default_factory=list, repr=False)
    dispatched: bool = False
    write_history: bool = True
    t_received: Optional[float] = None
    t_classify_start: Optional[float] = None
    t_classify_end: Optional[float] = None
    t_first_content: Optional[float] = None
    prefetch: Optional[str] = None
    # build-and-test F2：本輪開始時該段作業對象的三層名稱（`describe_work_target`）。給路由
    # prompt 寫名稱、給「指涉詞是否就是目前對象」的判定用；取不到時為 None（三名稱皆 null）。
    target_names: Optional[Dict[str, Any]] = field(default=None, repr=False)
    # 終止事件（done／error）**實際送達**之後才設為 True（`_send_terminal`）。T9 以它而非
    # `ledger.is_terminal` 判斷「前端是否已收到終止事件」：`ledger.finish()` 先於 done 的送出，
    # 兩者之間拋例外時 ledger 已終止、前端卻什麼都沒收到（審查 review-02 發現 1）。
    terminal_sent: bool = False


@dataclass(eq=False)
class PendingClarify:
    turn: Turn
    kind: str
    candidate_ids: Tuple[str, ...]
    candidates: Mapping[str, Any] = field(default_factory=dict, repr=False)
    targets: Mapping[str, rules.TargetRef] = field(default_factory=dict, repr=False)
    decision: Any = field(default=None, repr=False)
    # build-and-test 第二輪：kind="memory" 時為使用者要記住、尚待確認的那句話（只存在行程內）。
    memory_content: Optional[str] = field(default=None, repr=False)


@dataclass(frozen=True)
class RecommendedChoice:
    """`kind="recommend"` 反問中一個候選在連線上保存的對照（行程內、不序列化）。

    `router_candidate_id`：可交辦的推薦若對應到路由原本的候選，帶回它的 id，使選定後能以
    `intents_after_choice` 還原該候選的 referent 與其他已確定槽位（沿用 intent 反問的還原路徑）。
    """

    service: entry.EntryService
    router_candidate_id: Optional[str] = None


def _mint_turn_id() -> str:
    return secrets.token_urlsafe(16)


# ---------------------------------------------------------------------------
# 交給 U12 的 sink（BR65）
# ---------------------------------------------------------------------------


class GatewaySink:
    """綁 session key 而不綁單一 socket；每次呼叫 `U12` 時新建（`BR65.1`）。"""

    def __init__(
        self,
        gateway: "BrainGateway",
        session_key: str,
        *,
        origin: Optional[Tuple[Connection, Turn]] = None,
        segment_id: Optional[str] = None,
    ) -> None:
        self._gw = gateway
        self._key = session_key
        self._origin = origin
        self._segment = segment_id

    async def emit_session(self, payload: WorkItemsPayload) -> None:
        await self._gw.fanout(self._key, self._gw.envelope(WsServerMessageType.WORK_ITEMS, None, payload))

    async def emit_in_turn(self, turn_id: str, payloads: List[TokenPayload]) -> None:
        origin = self._origin
        if origin is None or origin[1].turn_id != turn_id or not origin[1].ledger.allows("token"):
            _log(logging.WARNING, "in_turn_dropped", turnId=turn_id)
            return
        conn, turn = origin
        for payload in payloads:
            await self._gw.send_turn_message(conn, turn, WsServerMessageType.TOKEN, payload)

    async def emit_turn(self, payloads: List[Any]) -> None:
        gw = self._gw
        turn_id = _mint_turn_id()
        ledger = rules.TurnLedger()
        envelopes = []
        spoken = []
        for payload in payloads:
            if isinstance(payload, TokenPayload):
                kind, msg_type = "token", WsServerMessageType.TOKEN
                spoken.append(payload.text)
            elif isinstance(payload, CostCardPayload):
                kind, msg_type = "cost_card", WsServerMessageType.COST_CARD
            else:
                raise TypeError("emit_turn 只接受 TokenPayload／CostCardPayload")
            if ledger.content(kind):
                envelopes.append(gw.envelope(msg_type, turn_id, payload))
        if ledger.finish() == rules.FINISH_DONE:
            envelopes.append(gw.envelope(WsServerMessageType.DONE, turn_id, DonePayload(turnId=turn_id)))
        else:
            code, message = rules.CODE_EMPTY, rules.ERROR_MESSAGES["empty"]
            envelopes.append(
                gw.envelope(
                    WsServerMessageType.ERROR,
                    turn_id,
                    ErrorPayload(code=code, message=message, turnId=turn_id),
                )
            )
        await gw.fanout_many(self._key, envelopes)
        if self._segment is not None and spoken:
            gw.spawn(gw.append_assistant_background(self._key, self._segment, spoken))


# ---------------------------------------------------------------------------
# 名稱推送的共用小工具（ADR-0022 D-7）
_NO_NAMES = {"projectName": None, "systemName": None, "diagramName": None}


def _snapshot_segment_ids(session: Optional[BrainSession]) -> List[str]:
    """快照會送出 `work_target` 的段：session 內已有的段（依 `SEGMENT_IDS` 順序），無則只有共享段。"""
    segments = (session.segments or {}) if session is not None else {}
    return [s for s in SEGMENT_IDS if s in segments] or [SEGMENT_SHARED]


def _target_triple(session: Optional[BrainSession], segment_id: str) -> Tuple[Any, Any, Any]:
    segment = (session.segments or {}).get(segment_id) if session is not None else None
    return (
        getattr(segment, "project_id", None),
        getattr(segment, "system_id", None),
        getattr(segment, "diagram_id", None),
    )


def _as_optional_int(value: Any) -> Optional[int]:
    try:
        return None if value is None else int(value)
    except (TypeError, ValueError):
        return None


def _current_target(
    session: Optional[BrainSession], segment_id: str, names: Optional[Mapping[str, Any]]
) -> rules.CurrentTarget:
    """該段的作業對象三元組 ＋ 本輪取得的名稱 → `rules.CurrentTarget`（build-and-test F2）。"""
    pid, sid, did = _target_triple(session, segment_id)
    names = names or {}

    def _as_int(value: Any) -> Optional[int]:
        try:
            return None if value is None else int(value)
        except (TypeError, ValueError):
            return None

    return rules.CurrentTarget(
        project_id=_as_int(pid),
        system_id=_as_int(sid),
        diagram_id=_as_int(did),
        project_name=names.get("projectName"),
        system_name=names.get("systemName"),
        diagram_name=names.get("diagramName"),
    )


# ---------------------------------------------------------------------------
# SessionStore 的 hierarchy 轉接器（每次呼叫開獨立 DB session，BR66.1）
# ---------------------------------------------------------------------------


class _HierarchyResolver:
    def __init__(
        self,
        session_factory: Callable[[], Any],
        facade_factory: Callable[[Any], Any],
        *,
        membership_facade_factory: Callable[[Any], Any],
    ) -> None:
        self._session_factory = session_factory
        self._facade_factory = facade_factory
        # ADR-0022 D-6：必填、無預設——預設只能是恆可見（靜默繞過）或恆不可見（大腦失效）。
        self._membership_facade_factory = membership_facade_factory

    def resolve_work_target(self, principal, *, project_id=None, system_id=None, diagram_id=None):
        db = self._session_factory()
        try:
            # `[EPD1]`=A：直接設定作業對象同受 `U23` 可見性守門；判定綁同一個 session。
            return self._facade_factory(db).resolve_work_target(
                principal,
                project_visible=self._membership_facade_factory(db).project_visibility(principal),
                project_id=project_id,
                system_id=system_id,
                diagram_id=diagram_id,
            )
        finally:
            db.close()


def _default_session_factory():
    from database import SessionLocal  # 延遲取得：測試以建構子注入替身

    return SessionLocal()


# ---------------------------------------------------------------------------
# 閘道
# ---------------------------------------------------------------------------


class BrainGateway:
    """行程內唯一的組裝物件，掛在 `app.state.brain_gateway`（`BR67.11`）。"""

    def __init__(
        self,
        *,
        store: Any,
        routers: Mapping[str, Any],
        orchestrator: Any,
        session_factory: Optional[Callable[[], Any]] = None,
        timing: Optional[GatewayTiming] = None,
        memory_facade_factory: Callable[[Any], Any] = MemoryFacade,
        hierarchy_facade_factory: Callable[[Any], Any] = HierarchyFacade,
        membership_facade_factory: Callable[[Any], Any],
        registry: Optional[ConnectionRegistry] = None,
        rate_limiter: Optional[rules.RateLimiter] = None,
        memory_worker: Optional[MemoryWorker] = None,
        prefetch_adapter: Optional[MemoryPrefetchAdapter] = None,
        prefetch_wait_sec: float = PREFETCH_WAIT_SEC,
        episodic_wait_sec: float = EPISODIC_WAIT_SEC,
        diagram_client_factory: Optional[Callable[[str], Any]] = None,
        diagram_create_timeout_sec: float = DIAGRAM_CREATE_TIMEOUT_SEC,
    ) -> None:
        self.diagram_create_timeout_sec = diagram_create_timeout_sec
        self.timing = timing or GatewayTiming()
        # 261116-brain-create-diagram（ADR-008）：`token -> CapabilityClient` 的 async context
        # manager，閘道以使用者 token 建草稿。`build_brain_gateway` 一律注入；為 None 時大腦
        # 新建流程不啟用（沿用既有交辦），讓只測既有行為的替身組裝不必提供它。
        self.diagram_client_factory = diagram_client_factory
        self.store = store
        self.routers = dict(routers)
        self.orchestrator = orchestrator
        self.session_factory = session_factory or _default_session_factory
        self.memory_facade_factory = memory_facade_factory
        self.hierarchy_facade_factory = hierarchy_facade_factory
        # ADR-0022 D-6：唯一的成員關係依賴，必填、無預設（`main.py` 傳 `MembershipFacade`）。
        self.membership_facade_factory = membership_facade_factory
        self.registry = registry or ConnectionRegistry()
        self.rate = rate_limiter or rules.RateLimiter()
        self.memory = memory_worker or MemoryWorker(self.timing)
        self.prefetch_adapter = prefetch_adapter or MemoryPrefetchAdapter()
        self.prefetch_wait_sec = prefetch_wait_sec
        self.episodic_wait_sec = episodic_wait_sec
        self._bg_tasks: set = set()

    # -- 共用工具 ------------------------------------------------------------

    def spawn(self, coro: Awaitable[Any]) -> asyncio.Task:
        task = asyncio.ensure_future(coro)
        self._bg_tasks.add(task)

        def _forget(done: asyncio.Task) -> None:
            self._bg_tasks.discard(done)
            if not done.cancelled() and done.exception() is not None:
                _log(logging.WARNING, "background_failed", exc=type(done.exception()).__name__)

        task.add_done_callback(_forget)
        return task

    @staticmethod
    def envelope(msg_type: WsServerMessageType, turn_id: Optional[str], payload: Any) -> WsEnvelope:
        return WsEnvelope(v=rules.PROTOCOL_VERSION, type=msg_type, turnId=turn_id, payload=payload)

    async def close_ws(self, ws: Any, code: int, reason: Optional[str] = None) -> None:
        try:
            await self.timing.wait_for(ws.close(code=code, reason=reason or CLOSE_REASONS.get(code, "")), SEND_TIMEOUT_SEC)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # socket 已關或已斷：只記 DEBUG
            _log(logging.DEBUG, "close_failed", closeCode=code, exc=type(exc).__name__)

    async def _accept_and_close(self, ws: Any, code: int, reason: Optional[str] = None) -> None:
        await ws.accept(subprotocol=rules.PROTOCOL_NAME)
        await self.close_ws(ws, code, reason)

    async def deliver(self, conn: Connection, envelope: WsEnvelope) -> None:
        """loading 的連線進暫存佇列（判斷與附加之間無 `await`，BR63.6）；ready 的直接送出。"""
        if conn.dead:
            return
        if conn.phase is Phase.LOADING:
            if len(conn.pending) >= rules.PENDING_OUTBOUND_MAX:
                conn.overflowed = True
                self.registry.unregister(conn)
                return
            conn.pending.append(envelope)
            return
        await conn.send(envelope)

    async def fanout(self, key: str, envelope: WsEnvelope) -> None:
        await self.fanout_many(key, [envelope])

    async def fanout_many(self, key: str, envelopes: List[WsEnvelope]) -> None:
        """對該 key 的每條連線依序送出 `envelopes`；**連線之間並行**（審查 R-05）。

        各連線的送出各自有 `SEND_TIMEOUT_SEC` 的上限，一條卡住的分頁不再讓其餘分頁排在它後面
        （依序時最壞延遲是「卡住的分頁數 × 10 秒」）。同一連線上的順序由逐則 `await` 與
        `send_lock` 保證。只有一條連線時直接送，不建 task（也使載入中「判斷與附加」維持在呼叫端
        的同一步內，`NFR13.26`）。
        """
        conns = self.registry.snapshot(key)
        if len(conns) == 1:
            await self._deliver_sequence(conns[0], envelopes)
        elif conns:
            await asyncio.gather(*(self._deliver_sequence(conn, envelopes) for conn in conns))

    async def _deliver_sequence(self, conn: Connection, envelopes: List[WsEnvelope]) -> None:
        for envelope in envelopes:
            if conn.dead:
                return
            await self.deliver(conn, envelope)

    # -- 認證（在 to_thread 內、同一個 DB session）-------------------------------

    def _auth_once(self, token: str, record: bool) -> AuthResult:
        db = self.session_factory()
        try:
            try:
                user = get_user_from_token(token, db, record=record)
            except HTTPException:
                return AuthResult(AuthStatus.UNAUTHENTICATED)
            if not user_can(db, user.role, "K1", "view", authorization_status=user.authorization_status):
                return AuthResult(AuthStatus.FORBIDDEN)
            return AuthResult(AuthStatus.OK, user_id=user.id, principal=mint_principal(user))
        finally:
            db.close()

    # -- 握手（GW-W1）--------------------------------------------------------

    async def handle(self, ws: WebSocket) -> None:
        registry = self.registry
        if not registry.try_reserve_total():  # ← 第一個可能拒絕的敘述，之前無 await（帶入項 7）
            _log(logging.INFO, "ws_refused", reason="global_limit")
            await ws.close()
            return
        conn: Optional[Connection] = None
        key_reserved: Optional[str] = None
        close_code: Optional[int] = None
        try:
            offer = rules.parse_subprotocol_offer(ws.headers.get("sec-websocket-protocol"))
            if not offer.has_protocol_name:
                _log(logging.INFO, "ws_refused", reason="no_protocol")
                await ws.close()
                return
            if offer.bearer_token is None:
                close_code = 4401
                await self._accept_and_close(ws, 4401)
                return
            try:
                auth = await asyncio.to_thread(self._auth_once, offer.bearer_token, True)
            except Exception as exc:  # 認證以外的失敗（DB 不可用等）
                _log(logging.WARNING, "handshake_auth_failed", exc=type(exc).__name__)
                close_code = 1011
                await self._accept_and_close(ws, 1011)
                return
            if auth.status is AuthStatus.UNAUTHENTICATED:
                close_code = 4401
                await self._accept_and_close(ws, 4401)
                return
            if auth.status is AuthStatus.FORBIDDEN:
                close_code = 4403
                await self._accept_and_close(ws, 4403)
                return
            key = rules.session_key_for(auth.user_id)
            if not self.rate.admit_handshake(key, self.timing.monotonic()):
                _log(logging.INFO, "ws_refused", reason="handshake_rate", sessionKey=key)
                await ws.close()
                return
            if not registry.try_reserve_key(key):
                _log(logging.INFO, "ws_refused", reason="per_key_limit", sessionKey=key)
                await ws.close()
                return
            key_reserved = key
            await ws.accept(subprotocol=rules.PROTOCOL_NAME)
            conn = Connection(
                gateway=self,
                ws=ws,
                conn_id=secrets.token_urlsafe(8),
                session_key=key,
                user_id=auth.user_id,
                token=offer.bearer_token,
                principal=auth.principal,
            )
            _log(logging.INFO, "ws_accepted", connId=conn.conn_id)
            close_code = await self._handshake_and_serve(conn)
        except WebSocketDisconnect:
            close_code = close_code or 1000
        finally:
            if conn is not None:
                registry.unregister(conn)
                conn.dead = True
                if conn.revalidate_task is not None:
                    conn.revalidate_task.cancel()
                if conn.pending_clarify is not None:
                    conn.pending_clarify.turn.ledger.end_silent()
                    conn.pending_clarify = None
                self.rate.forget_connection(conn.conn_id)
                self.rate.sweep(self.timing.monotonic())
            if key_reserved is not None:
                registry.release_key(key_reserved)
            registry.release_total()
            if conn is not None or close_code is not None:
                _log(
                    logging.INFO,
                    "ws_closed",
                    connId=conn.conn_id if conn else "",
                    sessionKey=conn.session_key if conn else "",
                    closeCode=close_code,
                )

    async def _handshake_and_serve(self, conn: Connection) -> Optional[int]:
        ws = conn.ws
        # 首則訊息：hello（BR61.8）
        try:
            message = await self.timing.wait_for(ws.receive(), HELLO_WAIT_SEC)
        except TimeoutError:
            await self.close_ws(ws, 4400, rules.close_reason_for_version("invalid"))
            return 4400
        if message.get("type") == "websocket.disconnect":
            return 1000
        hello_frame = message.get("text") or ""
        # hello 也受入站訊框的位元組上限與每連線頻率窗約束（審查 R-04；NFR13.19／NFR13.20）。
        self.rate.admit(conn.session_key, conn.conn_id, False, self.timing.monotonic())
        if len(hello_frame.encode("utf-8")) > rules.MAX_FRAME_BYTES:
            _log(logging.INFO, "frame_rejected", connId=conn.conn_id, reason="too_large", count=1)
            await self.close_ws(ws, 4400, rules.close_reason_for_version("invalid"))
            return 4400
        try:
            data = json.loads(hello_frame)
        except ValueError:
            data = None
        compatible, received = rules.hello_version(data)
        if compatible:
            try:
                WsClientEnvelope.model_validate(data)
            except ValidationError:
                compatible = False
        if not compatible:
            await self.close_ws(ws, 4400, rules.close_reason_for_version(received))
            return 4400

        # 先登錄（loading）再讀取：讀取期間的扇出一定進暫存佇列（BR63.1／BR63.6）
        self.registry.register(conn)
        try:
            session = await asyncio.to_thread(self.store.load, conn.session_key)
            items = await self.orchestrator.list_items(
                conn.principal,
                conn.session_key,
                bearer_token=conn.token,
                sink=GatewaySink(self, conn.session_key),
            )
        except Exception as exc:  # 握手內：任何失敗（含 SessionBackendUnavailable）→ 1011（[GW3]=A）
            self.registry.unregister(conn)
            _log(logging.WARNING, "handshake_load_failed", connId=conn.conn_id, exc=type(exc).__name__)
            await self.close_ws(ws, 1011)
            return 1011
        if conn.overflowed:
            await self.close_ws(ws, 1011)
            return 1011

        # 快照各段作業對象的三層名稱（ADR-0022 D-7）：一次 to_thread、一個 session；
        # `_names_for` 絕不往外拋，失敗只使名稱為 null，不讓握手 1011。
        snapshot_triples = {
            segment_id: _target_triple(session, segment_id) for segment_id in _snapshot_segment_ids(session)
        }
        names = await self._names_for(conn, list(snapshot_triples.values()))
        names_by_segment = {segment_id: names[t] for segment_id, t in snapshot_triples.items()}

        # ready ＋ 快照（只對本連線）。握手期內的未預期例外一律 1011（審查 R-03；[GW3]=A 的握手分界）。
        try:
            if not await conn.send(self.envelope(WsServerMessageType.READY, None, ReadyPayload(protocolVersion=1))):
                return 1011
            for envelope in self._snapshot_envelopes(session, items, names_by_segment):
                if not await conn.send(envelope):
                    return 1011
            # 送出暫存佇列：「確認已空」與「改為 ready」之間無任何 await（帶入項 3；NFR13.26）
            while conn.pending:
                envelope = conn.pending.popleft()
                if not await conn.send(envelope):
                    return 1011
                if conn.overflowed:
                    await self.close_ws(ws, 1011)
                    return 1011
        except Exception as exc:
            self.registry.unregister(conn)
            _log(logging.WARNING, "handshake_unexpected", connId=conn.conn_id, exc=type(exc).__name__)
            await self.close_ws(ws, 1011)
            return 1011
        # 溢位可能發生在 ready 與快照的送出期間（此時佇列已被清空、迴圈不會執行）：
        # 改 ready 前再檢查一次（審查 R-02）。這是同步判斷，不破壞上面的「無 await」保證。
        if conn.overflowed:
            await self.close_ws(ws, 1011)
            return 1011
        conn.phase = Phase.READY
        conn.revalidate_task = self.spawn(self._revalidate_loop(conn))
        _log(logging.INFO, "ws_ready", connId=conn.conn_id, sessionKey=conn.session_key)
        return await self._receive_loop(conn)

    def _snapshot_envelopes(
        self,
        session: Optional[BrainSession],
        items: Any,
        names_by_segment: Mapping[str, Mapping[str, Optional[str]]],
    ) -> List[WsEnvelope]:
        page_modes = dict(default_page_modes())
        if session is not None:
            page_modes.update(session.page_modes or {})
        out = [
            self.envelope(
                WsServerMessageType.SHARING_MODE,
                None,
                SharingModePayload(mode=page_modes.get(scope, "shared"), scope=scope),
            )
            for scope in PAGE_SCOPES
        ]
        for segment_id in _snapshot_segment_ids(session):
            out.append(self._work_target_envelope(session, segment_id, names_by_segment.get(segment_id, _NO_NAMES)))
        out.append(
            self.envelope(
                WsServerMessageType.WORK_ITEMS,
                None,
                WorkItemsPayload(items=[i.model_dump() if hasattr(i, "model_dump") else i for i in items or []]),
            )
        )
        return out

    def _work_target_envelope(
        self,
        session: Optional[BrainSession],
        segment_id: str,
        names: Mapping[str, Optional[str]],
    ) -> WsEnvelope:
        segment = (session.segments or {}).get(segment_id) if session is not None else None

        def _s(value: Optional[int]) -> Optional[str]:
            return None if value is None else str(value)

        return self.envelope(
            WsServerMessageType.WORK_TARGET,
            None,
            WorkTargetPayload(
                projectId=_s(getattr(segment, "project_id", None)),
                systemId=_s(getattr(segment, "system_id", None)),
                diagramId=_s(getattr(segment, "diagram_id", None)),
                segment=segment_id,
                projectName=names.get("projectName"),
                systemName=names.get("systemName"),
                diagramName=names.get("diagramName"),
            ),
        )

    async def _names_for(self, conn: "Connection", triples: List[Tuple[Any, Any, Any]]) -> Dict[tuple, dict]:
        """ADR-0022 D-7：一批作業對象三元組的三層名稱。**絕不往外拋。**

        去重（保序）、一次 `asyncio.to_thread`、一個 DB session、每組呼叫一次
        `describe_work_target`。`HierarchyForbidden` → 該組三名稱 null、**不記 log**（被拒絕是
        正常結果，nfr-design `R-04`）；其他例外 → 該組三名稱 null、記一筆 WARNING
        `work_target_names_failed`（只帶 `connId` 與例外類別名）、`rollback` 後繼續下一組；
        thread 外層失敗 → 全部 null ＋ 一筆 log。名稱不儲存、每次推送重查。
        """
        unique = list(dict.fromkeys(triples))

        def _run() -> Dict[tuple, dict]:
            out = {t: dict(_NO_NAMES) for t in unique}
            try:
                db = self.session_factory()
            except Exception as exc:
                _log(logging.WARNING, "work_target_names_failed", connId=conn.conn_id, exc=type(exc).__name__)
                return out
            try:
                facade = self.hierarchy_facade_factory(db)
                vis = self.membership_facade_factory(db)
                for pid, sid, did in unique:
                    try:
                        out[(pid, sid, did)] = dict(
                            facade.describe_work_target(
                                conn.principal,
                                project_visible=vis.project_visibility(conn.principal),
                                project_id=pid,
                                system_id=sid,
                                diagram_id=did,
                            )
                        )
                    except HierarchyForbidden:
                        pass  # 被拒絕是正常結果，不記（nfr-design R-04）；名稱維持 null
                    except Exception as exc:
                        _log(
                            logging.WARNING,
                            "work_target_names_failed",
                            connId=conn.conn_id,
                            exc=type(exc).__name__,
                        )
                        try:
                            db.rollback()
                        except Exception:  # rollback 再失敗只會使後續組也失敗；本組的 log 已記
                            pass
            finally:
                db.close()
            return out

        try:
            return await asyncio.to_thread(_run)
        except Exception as exc:  # 絕不往外拋：名稱失敗不得讓握手或扇出失敗
            _log(logging.WARNING, "work_target_names_failed", connId=conn.conn_id, exc=type(exc).__name__)
            return {t: dict(_NO_NAMES) for t in unique}

    async def _named_work_target_envelope(
        self, conn: "Connection", session: Optional[BrainSession], segment_id: str
    ) -> WsEnvelope:
        """扇出點共用：取該段三元組的名稱後組 `work_target`（ADR-0022 D-7 的三個扇出點）。"""
        triple = _target_triple(session, segment_id)
        names = await self._names_for(conn, [triple])
        return self._work_target_envelope(session, segment_id, names[triple])

    # -- 背景重驗（BR62.6）---------------------------------------------------

    async def _revalidate_loop(self, conn: Connection) -> None:
        while not conn.dead:
            await self.timing.sleep(REVALIDATE_INTERVAL_SEC)
            if conn.dead:
                return
            try:
                auth = await asyncio.to_thread(self._auth_once, conn.token, False)
            except Exception as exc:  # 非認證類：下一個週期再試，不關閉
                _log(logging.WARNING, "revalidate_failed", connId=conn.conn_id, exc=type(exc).__name__)
                continue
            if auth.status is AuthStatus.OK:
                conn.principal = auth.principal
                continue
            code = 4401 if auth.status is AuthStatus.UNAUTHENTICATED else 4403
            self.registry.unregister(conn)
            conn.dead = True
            _log(logging.INFO, "ws_revoked", connId=conn.conn_id, closeCode=code)
            await self.close_ws(conn.ws, code)
            return

    # -- 接收迴圈（每訊框：大小 → 頻率 → 重驗 → 信封 → 處理）----------------------

    async def _receive_loop(self, conn: Connection) -> Optional[int]:
        ws = conn.ws
        while True:
            if conn.dead:
                return None
            message = await ws.receive()
            if message.get("type") == "websocket.disconnect":
                return int(message.get("code") or 1000)
            if conn.dead:
                return None
            t_received = self.timing.monotonic()
            frame = message.get("text")
            if frame is None:  # 二進位訊框：本端點只收文字
                if await self._reject(conn, "binary", rules.GatewayInvalidRequest()):
                    return 1011
                continue
            if len(frame.encode("utf-8")) > rules.MAX_FRAME_BYTES:
                if await self._reject(conn, "too_large", rules.FrameTooLarge()):
                    return 1011
                continue
            try:
                data = json.loads(frame)
            except ValueError:
                data = None
            is_user_message = isinstance(data, dict) and data.get("type") == WsClientMessageType.USER_MESSAGE.value
            denied = self.rate.admit(conn.session_key, conn.conn_id, is_user_message, t_received)
            if denied is not None:
                if await self._reject(conn, denied, rules.RateLimited()):
                    return 1011
                continue
            # 重驗（BR62.1）：record=True
            try:
                auth = await asyncio.to_thread(self._auth_once, conn.token, True)
            except Exception as exc:  # (c) 其他例外：不關閉，本則不處理
                _log(logging.WARNING, "revalidate_failed", connId=conn.conn_id, exc=type(exc).__name__)
                await self._send_single_error(conn, *rules.error_for(exc))
                continue
            if auth.status is not AuthStatus.OK:
                code = 4401 if auth.status is AuthStatus.UNAUTHENTICATED else 4403
                self.registry.unregister(conn)
                conn.dead = True
                await self.close_ws(ws, code)
                return code
            conn.principal = auth.principal
            # 兩步信封驗證：原始 dict 交給 WsClientEnvelope（BR64.2）
            try:
                if not isinstance(data, dict):
                    raise rules.GatewayInvalidRequest()
                WsUnvalidatedEnvelope.model_validate(data)
                envelope = WsClientEnvelope.model_validate(data)
            except (ValidationError, rules.GatewayInvalidRequest) as exc:
                # BR2.8 T3：不屬於任何輪次（turnId=null）；不碰 pending_clarify——反問等待中格式錯誤的
                # 選擇訊息不算輪內，反問保留、使用者可重選（[GW-MB2]=A）。
                await self._send_single_error(conn, *rules.error_for(exc))
                continue
            conn.open_turn = None
            try:
                await self._dispatch_client_message(conn, envelope, t_received)
            except Exception as exc:  # 未預期例外：封閉表的 error，連線保留（審查 R-03；[GW3]=A）
                _log(logging.WARNING, "message_unexpected", connId=conn.conn_id, exc=type(exc).__name__)
                await self._on_unexpected(conn, exc)
            finally:
                conn.open_turn = None

    async def _on_unexpected(self, conn: Connection, exc: BaseException) -> None:
        """BR2.8 T9：這則訊息已開啟一輪且該輪的終止事件尚未送達 → 以該輪 turnId 結束它；否則 turnId=null。

        不結束那一輪的話，前端會一直等一個永遠不來的終止事件。若該輪正等待反問選擇，
        一併清除待選反問，使之後的選擇走 T5（無待選反問）而不是接續一個已終止的輪。

        判準是 `turn.terminal_sent`（終止事件是否**實際送出**），不是 `ledger.is_terminal`：`_end_turn`
        先 `ledger.finish()` 再送 done，兩者之間的例外會讓 ledger 已終止而前端沒收到任何終止事件
        （review-02 發現 1）。已送過終止事件 → 只回 turnId=null 的 error，絕不送第二個終止事件。
        刻意安靜結束的輪（`ended_silent`，AC1.2.3）依契約不送終止事件，也走 turnId=null。
        """
        turn = conn.open_turn
        if turn is not None and not turn.terminal_sent and turn.ledger.state != rules.TURN_ENDED_SILENT:
            if conn.pending_clarify is not None and conn.pending_clarify.turn is turn:
                conn.pending_clarify = None
            turn.ledger.fail()  # 已因 finish() 終止時為 no-op；送出與否由 terminal_sent 決定
            code, message = rules.error_for(exc)
            await self._send_terminal(
                conn,
                turn,
                self.envelope(
                    WsServerMessageType.ERROR,
                    turn.turn_id,
                    ErrorPayload(code=code, message=message, turnId=turn.turn_id),
                ),
            )
            self._log_turn(turn, f"error:{code}")
            return
        await self._send_single_error(conn, *rules.error_for(exc))

    async def _reject(self, conn: Connection, reason: str, exc: BaseException) -> bool:
        """被拒訊框：回一則 error，並計入關閉門檻（帶入項 29）。回傳是否已關閉連線。"""
        count = self.rate.note_rejected(conn.conn_id, self.timing.monotonic())
        _log(logging.INFO, "frame_rejected", connId=conn.conn_id, reason=reason, count=count)
        if count >= self.rate.reject_threshold:
            self.registry.unregister(conn)
            conn.dead = True
            await self.close_ws(conn.ws, 1011)
            return True
        await self._send_single_error(conn, *rules.error_for(exc))
        return False

    async def _send_single_error(self, conn: Connection, code: str, message: str) -> None:
        """不屬於任何輪次的錯誤（BR2.8 T1–T5、T7）：envelope 與 payload 的 turnId 一律為 null。

        契約逐字要求伺服器**不得**為非輪次錯誤捏造 turnId（`brain_ws_contract.py` 的 `ErrorPayload`）；
        輪內錯誤一律走 `_fail_turn`／`_end_turn`，帶該輪的 turnId。
        """
        await conn.send(
            self.envelope(WsServerMessageType.ERROR, None, ErrorPayload(code=code, message=message, turnId=None))
        )

    async def _dispatch_client_message(self, conn: Connection, envelope: WsClientEnvelope, t_received: float) -> None:
        kind = envelope.type
        payload = envelope.payload
        if kind is WsClientMessageType.USER_MESSAGE:
            await self._on_user_message(conn, payload, t_received)
        elif kind is WsClientMessageType.SELECT_CLARIFY_CANDIDATE:
            await self._on_select(conn, payload)
        elif kind is WsClientMessageType.SET_WORK_TARGET:
            await self._on_set_work_target(conn, payload)
        elif kind is WsClientMessageType.SET_SHARING_MODE:
            await self._on_set_sharing_mode(conn, payload)
        elif kind is WsClientMessageType.CORRECT_WORK_ITEM:
            await self._on_correct(conn, payload)
        else:  # ready 之後再收到 hello
            await self._send_single_error(conn, *rules.error_for(rules.GatewayInvalidRequest()))

    # -- 輪次訊息的送出 -------------------------------------------------------

    async def send_turn_message(self, conn: Connection, turn: Turn, msg_type: WsServerMessageType, payload: Any) -> bool:
        kind = msg_type.value
        if not turn.ledger.allows(kind):
            _log(logging.WARNING, "turn_message_refused", turnId=turn.turn_id, type=kind)
            return False
        sent = await conn.send(self.envelope(msg_type, turn.turn_id, payload))
        if not sent:
            return False
        if kind in ("token", "cost_card"):
            turn.ledger.content(kind)
            if isinstance(payload, TokenPayload):
                turn.texts.append(payload.text)
        elif kind == "clarify":
            turn.ledger.clarify()
        if turn.t_first_content is None and kind in ("token", "cost_card", "clarify"):
            turn.t_first_content = self.timing.monotonic()
        return True

    async def _send_terminal(self, conn: Connection, turn: Turn, envelope: WsEnvelope) -> bool:
        """送出該輪的終止事件（done／error）；**送達之後**才標記 `turn.terminal_sent`（T9 的判準）。"""
        sent = await conn.send(envelope)
        if sent:
            turn.terminal_sent = True
        return sent

    async def _fail_turn(self, conn: Connection, turn: Turn, code: str, message: str) -> None:
        if turn.ledger.fail():
            await self._send_terminal(
                conn,
                turn,
                self.envelope(
                    WsServerMessageType.ERROR,
                    turn.turn_id,
                    ErrorPayload(code=code, message=message, turnId=turn.turn_id),
                )
            )
        self._log_turn(turn, f"error:{code}")

    async def _fail_turn_exc(self, conn: Connection, turn: Turn, exc: BaseException) -> None:
        await self._fail_turn(conn, turn, *rules.error_for(exc))

    async def _end_turn(self, conn: Connection, turn: Turn) -> None:
        """有內容 → 寫回覆歷程後送 done；無內容 → error(EMPTY_RESPONSE)（BR64.7／BR64.10）。"""
        result = turn.ledger.finish()
        if result is None:
            return
        if result == rules.FINISH_EMPTY:
            await self._send_terminal(
                conn,
                turn,
                self.envelope(
                    WsServerMessageType.ERROR,
                    turn.turn_id,
                    ErrorPayload(code=rules.CODE_EMPTY, message=rules.ERROR_MESSAGES["empty"], turnId=turn.turn_id),
                )
            )
            self._log_turn(turn, f"error:{rules.CODE_EMPTY}")
            return
        if turn.write_history and turn.texts:
            try:
                await asyncio.to_thread(
                    self.store.append_message,
                    conn.session_key,
                    turn.segment,
                    "assistant",
                    _truncate("\n".join(turn.texts)),
                )
            except Exception as exc:  # 內容已送達使用者：只記 WARNING（BR64.10）
                _log(logging.WARNING, "assistant_history_failed", turnId=turn.turn_id, exc=type(exc).__name__)
        await self._send_terminal(
            conn, turn, self.envelope(WsServerMessageType.DONE, turn.turn_id, DonePayload(turnId=turn.turn_id))
        )
        self._log_turn(turn, "done")
        if turn.dispatched:
            content = _truncate(f"使用者：{turn.utterance}\n大腦：" + "\n".join(turn.texts))
            self.spawn(self._write_episodic(conn.principal, content, turn.turn_id))

    def _log_turn(self, turn: Turn, outcome: str) -> None:
        _log(
            logging.INFO,
            "turn_end",
            turnId=turn.turn_id,
            preClassifyMs=_ms(turn.t_received, turn.t_classify_start),
            classifyMs=_ms(turn.t_classify_start, turn.t_classify_end),
            toFirstContentMs=_ms(turn.t_classify_end, turn.t_first_content),
            outcome=outcome,
            prefetch=turn.prefetch,
        )

    # -- user_message（GW-W2）-------------------------------------------------

    async def _on_user_message(self, conn: Connection, payload: Any, t_received: float) -> None:
        turn = Turn(turn_id=_mint_turn_id(), utterance=payload.text, t_received=t_received)
        conn.open_turn = turn
        stale = conn.pending_clarify
        if stale is not None:  # 等待選擇時收到新訊息：舊輪安靜結束（BR64.8）
            stale.turn.ledger.end_silent()
            self._log_turn(stale.turn, "ended_silent")
            conn.pending_clarify = None
        utterance = payload.text
        if not utterance.strip():
            await self._fail_turn_exc(conn, turn, rules.GatewayInvalidRequest())
            return
        if len(utterance) > DEFAULT_MESSAGE_MAX_CHARS:
            await self._fail_turn(conn, turn, rules.CODE_INVALID, rules.ERROR_MESSAGES["too_long"])
            return
        if is_platform_self_modification(utterance):  # BR64.5：先於一切
            await self._refuse(conn, turn)
            return
        try:
            session = await asyncio.to_thread(self.store.load, conn.session_key)
        except Exception as exc:
            await self._fail_turn_exc(conn, turn, exc)
            return
        page_modes = session.page_modes if session is not None else default_page_modes()
        turn.segment = rules.resolve_segment(payload.page, page_modes)

        # build-and-test 第二輪：明確的「記住／記下」句首走語意記憶寫入（先確認再寫），不經 `U11` 路由。
        remember = rules.parse_remember_request(utterance)
        if remember is not None:
            await self._on_remember_request(conn, turn, remember)
            return

        # 261213-brain-entry-ux FR2.2：入口點選的結構化交辦——略過自由文意圖判讀，逕行交辦該能力。
        entry_capability = getattr(payload, "capability", None)
        if entry_capability is not None:
            await self._on_entry_pick(conn, turn, entry_capability, session)
            return

        router = self.routers[turn.segment]
        classify_exc: Optional[BaseException] = None
        # ADR-0024：Decisions 路由以「使用者可見的專案／系統名稱」當 named_target 的選項。
        # 目錄與交辦時的 `_catalog` 同一個來源（同受 U23 可見性守門）；取不到時本輪照路由失敗
        # 的方式結束（先寫使用者訊息、再 error），不帶空目錄硬跑——空目錄會把指名別的系統的句子
        # 靜默交辦給目前的作業對象。
        needs_catalog = bool(getattr(router, "needs_target_catalog", False))
        catalog_kwargs: Dict[str, Any] = {}
        if needs_catalog:
            segment_now = (session.segments or {}).get(turn.segment) if session is not None else None
            try:
                built = await asyncio.to_thread(
                    self._build_catalog, conn.principal, getattr(segment_now, "project_id", None)
                )
                catalog_kwargs["target_catalog"] = tuple(t.name for t in built.entries())
            except Exception as exc:
                classify_exc = exc
        prefetch = await self._prefetch(conn.principal, utterance, turn) if classify_exc is None else None
        context_token = _PREFETCH.set(prefetch)
        triple = _target_triple(session, turn.segment)
        if classify_exc is None and any(value is not None for value in triple):
            turn.target_names = (await self._names_for(conn, [triple]))[triple]
        decision = None
        turn.t_classify_start = self.timing.monotonic()
        try:
            if classify_exc is None:
                decision = await router.classify(
                    conn.principal,
                    session if session is not None else BrainSession(session_key=conn.session_key),
                    utterance,
                    turn_id=turn.turn_id,
                    target_names=turn.target_names,
                    **catalog_kwargs,
                )
        except PlatformSelfModificationRefused:
            turn.t_classify_end = self.timing.monotonic()
            await self._refuse(conn, turn)
            return
        except Exception as exc:  # 路由失敗：先寫使用者訊息，再以 error 結束（BR64.6）
            classify_exc = exc
        finally:
            _PREFETCH.reset(context_token)
        turn.t_classify_end = self.timing.monotonic()
        if isinstance(classify_exc, MemoryForbidden):
            # 安全事件（合併前必修第 13 項）：只記 turnId 與拒絕理由代碼，不記輸入原文、不記記憶內容。
            _log(logging.WARNING, "memory_forbidden", turnId=turn.turn_id, reason=classify_exc.reason)

        try:
            await asyncio.to_thread(self.store.append_message, conn.session_key, turn.segment, "user", utterance)
        except Exception as exc:
            await self._fail_turn_exc(conn, turn, exc)
            return
        if classify_exc is not None:
            await self._fail_turn_exc(conn, turn, classify_exc)
            return

        if decision.below_threshold:
            await self._recommend_intent(conn, turn, decision)
            return
        await self._resolve_and_dispatch(conn, turn, decision, scan=False, session=session)

    async def _refuse(self, conn: Connection, turn: Turn) -> None:
        turn.write_history = False
        await self.send_turn_message(conn, turn, WsServerMessageType.TOKEN, TokenPayload(text=REFUSAL_MESSAGE))
        if turn.ledger.finish() == rules.FINISH_DONE:
            await self._send_terminal(
                conn, turn, self.envelope(WsServerMessageType.DONE, turn.turn_id, DonePayload(turnId=turn.turn_id))
            )
        self._log_turn(turn, "guard")

    def _permitted_stories(self, principal: Any) -> frozenset:
        """入口目錄中，該使用者有檢視權限的 story id（與前端 `can`／`canArch` 同一份權限矩陣，NFR4）。

        待核准帳號一律空集合。`ENTRY_SERVICES` 的 story id 已把架構圖三 story 正規化為 A1（`user_can` 亦同）。
        """
        if not getattr(principal, "is_approved", False):
            return frozenset()
        db = self.session_factory()
        try:
            return frozenset(
                story
                for story in {s.story_id for s in entry.ENTRY_SERVICES}
                if user_can(db, principal.role, story, "view")
            )
        finally:
            db.close()

    async def _on_entry_pick(
        self, conn: Connection, turn: Turn, capability: str, session: Optional[BrainSession]
    ) -> None:
        """入口點選子服務（FR2.2）：不經 `U11` 路由、不反問，檢查檢視權限後逕行交辦。

        使用者的點選文字照常寫進對話歷程（與自由文一致）；路由日誌標記 `action=delegate`、
        `category=entry_pick`（NFR5，不含原文）。
        """
        turn.t_classify_start = turn.t_classify_end = self.timing.monotonic()
        try:
            await asyncio.to_thread(self.store.append_message, conn.session_key, turn.segment, "user", turn.utterance)
            stories = await asyncio.to_thread(self._permitted_stories, conn.principal)
        except Exception as exc:
            await self._fail_turn_exc(conn, turn, exc)
            return
        service = next((s for s in entry.ENTRY_SERVICES if s.capability == capability), None)
        _log(
            logging.INFO,
            "routing_action",
            turnId=turn.turn_id,
            action=entry.ACTION_DELEGATE,
            category="entry_pick",
        )
        if service is None or service.story_id not in stories:
            await self._reply_and_end(conn, turn, ENTRY_FORBIDDEN_MESSAGE)
            return
        decision = IntentDecision(intents=(Intent(capability, None),), confidence=1.0, below_threshold=False)
        await self._resolve_and_dispatch(conn, turn, decision, scan=False, session=session)

    async def _recommend_intent(self, conn: Connection, turn: Turn, decision: IntentDecision) -> None:
        """自行輸入、意圖不明確時（FR4）：分析後回**最多三個**有權限且相關的功能推薦；沒有就回一句說明。

        取代原本「只列三個可交辦能力」的 `kind=intent` 反問。可交辦的推薦沿用路由候選的 id（選定後
        還原 referent 與其他已確定槽位）；不可交辦者帶 `path`，由前端導頁。
        """
        try:
            stories = await asyncio.to_thread(self._permitted_stories, conn.principal)
        except Exception as exc:
            await self._fail_turn_exc(conn, turn, exc)
            return
        candidates = tuple(decision.candidates or ())
        scores = {c.capability: c.confidence for c in candidates}
        picks = entry.recommend(turn.utterance, scores, stories)
        _log(
            logging.INFO,
            "routing_action",
            turnId=turn.turn_id,
            action=entry.ACTION_RECOMMEND,
            category="free_text",
            count=len(picks),
        )
        if not picks:
            await self._reply_and_end(conn, turn, NO_RECOMMENDATION_MESSAGE)
            return
        by_capability: Dict[str, Any] = {}
        for c in candidates:
            by_capability.setdefault(c.capability, c)
        wire: List[ClarifyCandidate] = []
        choices: Dict[str, RecommendedChoice] = {}
        for service in picks:
            router = by_capability.get(service.capability) if service.dispatchable else None
            candidate_id = router.id if router is not None else f"rec-{service.service_id}"
            choices[candidate_id] = RecommendedChoice(service, router.id if router is not None else None)
            wire.append(
                ClarifyCandidate(
                    id=candidate_id,
                    label=service.brain_name,
                    capability=service.capability or service.service_id,
                    confidence=None,
                    path=None if service.dispatchable else service.path,
                )
            )
        if not await self.send_turn_message(
            conn, turn, WsServerMessageType.CLARIFY, ClarifyPayload(candidates=wire, kind="recommend")
        ):
            return
        conn.pending_clarify = PendingClarify(
            turn=turn,
            kind="recommend",
            candidate_ids=tuple(choices),
            candidates=choices,
            decision=decision,  # 行程內的還原對照（`decision.resolution`）
        )
        self._log_turn(turn, "recommend")

    async def _on_recommend_select(
        self, conn: Connection, turn: Turn, pending: PendingClarify, candidate_id: str
    ) -> None:
        """`kind=recommend` 的選定（FR4.2）：導頁項只記錄、安靜結束；交辦項沿用 intent 反問的還原與交辦。"""
        choice: RecommendedChoice = pending.candidates[candidate_id]
        service = choice.service
        if not service.dispatchable:  # FR2.3：前端已導頁；伺服器只結束該輪並記錄動作
            turn.ledger.end_silent()
            _log(
                logging.INFO,
                "routing_action",
                turnId=turn.turn_id,
                action=entry.ACTION_NAVIGATE,
                category="recommend_pick",
            )
            self._log_turn(turn, "navigate")
            return
        turn.ledger.reopen()
        try:
            session = await asyncio.to_thread(self.store.load, conn.session_key)
            stories = await asyncio.to_thread(self._permitted_stories, conn.principal)
        except Exception as exc:
            await self._fail_turn_exc(conn, turn, exc)
            return
        _log(
            logging.INFO,
            "routing_action",
            turnId=turn.turn_id,
            action=entry.ACTION_DELEGATE,
            category="recommend_pick",
        )
        if service.story_id not in stories:
            await self._reply_and_end(conn, turn, ENTRY_FORBIDDEN_MESSAGE)
            return
        resolution = getattr(pending.decision, "resolution", None)
        known = {o.candidate_id for o in resolution.options} if resolution is not None else set()
        intents = (
            intents_after_choice(resolution, choice.router_candidate_id)
            if choice.router_candidate_id in known
            else None
        )
        decision = IntentDecision(
            intents=intents or (Intent(service.capability, None),),
            confidence=1.0,
            below_threshold=False,
            new_diagram_probability=getattr(pending.decision, "new_diagram_probability", None),
        )
        await self._resolve_and_dispatch(conn, turn, decision, scan=True, session=session)

    async def _clarify_target(
        self, conn: Connection, turn: Turn, targets: Tuple[rules.TargetRef, ...], decision: IntentDecision
    ) -> None:
        capability = decision.intents[0].capability if decision.intents else ""
        ids = tuple(f"target-{n}" for n in range(1, len(targets) + 1))
        wire = [
            ClarifyCandidate(id=cid, label=rules.target_label(t), capability=capability, confidence=None)
            for cid, t in zip(ids, targets)
        ]
        if not await self.send_turn_message(
            conn, turn, WsServerMessageType.CLARIFY, ClarifyPayload(candidates=wire, kind="target")
        ):
            return
        conn.pending_clarify = PendingClarify(
            turn=turn,
            kind="target",
            candidate_ids=ids,
            targets=dict(zip(ids, targets)),
            decision=decision,
        )
        self._log_turn(turn, "clarify")

    async def _reply_and_end(self, conn: Connection, turn: Turn, reply: str) -> None:
        """`BR64.11` (b)(c) 與「專案太多」：一則固定句型 ＋ done；不交辦、不寫 episodic。"""
        await self.send_turn_message(conn, turn, WsServerMessageType.TOKEN, TokenPayload(text=reply))
        await self._end_turn(conn, turn)

    # -- 對象解析與交辦（BR64.9／BR64.11／BR64.12／BR64.13）---------------------

    def _build_catalog(self, principal: Any, selected_project_id: Optional[int]) -> rules.TargetCatalog:
        db = self.session_factory()
        try:
            facade = self.hierarchy_facade_factory(db)
            # nfr-requirements `R-01`：目錄（反問標籤與唯一命中）同受 `U23` 可見性守門；
            # 同一個 facade 實例使可見集合只查一次（ADR-0022 D-5）。
            vis = self.membership_facade_factory(db)
            projects = [
                (p.id, p.name)
                for p in facade.list_projects(principal, project_visible=vis.project_visibility(principal))
            ]
            systems: List[Tuple[int, int, str]] = []
            truncated = len(projects) > rules.CATALOG_PROJECT_MAX
            if not truncated:
                for pid, _name in projects:
                    systems.extend(
                        (pid, s.id, s.name)
                        for s in facade.list_systems(
                            principal, project_id=pid, project_visible=vis.project_visibility(principal)
                        )
                    )
            elif selected_project_id is not None and any(pid == selected_project_id for pid, _ in projects):
                systems.extend(
                    (selected_project_id, s.id, s.name)
                    for s in facade.list_systems(
                        principal,
                        project_id=selected_project_id,
                        project_visible=vis.project_visibility(principal),
                    )
                )
            return rules.TargetCatalog(projects=tuple(projects), systems=tuple(systems), truncated=truncated)
        finally:
            db.close()

    async def _catalog(self, conn: Connection, turn: Turn, session: Optional[BrainSession]):
        segment = (session.segments or {}).get(turn.segment) if session is not None else None
        selected = getattr(segment, "project_id", None)
        try:
            catalog = await asyncio.to_thread(self._build_catalog, conn.principal, selected)
        except Exception as exc:
            await self._fail_turn_exc(conn, turn, exc)
            return None, selected
        if catalog.truncated:
            _log(logging.INFO, "catalog_truncated", turnId=turn.turn_id, count=len(catalog.projects))
        return catalog, selected

    async def _resolve_and_dispatch(
        self,
        conn: Connection,
        turn: Turn,
        decision: IntentDecision,
        *,
        scan: bool,
        session: Optional[BrainSession],
    ) -> None:
        if scan:
            catalog, selected = await self._catalog(conn, turn, session)
            if catalog is None:
                return
            hits = rules.scan_targets_in_utterance(turn.utterance, catalog)
            if hits:  # 掃描命中一律以對象反問確認，不靜默改動作業對象（帶入項 1）
                await self._clarify_target(conn, turn, tuple(hits), decision)
                return
            if catalog.truncated and selected is None:  # 帶入項 28：不得靜默交辦給舊對象
                await self._reply_and_end(conn, turn, TOO_MANY_PROJECTS_MESSAGE)
                return
            await self._dispatch(conn, turn, decision)
            return

        referents = [i.referent.strip() for i in decision.intents if i.referent is not None and i.referent.strip()]
        # build-and-test F2：指涉詞就是目前作業對象（名稱、prompt 寫法、舊 `#id` 代號、指示詞）
        # → 視同未指名，依目前作業對象交辦。只排除這一類；其餘照舊走目錄比對與「找不到」。
        current = _current_target(session, turn.segment, turn.target_names)
        named = [r for r in referents if not rules.refers_to_current_target(r, current)]
        if not named:  # 未指名對象、或指的就是目前對象：依當前作業對象交辦（帶入項 13）
            await self._dispatch(conn, turn, decision)
            return
        if len({rules.norm(r) for r in named}) + (1 if len(named) < len(referents) else 0) > 1:
            await self._reply_and_end(conn, turn, CONFLICTING_TARGETS_MESSAGE)
            return
        referents = named
        catalog, selected = await self._catalog(conn, turn, session)
        if catalog is None:
            return
        match = rules.match_referent(referents[0], catalog, selected)
        if match.kind == rules.MATCH_UNIQUE:
            if await self._set_target_confirmed(conn, turn, turn.segment, match.targets[0]):
                await self._dispatch(conn, turn, decision)
            return
        if match.kind == rules.MATCH_MANY:
            await self._clarify_target(conn, turn, match.targets, decision)
            return
        reply = TOO_MANY_PROJECTS_MESSAGE if catalog.truncated else not_found_message(referents[0])
        await self._reply_and_end(conn, turn, reply)

    async def _set_target_confirmed(
        self,
        conn: Connection,
        turn: Optional[Turn],
        segment_id: str,
        target: rules.TargetRef,
        *,
        on_hierarchy_error: Optional[Callable[[], Awaitable[None]]] = None,
    ) -> bool:
        """set_work_target ＋ 扇出；`SessionBackendUnavailable` 時重讀確認「結果未知」（reliability-design §四）。

        `target.diagram_id`（261116-brain-create-diagram 契約 C7）一併傳入；`set_work_target`
        在寫入前經 `resolve_work_target` 驗證存在與擁有權。`on_hierarchy_error`：解析被
        `HierarchyNotFound`／`HierarchyForbidden` 拒絕時改由呼叫端處置（例如重新列出候選）。
        """
        try:
            session = await asyncio.to_thread(
                self.store.set_work_target,
                conn.session_key,
                segment_id,
                conn.principal,
                target.project_id,
                target.system_id,
                target.diagram_id,
            )
        except SessionBackendUnavailable as exc:
            session = await self._reread_target(conn, segment_id, target)
            if session is None:
                await self._error_for_request(conn, turn, exc)
                return False
        except (HierarchyNotFound, HierarchyForbidden) as exc:
            if on_hierarchy_error is not None:
                await on_hierarchy_error()
            else:
                await self._error_for_request(conn, turn, exc)
            return False
        except Exception as exc:
            await self._error_for_request(conn, turn, exc)
            return False
        await self.fanout(conn.session_key, await self._named_work_target_envelope(conn, session, segment_id))
        return True

    async def _reread_target(self, conn: Connection, segment_id: str, target: rules.TargetRef):
        """Redis 失誤後重讀：只有段內的對象**與要求寫入的一致**才算已確認。

        261116-brain-create-diagram 契約 C7：比對加入 `diagram_id`，否則「切到圖」會被誤判為
        已確認。切到圖時 `project_id`／`system_id` 可為 None（由伺服器依圖推導），此時不比對它們。
        """
        try:
            session = await asyncio.to_thread(self.store.load, conn.session_key)
        except Exception:
            return None
        segment = (session.segments or {}).get(segment_id) if session is not None else None
        if segment is None:
            return None
        if target.project_id is not None and segment.project_id != target.project_id:
            return None
        if (target.system_id is not None or target.diagram_id is None) and segment.system_id != target.system_id:
            return None
        if getattr(segment, "diagram_id", None) != target.diagram_id:
            return None
        return session

    async def _error_for_request(self, conn: Connection, turn: Optional[Turn], exc: BaseException) -> None:
        if turn is not None:
            await self._fail_turn_exc(conn, turn, exc)
        else:
            await self._send_single_error(conn, *rules.error_for(exc))

    async def _dispatch(self, conn: Connection, turn: Turn, decision: IntentDecision) -> None:
        """交辦。架構設計的請求先經大腦新建流程（261116-brain-create-diagram ADR-008）。"""
        if self._diagram_flow_applies(decision):
            if await self._diagram_flow(conn, turn, decision):
                return
        await self._dispatch_to_orchestrator(conn, turn, decision)

    # -- 大腦新建架構圖（261116-brain-create-diagram，ADR-008／ADR-009，契約 C6／C7）------

    def _diagram_flow_applies(self, decision: IntentDecision) -> bool:
        if self.diagram_client_factory is None or decision.below_threshold:
            return False
        return any(i.capability == CAP_ARCHITECTURE for i in decision.intents)

    def _diagram_threshold(self, segment_id: str) -> float:
        config = getattr(self.routers.get(segment_id), "config", None)
        value = getattr(config, "confidence_threshold", None)
        return float(value) if isinstance(value, (int, float)) else DEFAULT_DIAGRAM_THRESHOLD

    def _load_facts(self, principal: Any, pid: Any, sid: Any, did: Any) -> creation.TargetFacts:
        db = self.session_factory()
        try:
            return creation.load_target_facts(
                db,
                principal,
                facade=self.hierarchy_facade_factory(db),
                membership=self.membership_facade_factory(db),
                project_id=pid,
                system_id=sid,
                diagram_id=did,
            )
        finally:
            db.close()

    def _owned_systems(self, principal: Any) -> List[Tuple[int, int, str, str]]:
        db = self.session_factory()
        try:
            return creation.list_owned_systems(
                principal,
                facade=self.hierarchy_facade_factory(db),
                membership=self.membership_facade_factory(db),
            )
        finally:
            db.close()

    def _record_creation(self, principal: Any, diagram_id: int, title: str) -> None:
        db = self.session_factory()
        try:
            creation.record_creation(
                self.hierarchy_facade_factory(db), principal, diagram_id=diagram_id, title=title
            )
        except Exception as exc:  # session 建立本身失敗：同樣只記 log（契約 C5 錯誤表）
            _log(logging.ERROR, "diagram_change_record_failed", diagramId=diagram_id, error=type(exc).__name__)
        finally:
            db.close()

    async def _current_facts(self, conn: Connection, turn: Turn) -> Tuple[bool, Optional[creation.TargetFacts]]:
        """`(ok, facts)`。作業對象已失效（不屬於使用者）→ `(True, None)`；其他失敗已結束本輪 → `(False, None)`。"""
        try:
            session = await asyncio.to_thread(self.store.load, conn.session_key)
            pid, sid, did = (_as_optional_int(v) for v in _target_triple(session, turn.segment))
            facts = await asyncio.to_thread(self._load_facts, conn.principal, pid, sid, did)
        except (HierarchyNotFound, HierarchyForbidden):
            return True, None
        except Exception as exc:
            await self._fail_turn_exc(conn, turn, exc)
            return False, None
        return True, facts

    async def _diagram_flow(self, conn: Connection, turn: Turn, decision: IntentDecision) -> bool:
        """回 True 表示本輪已由新建流程處置（已交辦、已反問或已回覆）；False 走既有交辦。"""
        ok, facts = await self._current_facts(conn, turn)
        if not ok:
            return True
        if facts is None:  # 作業對象已失效：交給既有交辦以既有句型回覆
            return False
        result = creation.decide(
            decision.new_diagram_probability,
            self._diagram_threshold(turn.segment),
            facts.kind,
            facts.has_diagrams,
            facts.has_drafts,
        )
        if result == creation.CREATE and facts.system_id is None:
            result = creation.ASK_PICK_SYSTEM  # 圖沒有歸屬系統（OPEN-H11）：新圖要掛在哪
        # NFR4：判定類別（新建／修改／反問／回覆），不含使用者原文與圖名。
        _log(logging.INFO, "diagram_decision", turnId=turn.turn_id,
             category=creation.decision_category(result), decision=result, targetKind=facts.kind)
        if result == creation.MODIFY:
            if facts.kind == creation.TARGET_SYSTEM and len(facts.diagrams) > 1:
                await self._clarify_pick_diagram(conn, turn, decision, facts)
                return True
            return False
        if not facts.can_edit:  # ADR-009：與端點同一個判定函式，不建草稿、不交辦
            await self._reply_and_end(conn, turn, NEED_ARCH_EDIT_MESSAGE)
            return True
        await self._act_on_diagram_decision(conn, turn, decision, facts, result)
        return True

    async def _act_on_diagram_decision(
        self, conn: Connection, turn: Turn, decision: IntentDecision, facts: creation.TargetFacts, result: str
    ) -> None:
        if result == creation.CREATE:
            await self._create_and_dispatch(conn, turn, decision, facts)
        elif result == creation.ASK_PICK_SYSTEM:
            await self._clarify_pick_system(conn, turn, decision)
        elif result == creation.ASK_RESUME_DRAFT:
            candidates, truncated = creation.resume_candidates(facts.diagrams, facts.system_id)
            await self._send_diagram_clarify(
                conn, turn, decision, "resume_draft_or_new",
                creation.with_truncation_note(candidates, truncated),
            )
        else:  # ASK_NEW_OR_MODIFY／NO_DIAGRAM_TO_MODIFY（FR2.4：只列新建）
            await self._send_diagram_clarify(
                conn, turn, decision, "new_or_modify",
                creation.new_or_modify_candidates(can_modify=result == creation.ASK_NEW_OR_MODIFY),
            )

    async def _clarify_pick_system(self, conn: Connection, turn: Turn, decision: IntentDecision) -> None:
        try:
            systems = await asyncio.to_thread(self._owned_systems, conn.principal)
        except Exception as exc:
            await self._fail_turn_exc(conn, turn, exc)
            return
        if not systems:
            await self._reply_and_end(conn, turn, NO_SYSTEM_MESSAGE)
            return
        candidates, truncated = creation.system_candidates(systems)
        await self._send_diagram_clarify(
            conn, turn, decision, "pick_system", creation.with_truncation_note(candidates, truncated)
        )

    async def _clarify_pick_diagram(
        self, conn: Connection, turn: Turn, decision: IntentDecision, facts: creation.TargetFacts
    ) -> None:
        candidates, truncated = creation.diagram_candidates(facts.diagrams)
        await self._send_diagram_clarify(
            conn, turn, decision, "pick_diagram", creation.with_truncation_note(candidates, truncated)
        )

    async def _send_diagram_clarify(
        self,
        conn: Connection,
        turn: Turn,
        decision: IntentDecision,
        kind: str,
        candidates: Tuple[creation.Candidate, ...],
    ) -> None:
        """契約 C6：候選帶僅供呈現的識別；對照存在連線上（ADR-006），點選時重新驗證。"""
        wire = [
            ClarifyCandidate(
                id=c.id,
                label=c.label,
                capability=CAP_ARCHITECTURE,
                confidence=None,
                systemId=None if c.choice.system_id is None else str(c.choice.system_id),
                diagramId=None if c.choice.diagram_id is None else str(c.choice.diagram_id),
                action=c.action_wire,
            )
            for c in candidates
        ]
        if not await self.send_turn_message(
            conn, turn, WsServerMessageType.CLARIFY, ClarifyPayload(candidates=wire, kind=kind)
        ):
            return
        conn.pending_clarify = PendingClarify(
            turn=turn,
            kind=kind,
            candidate_ids=tuple(c.id for c in candidates),
            candidates={c.id: c for c in candidates},
            decision=decision,
        )
        self._log_turn(turn, "clarify")

    async def _create_and_dispatch(
        self, conn: Connection, turn: Turn, decision: IntentDecision, facts: creation.TargetFacts
    ) -> None:
        """ADR-008：以使用者 token 建草稿 → 記變更紀錄 → 作業對象切到新圖 → 交辦。

        建圖**不重試**（契約 C5 錯誤表）：結果未知時重試可能多出一張圖。
        """
        title = creation.make_title(
            turn.utterance, facts.system_name, [t for _i, t, _s in facts.diagrams]
        )
        async def create() -> int:
            async with self.diagram_client_factory(conn.token) as client:
                return await creation.create_draft(
                    client, title=title, system_id=int(facts.system_id)
                )

        try:
            # 修訂 1：期限經 GatewayTiming（本檔禁令 1）；逾時＝結果不明，與傳輸錯誤同處置。
            # 已知限制（build-and-test 記錄）：建圖端點是同步 `def`，在 threadpool 執行；
            # 期限到時取消的是這邊的等待，**不會**中止已送出的 INSERT。因此逾時後草稿仍可能
            # 晚到落地，且不會有「經大腦建立」的變更紀錄。下一次說要畫圖時通常會經 FR6.3a
            # 反問接續該草稿；但若晚到的寫入落在下一輪讀取事實之後，仍可能多出一張。
            diagram_id = await self.timing.wait_for(create(), self.diagram_create_timeout_sec)
        except asyncio.TimeoutError:
            _log(logging.WARNING, "diagram_create_timeout", turnId=turn.turn_id)
            await self._reply_and_end(conn, turn, CREATE_UNKNOWN_MESSAGE)
            return
        except CapabilityError as exc:
            _log(logging.WARNING, "diagram_create_failed", turnId=turn.turn_id,
                 kind=exc.kind, status=exc.status_code)
            if exc.kind != KIND_HTTP:
                reply = CREATE_UNKNOWN_MESSAGE
            elif exc.status_code == 403 and exc.arch_forbidden:
                reply = NEED_ARCH_EDIT_MESSAGE
            elif exc.status_code == 403:
                # 修訂 1（FR4.1）：K2 edit、擁有權或帳號狀態的 403——不是缺架構編輯權，
                # 不得指向「申請角色變更」。
                reply = CREATE_FORBIDDEN_MESSAGE
            elif exc.status_code == 404:
                reply = CREATE_NOT_FOUND_MESSAGE
            else:
                reply = CREATE_FAILED_MESSAGE
            await self._reply_and_end(conn, turn, reply)
            return
        except Exception as exc:  # noqa: BLE001 - 整合邊界：結果未知，不重試
            _log(logging.WARNING, "diagram_create_failed", turnId=turn.turn_id, error=type(exc).__name__)
            await self._reply_and_end(conn, turn, CREATE_UNKNOWN_MESSAGE)
            return
        _log(logging.INFO, "diagram_created", turnId=turn.turn_id, diagramId=diagram_id)
        await asyncio.to_thread(self._record_creation, conn.principal, diagram_id, title)

        async def switch_failed() -> None:
            await self._reply_and_end(conn, turn, SWITCH_FAILED_MESSAGE)

        target = rules.TargetRef(
            project_id=facts.project_id,
            system_id=facts.system_id,
            name=title,
            project_name="",
            diagram_id=diagram_id,
        )
        if await self._set_target_confirmed(
            conn, turn, turn.segment, target, on_hierarchy_error=switch_failed
        ):
            await self._dispatch_to_orchestrator(conn, turn, decision)

    async def _on_diagram_select(
        self, conn: Connection, turn: Turn, pending: PendingClarify, candidate_id: str
    ) -> None:
        """契約 C6 的點選：candidateId 已確認屬於本次候選；以連線上的對照重新驗證後繼續。

        不使用客戶端送來的任何識別碼（FR3.5）。失效的候選 → 重新判定並重新列出目前可選的候選。
        """
        choice: creation.Choice = pending.candidates[candidate_id].choice
        decision: IntentDecision = pending.decision

        async def relist() -> None:
            # FR3.5：失效的候選不執行，也**不改由別的對象代替**——同一種反問以目前的候選重新列出。
            _log(logging.INFO, "diagram_candidate_stale", turnId=turn.turn_id, kind=pending.kind)
            if pending.kind == "pick_system":
                await self._clarify_pick_system(conn, turn, decision)
                return
            ok, facts = await self._current_facts(conn, turn)
            if not ok:
                return
            if pending.kind == "pick_diagram" and facts is not None and facts.diagrams:
                await self._clarify_pick_diagram(conn, turn, decision, facts)
                return
            if pending.kind == "pick_diagram":
                await self._reply_and_end(conn, turn, NOTHING_TO_MODIFY_MESSAGE)
                return
            if not await self._diagram_flow(conn, turn, decision):
                await self._dispatch_to_orchestrator(conn, turn, decision)

        if choice.action == creation.ACTION_DIAGRAM:
            target = rules.TargetRef(None, None, "", "", diagram_id=choice.diagram_id)
            if await self._set_target_confirmed(conn, turn, turn.segment, target, on_hierarchy_error=relist):
                await self._dispatch_to_orchestrator(conn, turn, decision)
            return
        if choice.action == creation.ACTION_SYSTEM:
            target = rules.TargetRef(None, choice.system_id, "", "")
            if not await self._set_target_confirmed(conn, turn, turn.segment, target, on_hierarchy_error=relist):
                return
            await self._continue_create(conn, turn, decision)
            return
        if choice.action == creation.ACTION_CREATE:
            await self._continue_create(conn, turn, decision, expected_system=choice.system_id)
            return
        await self._continue_modify(conn, turn, decision)

    async def _continue_create(
        self, conn: Connection, turn: Turn, decision: IntentDecision, *, expected_system: Optional[int] = None
    ) -> None:
        """點選「新建」或選定系統之後：重新取得事實並建草稿（系統下有草稿時仍先問，FR6.3a）。"""
        ok, facts = await self._current_facts(conn, turn)
        if not ok:
            return
        stale = facts is None or (expected_system is not None and facts.system_id != expected_system)
        if stale or facts.system_id is None:
            await self._clarify_pick_system(conn, turn, decision)
            return
        if not facts.can_edit:
            await self._reply_and_end(conn, turn, NEED_ARCH_EDIT_MESSAGE)
            return
        if expected_system is None and facts.kind == creation.TARGET_SYSTEM and facts.has_drafts:
            candidates, truncated = creation.resume_candidates(facts.diagrams, facts.system_id)
            await self._send_diagram_clarify(
                conn, turn, decision, "resume_draft_or_new",
                creation.with_truncation_note(candidates, truncated),
            )
            return
        await self._create_and_dispatch(conn, turn, decision, facts)

    async def _continue_modify(self, conn: Connection, turn: Turn, decision: IntentDecision) -> None:
        """點選「修改目前的圖」之後：圖 → 交辦；系統下多張 → 問哪一張；沒有圖 → 回覆。"""
        ok, facts = await self._current_facts(conn, turn)
        if not ok:
            return
        if facts is not None and facts.kind == creation.TARGET_SYSTEM:
            if len(facts.diagrams) > 1:
                await self._clarify_pick_diagram(conn, turn, decision, facts)
                return
            if not facts.diagrams:
                await self._reply_and_end(conn, turn, NOTHING_TO_MODIFY_MESSAGE)
                return
        await self._dispatch_to_orchestrator(conn, turn, decision)

    async def _dispatch_to_orchestrator(self, conn: Connection, turn: Turn, decision: IntentDecision) -> None:
        try:
            session = await asyncio.to_thread(self.store.load, conn.session_key)
        except Exception as exc:
            await self._fail_turn_exc(conn, turn, exc)
            return
        sink = GatewaySink(self, conn.session_key, origin=(conn, turn), segment_id=turn.segment)
        turn.dispatched = True
        try:
            await self.orchestrator.dispatch(
                conn.principal,
                session if session is not None else BrainSession(session_key=conn.session_key),
                decision,
                utterance=turn.utterance,
                segment_id=turn.segment,
                turn_id=turn.turn_id,
                bearer_token=conn.token,
                sink=sink,
            )
        except Exception as exc:  # dispatch 的 ValueError 等：INTERNAL_ERROR（BR67.1）
            await self._fail_turn_exc(conn, turn, exc)
            return
        await self._end_turn(conn, turn)

    # -- select_clarify_candidate（GW-W3）-------------------------------------

    async def _on_select(self, conn: Connection, payload: Any) -> None:
        pending = conn.pending_clarify
        if pending is None:
            await self._send_single_error(conn, *rules.error_for(rules.GatewayInvalidRequest()))
            return
        conn.pending_clarify = None
        turn = pending.turn
        conn.open_turn = turn
        candidate_id = payload.candidateId
        if candidate_id is None:  # 「都不是」：安靜結束，不送任何狀態訊息與終止事件（AC1.2.3）
            turn.ledger.end_silent()
            self._log_turn(turn, "ended_silent")
            return
        if candidate_id not in pending.candidate_ids:
            await self._fail_turn_exc(conn, turn, rules.GatewayInvalidRequest())
            return
        if pending.kind == "recommend":  # 261213-brain-entry-ux FR4.2：交辦或導頁
            await self._on_recommend_select(conn, turn, pending, candidate_id)
            return
        turn.ledger.reopen()
        if pending.kind == "memory":
            # 使用者按下「就是這個」才走到這裡；「都不是」在上面已安靜結束、不寫入。
            await self._write_semantic(conn, turn, pending.memory_content or "")
            return
        if pending.kind == "target":
            if await self._set_target_confirmed(conn, turn, turn.segment, pending.targets[candidate_id]):
                await self._dispatch(conn, turn, pending.decision)
            return
        if pending.kind in DIAGRAM_CLARIFY_KINDS:  # 261116-brain-create-diagram 契約 C6
            await self._on_diagram_select(conn, turn, pending, candidate_id)
            return
        chosen = pending.candidates[candidate_id]
        # 合併前必修第 5 項：以「被選候選的完整 Intent（含 referent）＋ 其他已確定槽位的 Intent」
        # 依原句的槽位序重建；對照缺失或對不上即大聲失敗，不退回只帶 capability 的舊形狀。
        resolution = getattr(pending.decision, "resolution", None)
        intents = intents_after_choice(resolution, candidate_id) if resolution is not None else None
        if not intents:
            await self._fail_turn(conn, turn, rules.CODE_INTERNAL, rules.ERROR_MESSAGES["internal"])
            return
        decision = IntentDecision(
            intents=intents,
            confidence=chosen.confidence if chosen.confidence is not None else 0.0,
            below_threshold=False,
            # 修訂 1（FR2.4）：意圖反問只解決「哪個能力」，不改變「新建或修改」的判定；
            # 不帶回 p 會讓它變成 None（不明），要修改的句子在無圖系統下會被誤建新圖。
            new_diagram_probability=getattr(pending.decision, "new_diagram_probability", None),
        )
        try:
            session = await asyncio.to_thread(self.store.load, conn.session_key)
        except Exception as exc:
            await self._fail_turn_exc(conn, turn, exc)
            return
        await self._resolve_and_dispatch(conn, turn, decision, scan=True, session=session)

    # -- set_work_target／set_sharing_mode／correct_work_item（GW-W4）-----------

    async def _on_set_work_target(self, conn: Connection, payload: Any) -> None:
        try:
            ids = [_parse_id(v) for v in (payload.projectId, payload.systemId, payload.diagramId)]
        except rules.GatewayInvalidRequest as exc:
            await self._send_single_error(conn, *rules.error_for(exc))
            return
        segment_id = payload.segment
        try:
            session = await asyncio.to_thread(
                self.store.set_work_target, conn.session_key, segment_id, conn.principal, *ids
            )
        except SessionBackendUnavailable as exc:
            try:
                session = await asyncio.to_thread(self.store.load, conn.session_key)
            except Exception:
                session = None
            segment = (session.segments or {}).get(segment_id) if session is not None else None
            if segment is None or [segment.project_id, segment.system_id, segment.diagram_id] != ids:
                await self._send_single_error(conn, *rules.error_for(exc))
                return
        except Exception as exc:
            await self._send_single_error(conn, *rules.error_for(exc))
            return
        await self.fanout(conn.session_key, await self._named_work_target_envelope(conn, session, segment_id))

    async def _on_set_sharing_mode(self, conn: Connection, payload: Any) -> None:
        scope, mode = payload.scope, payload.mode
        try:
            session = await asyncio.to_thread(self.store.set_sharing_mode, conn.session_key, scope, mode)
        except SessionBackendUnavailable as exc:
            try:
                session = await asyncio.to_thread(self.store.load, conn.session_key)
            except Exception:
                session = None
            if session is None or (session.page_modes or {}).get(scope) != mode:
                await self._send_single_error(conn, *rules.error_for(exc))
                return
        except Exception as exc:
            await self._send_single_error(conn, *rules.error_for(exc))
            return
        segment_id = rules.resolve_segment(scope, session.page_modes or {})
        work_target = await self._named_work_target_envelope(conn, session, segment_id)
        # 兩則同一次扇出：每條連線依序收兩則，連線之間並行（審查 R-05）。
        await self.fanout_many(
            conn.session_key,
            [
                self.envelope(WsServerMessageType.SHARING_MODE, None, SharingModePayload(mode=mode, scope=scope)),
                work_target,
            ],
        )

    async def _on_correct(self, conn: Connection, payload: Any) -> None:
        try:
            items = await asyncio.to_thread(self.store.load_work_items, conn.session_key)
            segment_id = (items.get(payload.workItemId) or {}).get("segmentId")
            await self.orchestrator.correct(
                conn.principal,
                conn.session_key,
                payload.workItemId,
                bearer_token=conn.token,
                sink=GatewaySink(self, conn.session_key, segment_id=segment_id),
            )
        except Exception as exc:  # WorkItemNotFound → INVALID_REQUEST；其餘依封閉表
            await self._send_single_error(conn, *rules.error_for(exc))

    # -- 記憶（BR67.7／BR67.10）-------------------------------------------------

    async def _prefetch(self, principal: Any, query: str, turn: Turn) -> MemoryPrefetch:
        factory = self.memory_facade_factory
        session_factory = self.session_factory

        def _search():
            # 記憶專用連線（MB-48）：未設定且非本機時 `memory_session_scope` 拋
            # `MemoryStorageUnavailable` → 本次預取 FAILED、照既有語意降級（不退回主連線）。
            with memory_session_scope(session_factory) as db:
                try:
                    return tuple(factory(db).search(principal, query, kinds=PREFETCH_KINDS, limit=PREFETCH_LIMIT))
                except MemoryForbidden as exc:
                    # 授權判定不是依賴故障：不計入熔斷、不降級，改以結果帶回（合併前必修第 13 項）。
                    return _PrefetchForbidden(exc.reason)

        _log(logging.DEBUG, "prefetch_start", turnId=turn.turn_id)
        started = self.timing.monotonic()
        result = await self.memory.run(_search, wait_sec=self.prefetch_wait_sec)
        if result.outcome is Outcome.OK and isinstance(result.value, _PrefetchForbidden):
            turn.prefetch = "forbidden"
            return MemoryPrefetch(
                user_id=principal.user_id,
                query=query,
                kinds=PREFETCH_KINDS,
                hits=None,
                forbidden_reason=result.value.reason,
            )
        hits = result.value if result.outcome is Outcome.OK else None
        if result.outcome is Outcome.OK:
            turn.prefetch = "hit" if hits else "empty"
        else:
            turn.prefetch = result.outcome.value
        _log(
            logging.DEBUG,
            "prefetch_end",
            turnId=turn.turn_id,
            prefetch=turn.prefetch,
            elapsedMs=_ms(started, self.timing.monotonic()),
            exc=result.exc_name,
        )
        return MemoryPrefetch(user_id=principal.user_id, query=query, kinds=PREFETCH_KINDS, hits=hits)

    # -- 從對話寫入語意記憶（build-and-test 第二輪；本階段新增、已核可 scope 尚未涵蓋）----------

    async def _on_remember_request(self, conn: Connection, turn: Turn, content: str) -> None:
        """「記住：…」：先檢查內容，可寫入者以一個候選的反問請使用者確認；確認前不寫任何記憶。

        確認沿用既有 `clarify`（kind=intent）形狀：唯一候選的 label 完整呈現擬寫入的那句話，
        「就是這個」＝確認、「都不是」＝取消（`candidateId: null`，安靜結束）。不新增訊息型別。
        """
        turn.t_classify_start = turn.t_classify_end = self.timing.monotonic()
        try:
            await asyncio.to_thread(self.store.append_message, conn.session_key, turn.segment, "user", turn.utterance)
        except Exception as exc:
            await self._fail_turn_exc(conn, turn, exc)
            return
        rejection = rules.memory_content_rejection(content)
        if rejection is not None:
            # 只記理由代碼，不記內容（BR67.3：log 不含使用者原文）。
            _log(logging.INFO, "memory_write_rejected", turnId=turn.turn_id, reason=rejection)
            await self._reply_and_end(conn, turn, rules.MEMORY_REJECT_REPLIES[rejection])
            return
        candidate = ClarifyCandidate(
            id=rules.MEMORY_CONFIRM_CANDIDATE_ID,
            label=rules.memory_confirm_label(content),
            capability=rules.MEMORY_CONFIRM_CAPABILITY,
            confidence=None,
        )
        if not await self.send_turn_message(
            conn, turn, WsServerMessageType.CLARIFY, ClarifyPayload(candidates=[candidate], kind="intent")
        ):
            return
        conn.pending_clarify = PendingClarify(
            turn=turn,
            kind="memory",
            candidate_ids=(rules.MEMORY_CONFIRM_CANDIDATE_ID,),
            memory_content=content,
        )
        self._log_turn(turn, "clarify")

    async def _write_semantic(self, conn: Connection, turn: Turn, content: str) -> None:
        """使用者確認後寫入一則語意記憶。

        只傳 `(principal, "semantic", content)`：擁有者由 facade 依已驗證身分決定（FR4.3a）、
        可見範圍為最窄的預設（FR4.3b）——本層**不傳也無從傳**擁有者或範圍。
        **不寫稽核事件**：`memory_audit_events.action` 的封閉集合沒有建立用的值（facade 的 `BR7.4`）。
        """
        factory = self.memory_facade_factory
        session_factory = self.session_factory
        principal = conn.principal

        def _write():
            # 記憶專用連線（MB-48）：未設定且非本機時拋 `MemoryStorageUnavailable` →
            # FAILED → 使用者收到 `memory_write_failed`，不退回主連線、不假裝寫入成功。
            with memory_session_scope(session_factory) as db:
                try:
                    return factory(db).write(principal, "semantic", content)
                except MemoryForbidden as exc:
                    # 授權判定不是依賴故障：不計入熔斷（同預取）。
                    return _WriteRefused("forbidden", exc.reason)
                except EmbeddingProviderUnavailable as exc:
                    if exc.selected_provider == "fulltext":  # 設定使然，不是依賴故障
                        return _WriteRefused("fulltext", "fulltext")
                    raise

        result = await self.memory.run(_write, wait_sec=self.episodic_wait_sec)
        refused = result.value if result.outcome is Outcome.OK and isinstance(result.value, _WriteRefused) else None
        if refused is not None:
            _log(logging.WARNING, "semantic_write_refused", turnId=turn.turn_id, reason=refused.reason)
            if refused.kind == "forbidden":
                await self._fail_turn(conn, turn, rules.CODE_UNAUTHORIZED, rules.ERROR_MESSAGES["forbidden_memory"])
            else:
                await self._fail_turn(conn, turn, rules.CODE_INTERNAL, rules.ERROR_MESSAGES["memory_fulltext"])
            return
        if result.outcome is not Outcome.OK:
            _log(logging.WARNING, "semantic_write_failed", turnId=turn.turn_id, outcome=result.outcome.value, exc=result.exc_name)
            await self._fail_turn(conn, turn, rules.CODE_INTERNAL, rules.ERROR_MESSAGES["memory_write_failed"])
            return
        _log(logging.INFO, "semantic_written", turnId=turn.turn_id)
        await self._reply_and_end(conn, turn, rules.memory_saved_reply(content))

    async def _write_episodic(self, principal: Any, content: str, turn_id: str) -> None:
        factory = self.memory_facade_factory
        session_factory = self.session_factory

        def _write():
            # 記憶專用連線（MB-48）；未設定且非本機時 FAILED → 只記 WARNING（同既有失敗語意）。
            with memory_session_scope(session_factory) as db:
                return factory(db).write(principal, "episodic", content)

        result = await self.memory.run(_write, wait_sec=self.episodic_wait_sec)
        if result.outcome is Outcome.FAILED:
            _log(logging.WARNING, "episodic_write_failed", turnId=turn_id, exc=result.exc_name)

    async def append_assistant_background(self, key: str, segment_id: str, spoken: List[str]) -> None:
        try:
            await asyncio.to_thread(self.store.append_message, key, segment_id, "assistant", _truncate("\n".join(spoken)))
        except Exception as exc:  # 推播已送達：只記 WARNING（BR65.5）
            _log(logging.WARNING, "push_history_failed", exc=type(exc).__name__)

    # -- 關閉 ----------------------------------------------------------------

    def shutdown(self) -> None:
        """取消本閘道的背景 task、關閉**自己的**記憶執行器（帶入項 22）。"""
        for task in list(self._bg_tasks):
            if task.done():
                continue
            try:
                task.cancel()
            except RuntimeError:  # task 所屬的事件迴圈已關閉（測試環境）：無可取消
                _log(logging.DEBUG, "shutdown_cancel_skipped")
        self.memory.shutdown()


def _parse_id(value: Optional[str]) -> Optional[int]:
    if value is None:
        return None
    if not isinstance(value, str) or not value.isdecimal() or not value.isascii():
        raise rules.GatewayInvalidRequest()
    return int(value)


def _truncate(spoken: str, limit: int = DEFAULT_MESSAGE_MAX_CHARS) -> str:
    if len(spoken) <= limit:
        return spoken
    return spoken[: limit - 1] + "…"


# ---------------------------------------------------------------------------
# 端點與啟動（BR61.1／BR67.11）
# ---------------------------------------------------------------------------

router = APIRouter()


@router.websocket("/ws")
async def brain_ws(websocket: WebSocket) -> None:
    gateway = getattr(websocket.app.state, "brain_gateway", None)
    if gateway is None:  # 未觸發 startup（或建立失敗）：不在請求路徑上延遲建立
        _log(logging.ERROR, "gateway_missing")
        offer = rules.parse_subprotocol_offer(websocket.headers.get("sec-websocket-protocol"))
        if not offer.has_protocol_name:
            await websocket.close()
            return
        await websocket.accept(subprotocol=rules.PROTOCOL_NAME)
        await websocket.close(code=1011, reason=CLOSE_REASONS[1011])
        return
    await gateway.handle(websocket)


def build_brain_gateway(app: Any, *, membership_facade_factory: Callable[[Any], Any]) -> BrainGateway:
    """startup hook 呼叫（`configure_intent_routing_env` 之後、`init_db` 之前）。

    三個 Redis 變數缺值 → `KeyError`；`REDIS_USER=default` → `ValueError`；兩者皆使啟動失敗。
    client 延遲連線，Redis 暫時不可達不阻止啟動，在握手時以 1011 呈現（`F-29`）。

    `membership_facade_factory`（ADR-0022 D-6）**必填、無預設**：漏傳即 `TypeError`、啟動失敗。
    同一個 factory 交給 `_HierarchyResolver`（直接設定作業對象）與 `BrainGateway`（名稱、目錄）。
    """
    client = build_redis_client(
        os.environ["REDIS_URL"],
        user=os.environ["REDIS_USER"],
        password=os.environ["REDIS_PASSWORD"],
    )
    session_factory = _default_session_factory
    store = SessionStore(
        RedisGateway(client, error_types=redis_py_error_types()),
        hierarchy_facade=_HierarchyResolver(
            session_factory, HierarchyFacade, membership_facade_factory=membership_facade_factory
        ),
        history_max=resolve_history_max(),
    )
    timing = GatewayTiming()
    adapter = MemoryPrefetchAdapter()
    routers = {segment: IntentRouter(memory_facade=adapter, segment_id=segment) for segment in SEGMENT_IDS}
    orchestrator = WorkOrchestrator(app, store)
    return BrainGateway(
        store=store,
        routers=routers,
        orchestrator=orchestrator,
        session_factory=session_factory,
        timing=timing,
        membership_facade_factory=membership_facade_factory,
        memory_worker=MemoryWorker(timing),
        prefetch_adapter=adapter,
        # 261116-brain-create-diagram（ADR-008）：閘道以使用者 token 經同一個 app 的 ASGI
        # 傳輸建草稿——與工作編排呼叫既有能力的方式相同，端點的授權照常執行。
        diagram_client_factory=lambda token: CapabilityClient(app, token),
    )


__all__ = [
    "BrainGateway",
    "ConnectionRegistry",
    "GatewaySink",
    "GatewayTiming",
    "MemoryPrefetchAdapter",
    "MemoryWorker",
    "Outcome",
    "build_brain_gateway",
    "router",
]
