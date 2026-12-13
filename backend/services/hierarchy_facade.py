"""
hierarchy_facade.py — `U7 hierarchy-service` 的授權門面

**契約（前端與同進程呼叫端依賴，請勿變更）**

本模組是 `projects`／`systems`／`diagram_change_records` 受保護操作的**唯一授權
入口**（契約 `K-07` 的 `sole_entry`）。FastAPI router 與同進程呼叫端**共用這一個
入口**，故 `K2` 的判定只有一份呼叫點。

安全邊界：

- `BR1.1`：`K2` 判定在本模組內，**不在 router**。拒絕時 raise
  `HierarchyForbidden`，**不是** `HTTPException`——router 層才轉成 403，
  同進程呼叫端自行處置。
- `BR1.2`：每個方法的**第一個位置參數**是 `principal`；資源識別一律為**具名**
  參數，不得藏在 payload 內。
- `BR1.3`（誠實宣告，非禁令）：底層 service 層**沒有第二道角色檢查**。
  判定只有一份，就在這裡。
- `BR1.4`：`Principal` 只能由本模組鑄造，使「拿不到 principal 就呼叫不了 facade」
  成為型別層事實。**誠實的限制**：這擋得住誤用，擋不住刻意的 `_MINT` 存取
  ——Python 沒有真正的封裝，本模組不把這個宣稱寫得比實際強。
- `BR1.5`：沒有任何單元繞過本 facade 直呼底層 service。**本單元無法自己驗證
  這一點**——它約束的是四個同進程呼叫端 `U10`／`U12`／`U19`／`U20`
  （`components.md:110-112`／`:156-158`／`:559-561`／`:618-620`），
  執行落點在那四個單元的 code-generation（`OPEN-H2`）。繞過一旦發生是**靜默的**。

列可見範圍分兩類，**不可混用**：

- **列舉型讀取**（`list_projects`／`list_systems`／`resolve_work_target`）套用
  `BR6.1` 的擁有者範圍；以識別碼直接解析他人資源時回「查不到」而非「無權限」。
- **判定支援型查詢**（`project_exists`／`get_project_owner`／
  `get_project_of_system`）**刻意不套列範圍**（`BR6.4`）——否則契約
  `K-16`／`K-17` 不可實作。改以三道約束取代，見各方法 docstring。

`U23` 起另有兩組新增：

- **成員範圍的列舉來源**（`list_projects_by_ids`／`list_systems_unscoped`）：
  不做擁有者檢查、回傳 model 物件，**唯一合法呼叫端是 `MembershipFacade`**
  （由它以成員可見性決定 id 集合；`BR87.3`／`BR87.7`，ast 靜態鎖在
  `tests/test_project_visibility_static.py`）。
- **三條寫入路徑的可見性守門**（`create_system`／`delete_project`／`delete_system`
  的 `project_visible` 參數）：判定由呼叫端注入，本模組**不 import 任何成員關係
  符號**——`U7` 不呼叫 `U19`（`BR87.3`），而守門仍在 `K2 edit` 之後、擁有者檢查與
  一切 409 之前（`security-design.md` §二之二）。

`U14`（ADR-0022）起再加：

- **四個讀取路徑的可見性守門**（`describe_work_target`／`list_projects`／`list_systems`／
  `resolve_work_target` 的 `project_visible` 參數）：大腦的名稱推送、對象目錄與直接設定
  作業對象三條路，由「擁有者範圍」收緊為「擁有者範圍 ∩ `U23` 可見性」。判定同樣由呼叫端
  注入、本模組仍不 import 任何成員關係符號。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, List, Optional, Sequence

from sqlalchemy.orm import Session

from models import User
from services.rbac import user_can, user_is_approved

logger = logging.getLogger("cloud360.hierarchy_facade")

# `services.hierarchy_service` 的匯入刻意放在**本檔末尾**，不在這裡——
# 兩個模組互相依賴：service 層需要本檔定義的四個例外型別，而本檔需要 service
# 層的函式。把 import 放在頂端會在 service 先被匯入時取到一個尚未定義例外的
# 半初始化模組（ImportError）。放在末尾則兩個方向都成立，因為本檔只在
# **呼叫時**才解析 `hierarchy_service.<fn>`，不在匯入時。


# ---------------------------------------------------------------------------
# 例外型別（`BR1.1`／`BR6.6`）
#
# 四者都**不是** `HTTPException` 的子類別，也不 raise 它。契約 `K-07` 的
# `on_denied` 逐字：「raise HierarchyForbidden(story_id='K2', action=…)
# —— **不是** HTTPException」。router 層負責轉譯；同進程呼叫端自行處置。
# ---------------------------------------------------------------------------


class HierarchyError(Exception):
    """本單元所有 facade 層例外的基底。刻意不繼承 HTTPException。"""


class HierarchyForbidden(HierarchyError):
    """授權未通過（`BR1.1`）。router 轉 403。"""

    def __init__(self, story_id: str, action: str) -> None:
        super().__init__(f"權限不足：需要 {story_id}.{action}")
        self.story_id = story_id
        self.action = action


# 合併前必修第 25 列（2026-10-26 裁決，2026-10-31 定案）：刪除專案與系統除擁有者檢查外，
# 另要求呼叫者在該專案為 `project_admin`。訊息固定、不含 id。
PROJECT_ADMIN_REQUIRED_DETAIL = "權限不足：刪除專案或系統需要是該專案的專案管理者"


class HierarchyProjectAdminRequired(HierarchyForbidden):
    """呼叫者是擁有者、看得到該專案，但不是它的 `project_admin`。router 轉 403。

    繼承 `HierarchyForbidden` 讓唯一轉譯點（`hierarchy_router._translate`）不必改。
    回 403 而非 404：走到這裡的呼叫者必已通過可見性守門與擁有者檢查，專案的存在
    對他不是秘密，回 404 只會讓錯誤訊息說謊。
    """

    def __init__(self) -> None:
        HierarchyError.__init__(self, PROJECT_ADMIN_REQUIRED_DETAIL)
        self.story_id = "K3"
        self.action = "project_admin"


class HierarchyNotFound(HierarchyError):
    """查不到。

    **也用於「存在但不屬於請求者」**（`BR6.1`／`BR6.5`）——刻意與真正的
    不存在**回同一種結果**，否則回應本身就是一個存在性預言機。
    """


# 「查不到」的固定訊息（`U23`，nfr-requirements `R-01` 使用者裁決；`PPN-13`）。
#
# **不含任何 id，而這是刻意的**：`hierarchy_router._translate` 以 `str(exc)` 轉成
# HTTP `detail`。訊息帶 id 時，「從未存在的 id」與「存在但你看不到的 id」雖然狀態碼
# 相同，回應本體仍因 id 不同而不同——測試只能比狀態碼，無法以 `response.content`
# 逐位元證明兩者不可區分。固定成常數後，「同一個例外型別 ＋ 同一個常數」即保證
# 回應本體相同。
#
# 定義在例外型別旁邊、而非 `hierarchy_service`：service 層已從本檔匯入例外，
# `membership_facade` 也已從本檔匯入，**不新增任何匯入方向**。
PROJECT_NOT_FOUND_DETAIL = "查不到專案"
SYSTEM_NOT_FOUND_DETAIL = "查不到系統"


class HierarchyValidationError(HierarchyError):
    """輸入不合法（`BR3.1`／`BR5.4`）。router 轉 422。"""


class HierarchyConflictError(HierarchyError):
    """衝突（`BR3.2`／`BR4.2`／`BR4.3`／`BR4.4`）。router 轉 **409**。

    `BR6.6`：這是對契約 `K-07` 的擴充——K-07 的 `raises` 沒有衝突型例外、
    其 OpenAPI 區塊沒有 409。router 必須**顯式**宣告
    `responses={409: {...}}`，否則該契約不進 spec、前端產不出型別，
    **而 CI 保持綠燈**（`unit-of-work.md:447` 逐字「非 2xx/422 的宣告數為 0」）。
    """


# ---------------------------------------------------------------------------
# Principal（`BR1.4`）
# ---------------------------------------------------------------------------

_MINT = object()
"""模組私有的鑄造令牌。不匯出、不出現在 `__all__`。"""


@dataclass(frozen=True)
class Principal:
    """已完成身分驗證的呼叫者。**只能由本模組鑄造**（`BR1.4`）。

    直接呼叫 `Principal(...)` 會 raise `TypeError`——必須持有 `_MINT`，
    而外部模組取不到它。這使「拿不到 principal 就呼叫不了 facade」成為
    型別層事實，關閉契約 `K-07` 具名 `residual_gap` 的一半。

    **另一半仍然開著**：「完全不碰 facade、直呼底層 service」擋不住
    （`BR1.5`／`OPEN-H2`）。
    """

    user_id: int
    role: Optional[str]
    _mint_token: Any = None
    #: 帳號是否已核准（`authorization_status == "approved"`）。由
    #: `mint_principal` 以 `services.rbac.user_is_approved` 填入——**沿用既有
    #: 判定，不另寫一份**（`team.md` 單一真實來源）。
    #:
    #: 置於 `_mint_token` **之後**且預設 `True`，使既有的位置參數順序不變。
    #: 預設 `True` 不是放寬：`Principal` 只能經 `mint_principal` 鑄造，而它
    #: 一律顯式傳入本欄位；預設值只對「不經鑄造入口」的路徑生效，而那條路徑
    #: 在 `__post_init__` 就被擋掉了。
    #:
    #: 讀者：`MemoryFacade._authorize_approved`（`U15` 補上的待核准帳號缺口）與
    #: `HierarchyFacade._authorize`（2026-10-20 補上同類缺口）。
    is_approved: bool = True

    def __post_init__(self) -> None:
        if self._mint_token is not _MINT:
            raise TypeError(
                "Principal 只能由 hierarchy_facade 鑄造（BR1.4）："
                "請呼叫 mint_principal()，不要直接建構。"
            )


def mint_principal(user: User) -> Principal:
    """由已驗證的 `User` 鑄造 `Principal`。這是唯一的鑄造入口。

    `is_approved` 以 `services.rbac.user_is_approved(user)` 判定：該函式以
    `getattr` 讀 `authorization_status`，缺欄位時視為 `approved`——故只帶
    `.id`／`.role` 的輕量物件（`tests_pg/test_membership_concurrency.py`）
    鑄造出來的行為與本欄位加入前相同。
    """
    return Principal(
        user_id=user.id,
        role=user.role,
        _mint_token=_MINT,
        is_approved=user_is_approved(user),
    )


class HierarchyFacade:
    """受保護操作的唯一授權入口（契約 `K-07` 的 `sole_entry`）。"""

    def __init__(self, db: Session) -> None:
        self._db = db

    # -- 授權判定（唯一一份）------------------------------------------------

    def _authorize(
        self, principal: Principal, action: str, project_id: Optional[int] = None
    ) -> None:
        """`BR1.1`：`K2` 判定。不通過 raise `HierarchyForbidden`。

        **判定先於任何讀寫**，失敗即中止（契約 `K-07` 的 `hard_rule`）。
        刻意不走 `require_story_action` 這個 FastAPI dependency——它 raise
        `HTTPException`，而本層的拒絕必須是 `HierarchyForbidden`。

        **待核准帳號一律拒絕**（2026-10-20 補，hierarchy-service code-generation
        review-01 的 Major）：自行註冊而尚未核准的帳號已持有 token，而
        `get_user_from_token` 只擋 `is_active`；少了這一行，角色落在 `K2` 矩陣內的
        待核准帳號能列舉、建立與刪除專案／系統。判定沿用 `Principal.is_approved`
        （`mint_principal` 以 `user_is_approved` 填入），與 `MemoryFacade` 同一個
        來源；拒絕形狀與角色不足相同，不另開一種錯誤。
        """
        if not principal.is_approved:
            raise HierarchyForbidden(story_id="K2", action=action)
        if not user_can(self._db, principal.role, "K2", action):
            if action == "edit":
                import services.project_access as project_access

                if project_access.is_platform_admin(principal.role):
                    project_access.add_audit(
                        self._db,
                        actor_user_id=principal.user_id,
                        action=project_access.ACTION_ADMIN_WRITE_DENIED,
                        project_id=project_id,
                    )
                    self._db.commit()
            raise HierarchyForbidden(story_id="K2", action=action)

    # -- 寫入路徑 -----------------------------------------------------------

    def create_project(self, principal: Principal, *, name: str):
        """`W1`。**非冪等，呼叫端不得自動重試**（`BR2.4`）。

        **本方法刻意不做 `BR6.5` 的擁有者檢查**：擁有者依定義就是請求者本人，
        沒有「別人的列」可碰。這是四條寫入路徑中唯一的例外，在此寫明以免
        被讀成漏寫。
        """
        self._authorize(principal, "edit")
        return hierarchy_service.create_project(
            self._db, owner_user_id=principal.user_id, name=name
        )

    def create_project_nocommit(self, principal: Principal, *, name: str):
        """`W1` 的**不 commit** 變體，供 `U19` 的組合寫入使用。

        與 `create_project()` 的唯一差別是**交易邊界歸呼叫端**：本方法 `flush`
        而不 `commit`，故「建立專案」與「寫入建立者的成員列」可以在同一個交易
        內（`U19` 的 `NFR12.18`／`[ND1]`=A／`OPEN-ND19-5`）。沒有它，組合實作
        會是兩個交易，中間失敗就留下一個**零成員專案**——正是 `[ND1]` 要消除的
        狀態。

        **`K2` 的授權判定與 `create_project()` 完全相同**，就在這裡、就這一份
        （`BR1.1`）。新增這個變體**沒有**開出一條繞過授權的路徑：它與另一支
        共用同一個 `_authorize`。

        呼叫端的義務：自行 `commit()`／`rollback()`。
        """
        self._authorize(principal, "edit")
        return hierarchy_service.create_project_nocommit(
            self._db, owner_user_id=principal.user_id, name=name
        )

    # 四個讀取路徑與三個寫入路徑的 `project_visible` 守門（`U14` ADR-0022 D-2–D-4 把讀取
    # 路徑納入；以下先寫三條寫入路徑，讀取路徑的順序見各方法 docstring）。
    #
    # 三條寫入路徑的共同順序（`U23`，`security-design.md` §二之二；functional-design
    # `R-01` 使用者裁決、nfr-requirements `R-03`／`R-04`）：
    #
    #   1. `_authorize(principal, "edit")`           → 403（`K2` 判定只有這一份）
    #   2. （僅 `delete_system`）取系統所屬專案       → 不存在 404「查不到系統」
    #   3. `project_visible(project_id)` 為假         → 404（不存在與不可見同一句）
    #   4. 既有擁有者檢查（`BR6.5`）                  → 404
    #   5. service 層（含 409：預設組、底下仍有東西）
    #
    # **守門在第 3 步，同時早於擁有者檢查與一切 409**：被移出的建立者（`owner_user_id`
    # 仍是他，但已不是成員）對「底下仍有系統」的專案只能得到 404，無法以 409 的剩餘數
    # 探測內容。放在擁有者檢查之前，使守門的語意不依賴擁有者檢查的存在。
    #
    # `project_visible` **必填、無預設、keyword-only**（七個方法皆同）：漏傳時 Python 在
    # 呼叫當下拋 `TypeError`（fail-closed）。給 `None` 預設並在方法內略過守門，任何未來的
    # 呼叫端漏傳就會靜默繞過——那正是 nfr-requirements `R-03` 點名的風險。非測試程式的唯一
    # 合法來源是 `MembershipFacade.project_visibility(principal)`（ast 靜態鎖 `S2`／`S3`；
    # `S3` 唯一例外為 `session_store.py` 經注入轉接器的 `resolve_work_target`，ADR-0022 D-8）。

    def create_system(
        self,
        principal: Principal,
        *,
        project_id: int,
        name: str,
        project_visible: Callable[[int], bool],
    ):
        """`W2`。**非冪等**（`BR2.4`）。順序見上方註解。"""
        self._authorize(principal, "edit", project_id=project_id)
        if not project_visible(project_id):
            raise HierarchyNotFound(PROJECT_NOT_FOUND_DETAIL)
        import services.project_access as project_access

        if not project_access.caller_may_edit(self._db, principal, project_id):
            raise HierarchyNotFound(PROJECT_NOT_FOUND_DETAIL)
        return hierarchy_service.create_system(
            self._db, project_id=project_id, name=name
        )

    def delete_project(
        self,
        principal: Principal,
        *,
        project_id: int,
        project_visible: Callable[[int], bool],
        project_admin: Callable[[int], bool],
    ) -> None:
        """`W6`（專案）。刪除由 `hierarchy_service.delete_project` 同一筆清掉系統、成員與分享，架構圖只解除掛載。

        誰可以刪：建立者（`owner_user_id`）或平台管理員。專案內角色不決定這件事，
        所以注入的 `project_admin` 不參與判定；簽名保留，呼叫端不用改。
        不是建立者、也不是平台管理員時，看不到的專案回 404，看得到但無權回 403。

        成功後記一行 INFO，含刪除者 `actor_user_id`。只記 id，不記名稱。
        """
        _ = project_admin
        if not principal.is_approved or not user_can(self._db, principal.role, "K2", "view"):
            raise HierarchyForbidden(story_id="K2", action="view")
        from models import Project
        import services.project_access as project_access

        project = self._db.query(Project).filter(Project.id == project_id).first()
        if project is None:
            raise HierarchyNotFound(PROJECT_NOT_FOUND_DETAIL)
        is_owner = project.owner_user_id == principal.user_id
        if not project_access.is_platform_admin(principal.role) and not is_owner:
            if not project_visible(project_id):
                raise HierarchyNotFound(PROJECT_NOT_FOUND_DETAIL)
            raise HierarchyForbidden(story_id="K2", action="delete")
        hierarchy_service.delete_project(
            self._db, project_id=project_id, actor_user_id=principal.user_id
        )
        logger.info(
            "刪除專案 project_id=%s actor_user_id=%s", project_id, principal.user_id
        )

    def delete_system(
        self,
        principal: Principal,
        *,
        system_id: int,
        project_visible: Callable[[int], bool],
        project_admin: Callable[[int], bool],
    ) -> None:
        """`W6`（系統）。本方法不級聯刪除架構圖；需求欄位值由 DDL 連帶刪除。

        `project_admin` 的理由同 `delete_project`（合併前必修第 25 列）：判定對象是
        系統**所屬專案**，在擁有者檢查之後。

        第 2 步**只取所屬專案、不做擁有者檢查**：若沿用 `assert_system_owned_by` 來載入
        系統（它同時做擁有者檢查），守門只能排在它之後，於是非成員對既有系統會先被
        擁有者檢查以**專案句**擋下，而不存在的系統回**系統句**——兩者可區分，構成存在性
        預言機（`security-design.md` §十 自檢 1）。守門判定為假時回**系統句**。

        直呼 service 層的 `get_project_of_system`、不經 `self.get_project_of_system`：
        後者會再做一次 `K2 view` 判定，而第 1 步的 `K2 edit` 已涵蓋讀取。
        """
        self._authorize(principal, "edit")
        project_id = hierarchy_service.get_project_of_system(
            self._db, system_id=system_id
        )
        if not project_visible(project_id):
            raise HierarchyNotFound(SYSTEM_NOT_FOUND_DETAIL)
        hierarchy_service.assert_system_owned_by(
            self._db, system_id=system_id, user_id=principal.user_id
        )
        if not project_admin(project_id):
            raise HierarchyProjectAdminRequired()
        hierarchy_service.delete_system(self._db, system_id=system_id)
        logger.info(
            "刪除系統 system_id=%s actor_user_id=%s", system_id, principal.user_id
        )

    # -- 架構圖掛到系統（build-and-test 本機驗證 F1，2026-11-12）-------------------
    #
    # **本階段新增、已核可 scope／requirements 尚未涵蓋**：FR9.1 只說系統對應架構圖檔、
    # FR9.5 只要求專案／系統的建立路徑，沒有「圖掛系統」的寫入路徑（`OPEN-H11`）。
    # 回補：requirements 新增「架構圖掛到系統」FR、user-stories 補 AC。
    #
    # 寫入資格**刻意與 `create_system` 相同**（`K2 edit` → 可見性 → 系統所屬專案的擁有者）：
    # 把圖掛進系統等於往該系統加內容，最接近的既有寫入路徑就是建立系統。另一個理由是讀取端：
    # 大腦的 `list_diagrams_of_system` 以 `assert_system_owned_by` 確認系統屬於呼叫者，
    # 若允許非擁有者的管理者掛圖，他掛上的圖大腦對他仍讀不到——放寬只會產生讀不到的掛載。
    # 不另要求 `project_admin`：`create_system` 也不要求，兩條「往系統加東西」的路徑一致。

    def assert_system_attachable(
        self,
        principal: Principal,
        *,
        system_id: int,
        project_visible: Callable[[int], bool],
    ) -> int:
        """呼叫者能否把圖掛到 `system_id`。通過回所屬專案 id；不通過一律拋例外，不回 False。

        順序沿用 `delete_system`：`K2 edit`（403）→ 取所屬專案（不存在 404 系統句）→
        可見性（404 系統句）→ 擁有者（404）。不存在與不可見回同一句，不新增存在性預言機。
        """
        self._authorize(principal, "edit")
        return self._attachable_after_authorize(principal, system_id, project_visible)

    def _attachable_after_authorize(
        self,
        principal: Principal,
        system_id: int,
        project_visible: Callable[[int], bool],
    ) -> int:
        """`assert_system_attachable` 的第 2–4 步。**呼叫前必須已做 `K2 edit`。**

        拆出來是為了讓 `set_diagram_system` 不必在同一個請求內重做一次授權判定，
        也讓 ast 靜態鎖（`test_project_visibility_static.py` 第 3 條）只看到「呼叫端注入
        `project_visibility(...)`」這一種形狀——本方法收的是已注入的判定，不在鎖的名單內。
        """
        project_id = hierarchy_service.get_project_of_system(
            self._db, system_id=system_id
        )
        if not project_visible(project_id):
            raise HierarchyNotFound(SYSTEM_NOT_FOUND_DETAIL)
        hierarchy_service.assert_system_owned_by(
            self._db, system_id=system_id, user_id=principal.user_id
        )
        return project_id

    def set_diagram_system(
        self,
        principal: Principal,
        *,
        diagram_id: int,
        system_id: Optional[int],
        project_visible: Callable[[int], bool],
    ):
        """把呼叫者**自己擁有的**圖掛到系統、改掛到另一個系統，或取消掛載（`system_id` 為 None）。

        1. `K2 edit`（403）；2. 圖必須屬呼叫者（`BR6.3`，否則 404，與不存在同一種結果）；
        3. 目標非 None 時走 `assert_system_attachable`。**只檢查目標、不檢查原系統**：
        圖是呼叫者自己的資產，取消掛載或移出只動到他自己的圖；若要求對原系統也有寫入資格，
        被移出專案的使用者會永遠無法把自己的圖拿回來，而該系統也因 `BR4.3` 永遠刪不掉。
        """
        self._authorize(principal, "edit")
        hierarchy_service.assert_diagram_owned_by(
            self._db, diagram_id=diagram_id, user_id=principal.user_id
        )
        if system_id is not None:
            self._attachable_after_authorize(principal, system_id, project_visible)
        diagram = hierarchy_service.set_diagram_system(
            self._db, diagram_id=diagram_id, system_id=system_id
        )
        logger.info(
            "架構圖歸屬變更 diagram_id=%s system_id=%s actor_user_id=%s",
            diagram_id,
            system_id,
            principal.user_id,
        )
        return diagram

    def record_diagram_change(
        self,
        principal: Principal,
        *,
        diagram_id: int,
        requirement_summary: str,
        requirement_label: str,
        actor_user_id: int,
    ):
        """`W4`。寫入端限**大腦委辦路徑**：`U12 work-orchestrator` 與大腦建圖元件
        `BrainDiagramCreation`（契約 `K-07` 修訂）。

        `K-07` 原文為「`U12 work-orchestrator` 是唯一寫入端」。261116-brain-create-diagram
        新增第二個寫入端（經大腦建立架構圖時記一筆「經大腦建立「<名稱>」」，FR7.1），
        修訂出處：`aidlc/spaces/default/intents/261116-brain-create-diagram/inception/
        contract-design/contract-summary.md` 的 C5。兩者都是大腦委辦的變更，`source`
        仍為 `brain_orchestration`（符合 `schema_rbac.sql` 該值的語意），不新增列舉值。

        **非冪等（一次異動一列），不得重試**（`BR2.4`）。

        `BR5.6`：`actor_user_id` 是**必填的具名參數**，刻意**不**預設為
        `principal.user_id`——`U4` 的欄位註解（`schema_rbac.sql:420`）逐字要求
        寫入端存入「實際造成異動的人」且「**must NOT default to the session
        owner**」，而在大腦編排流程裡 `principal` 極可能就是 session 擁有者。
        把它做成必填參數，是讓那個預設**在型別層不可能發生**。
        """
        self._authorize(principal, "edit")
        hierarchy_service.assert_diagram_owned_by(
            self._db, diagram_id=diagram_id, user_id=principal.user_id
        )
        return hierarchy_service.record_diagram_change(
            self._db,
            diagram_id=diagram_id,
            requirement_summary=requirement_summary,
            requirement_label=requirement_label,
            actor_user_id=actor_user_id,
        )

    # -- 列舉型讀取（套用 `BR6.1` 的擁有者範圍 ∩ `U23` 可見性，ADR-0022）---------

    def list_projects(self, principal: Principal, *, project_visible: Callable[[int], bool]):
        """`W7`。擁有者範圍（`BR6.1`）列舉後**只保留可見者**（ADR-0022 D-3）。

        唯一的應用程式呼叫端是大腦目錄（`brain_gateway._build_catalog`）。可見性閉包為
        批次形狀（ADR-0022 D-5），故語句數固定 3（授權、列舉、可見集合各 1），與擁有專案數無關。
        """
        self._authorize(principal, "view")
        import services.project_access as project_access

        projects = project_access.list_usable_projects(self._db, principal)
        return [p for p in projects if project_visible(p.id)]

    def list_shared_projects(self, principal: Principal):
        """分享給呼叫者、且不是他建立的專案。缺 K2 view 時 403，不是空清單。"""
        self._authorize(principal, "view")
        import services.project_access as project_access

        ids = project_access.shared_project_ids(self._db, principal)
        return hierarchy_service.list_projects_by_ids(self._db, project_ids=ids)

    def list_systems(
        self,
        principal: Principal,
        *,
        project_id: int,
        project_visible: Callable[[int], bool],
    ):
        """`W7`。先確認專案屬請求者或已分享給請求者，再判可見性；任一不成立回同一句「查不到專案」（ADR-0022 D-3）。

        261213-brain-entry-ux FR3.2：被分享的專案不再被「必須是擁有者」擋下。範圍是擁有者 ∪ 被分享
        （`project_shares`，**不含**平台管理員的全庫權限，FR3.4）；可見性判定不變。
        """
        self._authorize(principal, "view")
        hierarchy_service.assert_project_in_scope(
            self._db, project_id=project_id, user_id=principal.user_id
        )
        if not project_visible(project_id):
            raise HierarchyNotFound(PROJECT_NOT_FOUND_DETAIL)
        return hierarchy_service.list_systems(self._db, project_id=project_id)

    def resolve_work_target(
        self,
        principal: Principal,
        *,
        project_visible: Callable[[int], bool],
        project_id: Optional[int] = None,
        system_id: Optional[int] = None,
        diagram_id: Optional[int] = None,
    ) -> dict:
        """`W3`。`SessionContext`（`U10`）的消費路徑。

        **唯讀且冪等，可安全重試**（`BR2.4`）。
        資源識別為具名參數，不得藏在 payload 內（`BR1.2`）。

        `BR6.1`：解析的目標若不屬請求者，回「查不到」。少了這一步，
        `SessionContext` 可以把任何人的識別碼解析成合法的作業對象——
        而這是**同進程**路徑，**沒有任何 router 層會替它補上範圍檢查**。

        ADR-0022 D-4（`[EPD1]`=A）：解析出的 `projectId` 非 null 且不可見時——
        明確指定了 `project_id` 或 `system_id` → `HierarchyNotFound`（與指定別人的專案或
        系統逐字相同）；只由圖推導 → 回 `{projectId: None, systemId: None, diagramId: <圖>}`、
        無錯誤（圖屬請求者本人）。
        """
        self._authorize(principal, "view")
        resolved = hierarchy_service.resolve_work_target(
            self._db,
            owner_user_id=principal.user_id,
            project_id=project_id,
            system_id=system_id,
            diagram_id=diagram_id,
        )
        pid = resolved["projectId"]
        if pid is None or project_visible(pid):
            return resolved
        if project_id is not None or system_id is not None:
            raise HierarchyNotFound(
                PROJECT_NOT_FOUND_DETAIL if project_id is not None else SYSTEM_NOT_FOUND_DETAIL
            )
        return {"projectId": None, "systemId": None, "diagramId": resolved["diagramId"]}

    def describe_work_target(
        self,
        principal: Principal,
        *,
        project_visible: Callable[[int], bool],
        project_id: Optional[int] = None,
        system_id: Optional[int] = None,
        diagram_id: Optional[int] = None,
    ) -> dict:
        """ADR-0022 D-2：作業對象三層名稱。**唯讀、冪等、不寫稽核、不拋查不到。**

        | 步 | 動作 | SQL |
        |---|---|---|
        | ① | `_authorize(principal, "view")`；`HierarchyForbidden` **不在本方法捕捉** | 1 |
        | ② | `hierarchy_service.describe_work_target`（擁有者範圍逐層查） | ≤ 3 |
        | ③ | 明確指定路徑且三元組中出現的任一所屬專案不可見 → 三名稱皆 null | ≤ 1 |
        | ④ | 否則回 ② 的名稱（只有圖的路徑：不判可見性、不推導上層） | 0 |

        「不存在」「不屬請求者」「不可見」對呼叫端逐位元相同（三名稱 null、不另拋錯），
        不新增探測面。回傳 dict 鍵：`projectName`／`systemName`／`diagramName`。
        """
        self._authorize(principal, "view")
        found = hierarchy_service.describe_work_target(
            self._db,
            owner_user_id=principal.user_id,
            project_id=project_id,
            system_id=system_id,
            diagram_id=diagram_id,
        )
        if found.explicit and any(not project_visible(pid) for pid in sorted(found.project_ids)):
            return {"projectName": None, "systemName": None, "diagramName": None}
        if not found.explicit:
            # 只有圖的路徑：上層名稱恆為 None（服務層本就不查），不判可見性（nfr-design R-01）。
            return {"projectName": None, "systemName": None, "diagramName": found.names["diagramName"]}
        return dict(found.names)

    def list_diagrams_of_system(
        self, principal: Principal, *, system_id: int, include_drafts: bool
    ) -> list:
        """系統下已掛載的圖：`[(diagram_id, title, diagram_status, updated_at), ...]`，
        新到舊（`updated_at` 降冪、再 `diagram_id` 降冪）。**唯讀、冪等。**

        `include_drafts` 必填（261116-brain-create-diagram ADR-005／契約 C5）。

        專案擁有者與被分享的人，會看到該系統底下全部已掛載的圖。
        其他人回「查不到」（`HierarchyNotFound`），與系統不存在同一種結果。
        """
        self._authorize(principal, "view")
        project_id = hierarchy_service.get_project_of_system(
            self._db, system_id=system_id
        )
        from services.project_access import artifacts_follow_project

        if not artifacts_follow_project(self._db, principal, project_id):
            raise HierarchyNotFound(SYSTEM_NOT_FOUND_DETAIL)
        return hierarchy_service.list_diagrams_of_system(
            self._db,
            system_id=system_id,
            owner_user_id=None,
            include_drafts=include_drafts,
        )

    def list_diagram_changes(
        self,
        principal: Principal,
        *,
        label: Optional[str] = None,
        system_id: Optional[int] = None,
    ):
        """`W5`／`W8`。`DG-3` 的落地（`BR5.1`）。

        `BR6.3`：可見性以**架構圖自身的擁有者**（`user_diagrams.user_id`，
        NOT NULL）判定，**不上溯 `system`→`project`**。理由已實測：
        新建的圖從未被指派系統歸屬（`OPEN-H11`），上溯會對每一張新圖斷掉。

        **以系統為條件查詢時，新圖的紀錄一律查不到**——那是 `OPEN-H11` 的
        直接後果，不是本方法的缺陷。以標籤查詢不受影響。

        `NFR7.1`：回應**不得被呈現為完整變更歷史**；涵蓋範圍由 `source` 宣告。
        """
        self._authorize(principal, "view")
        owner_user_id: Optional[int] = principal.user_id
        if system_id is not None:
            from services.project_access import artifacts_follow_project

            try:
                project_id = hierarchy_service.get_project_of_system(
                    self._db, system_id=system_id
                )
            except HierarchyNotFound:
                return []
            if artifacts_follow_project(self._db, principal, project_id):
                owner_user_id = None
        return hierarchy_service.list_diagram_changes(
            self._db,
            owner_user_id=owner_user_id,
            label=label,
            system_id=system_id,
        )

    # -- 成員範圍列舉的資料來源（`U23`；**唯一合法呼叫端是 `MembershipFacade`**）--
    #
    # 這兩支**不做擁有者檢查**、回傳 model 物件——它們不屬於上面 `BR6.4` 的
    # 「判定支援型查詢」（那一組只回 `bool`／`int`），而是 `[PP1]`=A 的列舉放寬的資料
    # 來源：哪些 id 可見由 `MembershipFacade` 以成員可見性決定（`BR87.3`），本層只負責
    # `K2 view` 判定與取資料。
    #
    # **任何其他呼叫端直呼它們即繞過成員判定，且不會報錯**——故以 ast 靜態測試鎖住
    # 呼叫位置（`BR87.7`，`tests/test_project_visibility_static.py`）。docstring 的
    # 宣告只是說明，機械強制以該測試為準。

    def list_projects_by_ids(
        self, principal: Principal, *, project_ids: Sequence[int]
    ) -> List[Any]:
        """以 id 集合取專案，依 id 遞增。**唯一合法呼叫端：`MembershipFacade`。**

        第一行即 `K2 view` 判定——**集合為空也先判定**（`BR87.1`）：缺 `K2` 的使用者
        即使可見集合為空，也必須得到 403 而不是 200 `[]`（`M5` 突變的必要構造）。
        """
        self._authorize(principal, "view")
        return hierarchy_service.list_projects_by_ids(
            self._db, project_ids=project_ids
        )

    def list_systems_unscoped(
        self, principal: Principal, *, project_id: int
    ) -> List[Any]:
        """取該專案的全部系統，**不做擁有者檢查**。**唯一合法呼叫端：`MembershipFacade`。**

        呼叫端已確認專案存在且在請求者的可見集合內（`BR87.2` 的三步）。第一行仍做
        `K2 view` 判定：`K2` 判定只有這一份落點，不假設呼叫端已檢查。
        """
        self._authorize(principal, "view")
        return hierarchy_service.list_systems(self._db, project_id=project_id)

    # -- 判定支援型查詢（**刻意不套列範圍**，`BR6.4`）------------------------
    #
    # 三道約束取代範圍過濾，**缺一即不成立**：
    #   (1) **只能同進程呼叫**——不得經任何 HTTP path 暴露。
    #       `hierarchy_router.py` 不 import 本組方法。
    #   (2) **只回傳判定所需的最小欄位**——`bool`／`int`／`int`。
    #       不回傳 model 物件、不回傳名稱、不回傳任何可列舉的集合，
    #       故只能驗證一個**已經知道識別碼**的資源，不能枚舉未知的。
    #       這是「可驗證」與「可枚舉」之間的唯一分界。
    #   (3) **呼叫端必須自己完成授權判定**——契約 `K-16`／`K-17` 的 `hard_rule`
    #       已如此要求，且兩層 facade **不得互相假設對方已檢查**。
    #
    # 為什麼不套列範圍：`components.md:559-561`／`:618-620` 的 `U19`／`U20`
    # interaction 逐字是「驗證專案存在、讀取 ownerUserId」與「驗證系統存在、
    # 取得其所屬專案」——**存在的目的就是查別人的專案**。
    # `K-16` 的 `assert_can_deactivate(principal, target_user_id)` 要查的是
    # **被停用者**名下的專案；套上範圍會讓 `LastAdminGuard` 永不觸發，
    # 而該契約的 `no_database_backstop` 逐字寫「**這個檢查是唯一防線**」。
    #
    # 代價已登錄為 `OPEN-H10`：本 facade 因此成為一個「可問出特定專案擁有者
    # 是誰」的通道。緩解靠上述三道約束，**不是**靠範圍過濾。

    def project_exists(self, principal: Principal, *, project_id: int) -> bool:
        """判定支援型。回傳 `bool`，**不套列範圍**（`BR6.4`）。"""
        self._authorize(principal, "view")
        return hierarchy_service.project_exists(self._db, project_id=project_id)

    def get_project_owner(self, principal: Principal, *, project_id: int) -> int:
        """判定支援型。回傳擁有者 id（`int`），**不套列範圍**（`BR6.4`）。"""
        self._authorize(principal, "view")
        return hierarchy_service.get_project_owner(self._db, project_id=project_id)

    def get_project_of_system(self, principal: Principal, *, system_id: int) -> int:
        """判定支援型。回傳所屬專案 id（`int`），**不套列範圍**（`BR6.4`）。"""
        self._authorize(principal, "view")
        return hierarchy_service.get_project_of_system(
            self._db, system_id=system_id
        )


# 循環依賴的另一端——理由見檔頭 logger 下方的註解。
import services.hierarchy_service as hierarchy_service  # noqa: E402

__all__ = [
    "PROJECT_NOT_FOUND_DETAIL",
    "SYSTEM_NOT_FOUND_DETAIL",
    "HierarchyError",
    "HierarchyForbidden",
    "HierarchyNotFound",
    "HierarchyValidationError",
    "HierarchyConflictError",
    "Principal",
    "mint_principal",
    "HierarchyFacade",
]
