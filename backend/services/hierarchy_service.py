"""
hierarchy_service.py — `U7 hierarchy-service` 的服務層

**本層沒有第二道角色檢查**（`BR1.3`，誠實宣告而非遺漏）：授權判定只有一份，
在 `hierarchy_facade.HierarchyFacade`。那是契約 `K-07` 選的模型。
後果：同進程直呼本模組的函式會**完整繞過 RBAC**，且繞過是**靜默的**
——不會有錯誤，只會沒有檢查。`BR1.5` 要求以可執行的 import 掃查守住這一點，
而**本單元無法自己驗證它**（`OPEN-H2`）。

錯誤處理形狀沿用 `team.md` 的既有慣例：DB／驗證錯誤**直接 raise**，
不以 `try/except` 吞掉；`try/except` 只用在外部依賴邊界，而本模組沒有。
"""

from __future__ import annotations

import logging
from typing import FrozenSet, List, NamedTuple, Optional, Sequence

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from models import (
    DIAGRAM_STATUS_DRAFT,
    DiagramChangeRecord,
    Project,
    ProjectAuditEvent,
    ProjectMember,
    ProjectShare,
    System,
    SystemRequirementField,
    UserDiagram,
)
from services.hierarchy_facade import (
    PROJECT_NOT_FOUND_DETAIL,
    SYSTEM_NOT_FOUND_DETAIL,
    HierarchyConflictError,
    HierarchyNotFound,
    HierarchyValidationError,
)

logger = logging.getLogger("cloud360.hierarchy_service")

SOURCE_BRAIN_ORCHESTRATION = "brain_orchestration"
ALLOWED_CHANGE_SOURCES = frozenset({SOURCE_BRAIN_ORCHESTRATION})
"""`BR5.3`：`U4` 的 DDL CHECK 只允許這一個值。

`U4` 的欄位註解（`schema_rbac.sql:418`）逐字：「Adding a future writer =
add an enum value, **no schema migration**」——擴充允許值不是 schema 變更。
"""


# ---------------------------------------------------------------------------
# 名稱驗證（`BR3.1`）
# ---------------------------------------------------------------------------


def _validated_name(name: str) -> str:
    """`BR3.1`：去除前後空白後長度必須大於 0。

    DDL 另有 `CHECK (length(trim(name)) > 0)`；本函式存在的理由是讓錯誤訊息
    對使用者有意義，而不是讓資料庫丟一個約束名稱出來。
    """
    if name is None:
        raise HierarchyValidationError("名稱不得為空")
    trimmed = name.strip()
    if not trimmed:
        raise HierarchyValidationError("名稱不得為空白")
    return trimmed


# ---------------------------------------------------------------------------
# 擁有者檢查（`BR6.1` 讀取範圍 ＋ `BR6.5` 寫入範圍）
#
# 三者都 raise `HierarchyNotFound`，**刻意與真正的不存在回同一種結果**
# ——否則回應本身就是一個存在性預言機（`BR6.1` 逐字：回「查不到」而非
# 「無權限」，不以錯誤碼洩漏該資源存在）。
#
# 專案與系統的訊息自 `U23` 起為**不含 id 的固定常數**（`PROJECT_NOT_FOUND_DETAIL`／
# `SYSTEM_NOT_FOUND_DETAIL`，定義與理由見 `hierarchy_facade.py`）。架構圖那一句
# 仍帶 id：它不在 `U23` 的五條路徑內。
# ---------------------------------------------------------------------------


def assert_project_owned_by(db: Session, *, project_id: int, user_id: int) -> Project:
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None or project.owner_user_id != user_id:
        raise HierarchyNotFound(PROJECT_NOT_FOUND_DETAIL)
    return project


def _shared_with(user_id: int):
    """`project_shares` 中收件人為 `user_id` 的專案 id 子查詢（可嵌進同一條語句，不增加語句數）。"""
    return select(ProjectShare.project_id).where(ProjectShare.recipient_user_id == user_id)


def assert_project_in_scope(db: Session, *, project_id: int, user_id: int) -> Project:
    """擁有者，或專案已分享給 `user_id`（261213-brain-entry-ux FR3.2）。

    與 `assert_project_owned_by` 同一句「查不到專案」：不存在、不屬於呼叫者且未分享，三者逐位元相同。
    範圍是**擁有者 ∪ 明確分享**；平台管理員的全庫清單權限不在此層（FR3.4）。擁有者路徑與
    `assert_project_owned_by` 的語句數相同；非擁有者才多查一次分享表。
    """
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HierarchyNotFound(PROJECT_NOT_FOUND_DETAIL)
    if project.owner_user_id != user_id:
        shared = (
            db.query(ProjectShare.id)
            .filter(
                ProjectShare.project_id == project_id,
                ProjectShare.recipient_user_id == user_id,
            )
            .first()
        )
        if shared is None:
            raise HierarchyNotFound(PROJECT_NOT_FOUND_DETAIL)
    return project


def assert_system_owned_by(db: Session, *, system_id: int, user_id: int) -> System:
    system = db.query(System).filter(System.id == system_id).first()
    if system is None:
        raise HierarchyNotFound(SYSTEM_NOT_FOUND_DETAIL)
    # 系統的擁有者是**其所屬專案的**擁有者——systems 表本身沒有 owner 欄位。
    assert_project_owned_by(db, project_id=system.project_id, user_id=user_id)
    return system


def assert_diagram_owned_by(
    db: Session, *, diagram_id: int, user_id: int
) -> UserDiagram:
    """`BR6.3`：以架構圖自身的 `user_id`（NOT NULL）判定，**不上溯系統**。"""
    diagram = db.query(UserDiagram).filter(UserDiagram.id == diagram_id).first()
    if diagram is None or diagram.user_id != user_id:
        raise HierarchyNotFound(f"查不到架構圖 {diagram_id}")
    return diagram


# ---------------------------------------------------------------------------
# 建立路徑（`BR2.x`／`BR3.x`）
# ---------------------------------------------------------------------------


def create_project_nocommit(
    db: Session, *, owner_user_id: int, name: str
) -> Project:
    """`W1` 的**不 commit** 變體。`BR2.1`：建立路徑的單一寫入端。

    **為什麼需要這一支**（`U19` 的 `OPEN-ND19-5`，blocking）：`[ND1]`=A 要求
    「建立專案」與「寫入建立者的成員列」在**同一個交易**內（`NFR12.18`），
    而下面的 `create_project()` **自己 `db.commit()`**。天真的組合實作因此是
    **兩個交易**：`U7` 先 commit、`U19` 再寫成員列並 commit，兩者之間若失敗就
    留下一個**零成員專案**——正是 `[ND1]` 要消除的那個狀態，而 `BR2.1` 的守門
    只在「減少管理者」時觸發，擋不住「一開始就沒有」。

    故**交易邊界歸呼叫端**。本函式 `flush()` 而不 `commit()`：`flush` 會把
    `INSERT` 送到資料庫並取回 `project.id`（組合寫入需要它），但不結束交易，
    所以任一步失敗時兩個寫入一起回滾。

    `create_project()` 保留原樣的對外行為（它只是本函式 ＋ `commit`），
    故既有呼叫端與既有測試完全不受影響。

    `BR3.3`（誠實宣告）：同名檢查到 flush 之間有 TOCTOU 空窗——唯一性是
    **最佳努力而非不變量**，因為 DDL 刻意沒有唯一索引（`[F5]`=C）。
    **名稱永遠不是鍵。**
    """
    trimmed = _validated_name(name)
    # BR3.2：同擁有者範圍內檢查同名。
    existing = (
        db.query(Project)
        .filter(Project.owner_user_id == owner_user_id, Project.name == trimmed)
        .first()
    )
    if existing is not None:
        raise HierarchyConflictError(f"已有同名專案：{trimmed}")
    project = Project(
        name=trimmed,
        owner_user_id=owner_user_id,
        is_default=False,  # BR2.3：新建者一律為否；True 只由遷移程式寫入
    )
    db.add(project)
    db.flush()
    return project


def create_project(db: Session, *, owner_user_id: int, name: str) -> Project:
    """`W1`。`BR2.1`：建立路徑的單一寫入端（兩個使用者入口共用）。

    **自己 commit**，故**不可**用於需要與其他寫入同交易的組合路徑——那一條走
    `create_project_nocommit()`（見它的 docstring：`U19` 的 `OPEN-ND19-5`）。
    """
    project = create_project_nocommit(db, owner_user_id=owner_user_id, name=name)
    db.commit()
    db.refresh(project)
    logger.info("建立專案 %s（擁有者 %s）", project.id, owner_user_id)
    return project


def create_system(db: Session, *, project_id: int, name: str) -> System:
    """`W2`。呼叫端已完成 `BR6.5` 的擁有者檢查與 `BR2.2` 的存在驗證。"""
    trimmed = _validated_name(name)
    existing = (
        db.query(System)
        .filter(System.project_id == project_id, System.name == trimmed)
        .first()
    )
    if existing is not None:
        raise HierarchyConflictError(f"該專案下已有同名系統：{trimmed}")
    system = System(project_id=project_id, name=trimmed, is_default=False)
    db.add(system)
    db.commit()
    db.refresh(system)
    logger.info("建立系統 %s（專案 %s）", system.id, project_id)
    return system


# ---------------------------------------------------------------------------
# 刪除路徑（`BR4.x`）—— **任何情況都不級聯**
# ---------------------------------------------------------------------------


def delete_project(
    db: Session, *, project_id: int, actor_user_id: Optional[int] = None
) -> None:
    """刪除專案，並在同一筆交易清掉系統、成員與分享。架構圖只解除掛載。

    預設專案仍拒絕。任一步失敗則整筆回滾。`before_commit` 僅供測試注入失敗。
    """
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise HierarchyNotFound(PROJECT_NOT_FOUND_DETAIL)
    if project.is_default:
        raise HierarchyConflictError("預設專案不可刪除")
    owner_user_id = project.owner_user_id
    try:
        system_ids = [
            row[0]
            for row in db.query(System.id).filter(System.project_id == project_id).all()
        ]
        if system_ids:
            (
                db.query(UserDiagram)
                .filter(UserDiagram.system_id.in_(system_ids))
                .update({UserDiagram.system_id: None}, synchronize_session=False)
            )
            (
                db.query(SystemRequirementField)
                .filter(SystemRequirementField.system_id.in_(system_ids))
                .delete(synchronize_session=False)
            )
            (
                db.query(System)
                .filter(System.id.in_(system_ids))
                .delete(synchronize_session=False)
            )
        (
            db.query(ProjectShare)
            .filter(ProjectShare.project_id == project_id)
            .delete(synchronize_session=False)
        )
        (
            db.query(ProjectMember)
            .filter(ProjectMember.project_id == project_id)
            .delete(synchronize_session=False)
        )
        db.delete(project)
        if actor_user_id is not None:
            target = owner_user_id if actor_user_id != owner_user_id else None
            db.add(
                ProjectAuditEvent(
                    actor_user_id=actor_user_id,
                    action="project_deleted",
                    project_id=project_id,
                    target_user_id=target,
                )
            )
        hook = getattr(delete_project, "before_commit", None)
        if hook is not None:
            hook(db)
        db.commit()
    except (HierarchyNotFound, HierarchyConflictError):
        raise
    except Exception:
        db.rollback()
        raise
    logger.info("刪除專案 %s", project_id)


def delete_system(db: Session, *, system_id: int) -> None:
    """`W6`（系統）。呼叫端已完成 `BR6.5` 的擁有者檢查。"""
    system = db.query(System).filter(System.id == system_id).first()
    if system is None:
        raise HierarchyNotFound(SYSTEM_NOT_FOUND_DETAIL)
    if system.is_default:
        raise HierarchyConflictError("預設系統不可刪除")
    # BR4.3：仍有架構圖歸屬於它即拒絕。保護的是「遷移後歸屬為空的架構圖
    # 列數必須為 0」——那是 `U4` 擁有且已有測試的不變量。
    # 註：DDL 的 ON DELETE RESTRICT 也會擋，但訊息對使用者無意義。
    # 261116-brain-create-diagram FR6.4b：**草稿也算**——不得加狀態過濾，
    # 否則只有草稿的系統會通過本檢查、再撞上資料庫的 RESTRICT。
    remaining = (
        db.query(UserDiagram).filter(UserDiagram.system_id == system_id).count()
    )
    if remaining > 0:
        raise HierarchyConflictError(
            f"系統底下仍有 {remaining} 張架構圖，請先移動或刪除它們"
        )
    db.delete(system)
    db.commit()
    logger.info("刪除系統 %s", system_id)


# ---------------------------------------------------------------------------
# 列舉型讀取（`BR6.1`）
# ---------------------------------------------------------------------------


def list_projects(db: Session, *, owner_user_id: int) -> List[Project]:
    """`BR6.1`：只回傳擁有者等於請求者的列。"""
    return (
        db.query(Project)
        .filter(Project.owner_user_id == owner_user_id)
        .order_by(Project.id)
        .all()
    )


def list_projects_by_ids(db: Session, *, project_ids: Sequence[int]) -> List[Project]:
    """`U23`：以 id 集合取專案，依 id 遞增。**不做任何範圍過濾。**

    呼叫端（`HierarchyFacade.list_projects_by_ids`）已完成 `K2 view` 判定，
    id 集合由 `MembershipFacade` 以成員可見性算出（`BR87.3`）。

    空集合直接回 `[]`、**不發** `IN ()`——那在部分方言是語法錯誤，且沒有任何列可回。
    一條語句取全部（`PPN-06`：語句數與 P 無關），不得改成逐 id 取。
    """
    ids = sorted({int(pid) for pid in project_ids})
    if not ids:
        return []
    return (
        db.query(Project)
        .filter(Project.id.in_(ids))
        .order_by(Project.id)
        .all()
    )


def list_systems(db: Session, *, project_id: int) -> List[System]:
    """呼叫端已確認該專案屬請求者（`BR6.1`）。"""
    return (
        db.query(System)
        .filter(System.project_id == project_id)
        .order_by(System.id)
        .all()
    )



def set_diagram_system(
    db: Session, *, diagram_id: int, system_id: Optional[int]
) -> UserDiagram:
    """把架構圖掛到系統、改掛，或（`system_id` 為 None）取消掛載。

    build-and-test 本機驗證 F1 的修正（2026-11-12；**本階段新增、已核可 scope／
    requirements 尚未涵蓋**）。呼叫端（`HierarchyFacade.set_diagram_system`）已完成
    `K2 edit`、圖的擁有者檢查與目標系統的寫入資格判定；本層同 `BR1.3`，沒有第二道檢查。
    """
    diagram = db.query(UserDiagram).filter(UserDiagram.id == diagram_id).first()
    if diagram is None:
        raise HierarchyNotFound(f"查不到架構圖 {diagram_id}")
    diagram.system_id = system_id
    db.commit()
    db.refresh(diagram)
    logger.info("架構圖 %s 的系統歸屬改為 %s", diagram_id, system_id)
    return diagram


def list_diagrams_of_system(
    db: Session, *, system_id: int, owner_user_id: Optional[int] = None, include_drafts: bool
) -> List[tuple]:
    """`U12 work-orchestrator` 的跨單元新增（`U12` functional-spec 2.4）。

    回傳該系統下已掛載的圖的 `(diagram_id, title, diagram_status, updated_at)`，依
    `updated_at` 降冪、相同時 `diagram_id` 降冪（新到舊；261116-brain-create-diagram 契約 C5）。
    `system_id` 為空的圖不屬於任何系統（`OPEN-H11`）。

    `include_drafts` **必填、沒有預設值**（ADR-005／FR6.4c）：「判斷底下有沒有圖」
    的呼叫端（反問候選、重名判斷、工作編排選圖）傳 `True`；「拿圖來用或對外呈現」
    的呼叫端傳 `False`。漏寫在呼叫時就是 `TypeError`，不會默默用錯。

    `owner_user_id` 有值時只回那個人的圖。`None` 表示呼叫端已確認看得到
    這個系統所屬的專案，專案底下的圖全部列出。沒掛系統的圖不會出現。
    """
    query = (
        db.query(UserDiagram.id, UserDiagram.title, UserDiagram.status, UserDiagram.updated_at)
        .filter(UserDiagram.system_id == system_id)
    )
    if owner_user_id is not None:
        query = query.filter(UserDiagram.user_id == owner_user_id)
    if not include_drafts:
        query = query.filter(UserDiagram.status != DIAGRAM_STATUS_DRAFT)
    # build-and-test：`.desc()` 不帶 NULLS 子句時，PostgreSQL 把 NULL 排最前、SQLite 排最後
    # （本機一次性 PostgreSQL 17 實測）。FR3.6 要「最近更新由新到舊」，沒有更新時間的圖
    # 不該排在最前，故明訂 NULLS LAST，使兩種方言一致。
    rows = query.order_by(
        UserDiagram.updated_at.desc().nulls_last(), UserDiagram.id.desc()
    ).all()
    return [(int(row[0]), row[1], row[2], row[3]) for row in rows]


def resolve_work_target(
    db: Session,
    *,
    owner_user_id: int,
    project_id: Optional[int] = None,
    system_id: Optional[int] = None,
    diagram_id: Optional[int] = None,
) -> dict:
    """`W3`。唯讀且冪等（`BR2.4`）。專案與系統層套 `BR6.1` 的擁有者範圍，
    並放寬到分享給呼叫者的專案（261213-brain-entry-ux FR3.2）；圖層仍只認圖自身的擁有者。"""
    resolved: dict = {"projectId": None, "systemId": None, "diagramId": None}
    if project_id is not None:
        assert_project_in_scope(db, project_id=project_id, user_id=owner_user_id)
        resolved["projectId"] = project_id
    if system_id is not None:
        system = db.query(System).filter(System.id == system_id).first()
        if system is None:
            raise HierarchyNotFound(SYSTEM_NOT_FOUND_DETAIL)
        # 系統的擁有範圍＝其所屬專案的範圍（與 `assert_system_owned_by` 同一個拒絕形狀）。
        assert_project_in_scope(db, project_id=system.project_id, user_id=owner_user_id)
        resolved["systemId"] = system_id
        resolved["projectId"] = system.project_id
    if diagram_id is not None:
        diagram = assert_diagram_owned_by(
            db, diagram_id=diagram_id, user_id=owner_user_id
        )
        resolved["diagramId"] = diagram_id
        # 架構圖的歸屬權威來源是 system_id，而它**可能為空**
        # （`OPEN-H11`：新建的圖從未被指派系統）。為空時不推導上層，
        # 且**不**因此拒絕——圖本身的擁有者已驗證過。
        if diagram.system_id is not None:
            resolved["systemId"] = diagram.system_id
            system = db.query(System).filter(System.id == diagram.system_id).first()
            if system is not None:
                resolved["projectId"] = system.project_id
    return resolved


class WorkTargetNames(NamedTuple):
    """`describe_work_target` 的回傳（ADR-0022 D-2 ②）。

    - `names`：`projectName`／`systemName`／`diagramName` 三鍵，查不到或不屬請求者的層為 `None`。
    - `project_ids`：三元組中**出現**的相異所屬專案 id——`project_id` 參數（若專案層查得）、
      系統列所屬專案、圖所屬系統的專案。facade 的第 ③ 步對它們逐一判可見性（nfr-design `R-06`）。
    - `explicit`：是否為**明確指定路徑**（`project_id` 或 `system_id` 非 null）。只有圖的路徑
      不判可見性、不推導上層（nfr-design `R-01` 使用者裁決）。
    """

    names: dict
    project_ids: FrozenSet[int]
    explicit: bool


def describe_work_target(
    db: Session,
    *,
    owner_user_id: int,
    project_id: Optional[int] = None,
    system_id: Optional[int] = None,
    diagram_id: Optional[int] = None,
) -> WorkTargetNames:
    """ADR-0022 D-2 ②：以擁有者範圍逐層取名稱。**純查詢：唯讀、冪等、不拋查不到、不寫稽核。**

    每層至多一條 SQL（`performance-design.md` §三之一）：
      - 專案層：主鍵 ＋ 擁有者一條；
      - 系統層：`systems` join `projects` 一條（**不**沿用兩條的 `assert_system_owned_by`，
        否則每組上界變 6，超過裁決的 5——`W5` 突變）；
      - 圖層：`user_diagrams` left join `systems` 一條，同時取圖所屬系統的 `project_id`
        （孤兒圖的 `system_id` 為 null，left join 使它仍查得到圖名）。
    查不到或不屬請求者的層為 `None`；空字串名稱原樣保留（不轉 null）。
    """
    names: dict = {"projectName": None, "systemName": None, "diagramName": None}
    project_ids: set = set()
    # 261213-brain-entry-ux FR3.2：專案與系統層的範圍＝擁有者 ∪ 被分享（圖層仍只認圖自身的擁有者）。
    in_scope = or_(Project.owner_user_id == owner_user_id, Project.id.in_(_shared_with(owner_user_id)))
    if project_id is not None:
        row = (
            db.query(Project.name)
            .filter(Project.id == project_id, in_scope)
            .first()
        )
        if row is not None:
            names["projectName"] = row[0]
            project_ids.add(int(project_id))
    if system_id is not None:
        row = (
            db.query(System.name, System.project_id)
            .join(Project, Project.id == System.project_id)
            .filter(System.id == system_id, in_scope)
            .first()
        )
        if row is not None:
            names["systemName"] = row[0]
            project_ids.add(int(row[1]))
    if diagram_id is not None:
        row = (
            db.query(UserDiagram.title, System.project_id)
            .outerjoin(System, System.id == UserDiagram.system_id)
            .filter(UserDiagram.id == diagram_id, UserDiagram.user_id == owner_user_id)
            .first()
        )
        if row is not None:
            names["diagramName"] = row[0]
            if row[1] is not None:
                project_ids.add(int(row[1]))
    return WorkTargetNames(
        names=names,
        project_ids=frozenset(project_ids),
        explicit=project_id is not None or system_id is not None,
    )


# ---------------------------------------------------------------------------
# 變更紀錄（`BR5.x`／`BR6.3`）
# ---------------------------------------------------------------------------


def record_diagram_change(
    db: Session,
    *,
    diagram_id: int,
    requirement_summary: str,
    requirement_label: str,
    actor_user_id: int,
    source: str = SOURCE_BRAIN_ORCHESTRATION,
) -> DiagramChangeRecord:
    """`W4`。非冪等（`BR2.4`）。"""
    # BR5.3：來源值必須在允許值集合內。
    if source not in ALLOWED_CHANGE_SOURCES:
        raise HierarchyValidationError(
            f"不支援的變更來源：{source}（允許值："
            f"{sorted(ALLOWED_CHANGE_SOURCES)}）"
        )
    # BR5.4：來源需求摘要非空白（空摘要的紀錄對查詢端毫無價值）。
    if requirement_summary is None or not requirement_summary.strip():
        raise HierarchyValidationError("來源需求摘要不得為空白")
    record = DiagramChangeRecord(
        diagram_id=diagram_id,
        source=source,
        # BR5.6：由呼叫端明確傳入「實際造成異動的人」，
        # **不是** session 擁有者。本函式刻意沒有預設值。
        actor_user_id=actor_user_id,
        requirement_summary=requirement_summary.strip(),
        requirement_label=(requirement_label or "").strip(),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def list_diagram_changes(
    db: Session,
    *,
    owner_user_id: Optional[int],
    label: Optional[str] = None,
    system_id: Optional[int] = None,
) -> List[DiagramChangeRecord]:
    """變更紀錄。`owner_user_id` 有值時只含那個人的圖。

    以系統查詢、且呼叫端看得到該專案時，facade 傳 `None`，列出該系統下所有圖的紀錄。
    沒掛系統的圖在以 `system_id` 查詢時仍然查不到。
    """
    query = (
        db.query(DiagramChangeRecord)
        .join(UserDiagram, DiagramChangeRecord.diagram_id == UserDiagram.id)
    )
    if owner_user_id is not None:
        query = query.filter(UserDiagram.user_id == owner_user_id)
    if label is not None:
        query = query.filter(DiagramChangeRecord.requirement_label == label)
    if system_id is not None:
        query = query.filter(UserDiagram.system_id == system_id)
    return query.order_by(DiagramChangeRecord.id).all()


# ---------------------------------------------------------------------------
# 判定支援型查詢（`BR6.4`）—— **不套列範圍**
#
# 只回傳最小欄位：`bool`／`int`／`int`。不回傳 model 物件、不回傳名稱、
# 不回傳任何可列舉的集合，故只能驗證一個**已知**識別碼、不能枚舉未知的。
# ---------------------------------------------------------------------------


def project_exists(db: Session, *, project_id: int) -> bool:
    return (
        db.query(Project.id).filter(Project.id == project_id).first() is not None
    )


def get_project_owner(db: Session, *, project_id: int) -> int:
    row = db.query(Project.owner_user_id).filter(Project.id == project_id).first()
    if row is None:
        raise HierarchyNotFound(PROJECT_NOT_FOUND_DETAIL)
    return int(row[0])


def get_project_of_system(db: Session, *, system_id: int) -> int:
    row = db.query(System.project_id).filter(System.id == system_id).first()
    if row is None:
        raise HierarchyNotFound(SYSTEM_NOT_FOUND_DETAIL)
    return int(row[0])
