"""專案擁有者、分享與可見範圍。

可見範圍只看 `projects.owner_user_id` 與 `project_shares`。
`project_members` 不決定誰看得到專案。

專案被分享之後，掛在它的系統上的產物跟著可見：架構圖（以及掛在那些圖上的
評核、成本方案、Terraform 草稿）與系統需求欄位。編輯仍看被分享者自己的角色。
"""

from __future__ import annotations

from typing import List, NamedTuple, Optional

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import (
    Project,
    ProjectAuditEvent,
    ProjectMember,
    ProjectShare,
    System,
    User,
    UserDiagram,
)
from services.hierarchy_facade import Principal
from services.rbac import normalize_role, user_can

PLATFORM_ADMIN = "Platform_Admin"
PROJECT_STORY = "K2"

ACTION_PROJECT_CREATED = "project_created"
ACTION_ADMIN_WRITE_DENIED = "admin_write_denied"
ACTION_SHARE_CREATED = "share_created"
ACTION_SHARE_REVOKED = "share_revoked"
ACTION_PROJECT_DELETED = "project_deleted"


class ProjectAccessRejected(Exception):
    """分享、收回或預覽被拒絕。`detail` 不含專案內容。"""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class ShareUser(NamedTuple):
    id: int
    username: str


class ShareOutcome(NamedTuple):
    share_id: int
    project_id: int
    recipient_user_id: int
    shared_by_user_id: int
    already_shared: bool


class ShareView(NamedTuple):
    share_id: int
    recipient_user_id: int
    username: str


class MemberView(NamedTuple):
    user_id: int
    username: str


class DeletionPreview(NamedTuple):
    project_id: int
    name: str
    systems: List[str]
    members: List[MemberView]
    shares: List[ShareView]


def is_platform_admin(role: Optional[str]) -> bool:
    return normalize_role(role or "") == PLATFORM_ADMIN


def add_audit(
    db: Session,
    *,
    actor_user_id: int,
    action: str,
    project_id: Optional[int],
    target_user_id: Optional[int] = None,
) -> ProjectAuditEvent:
    event = ProjectAuditEvent(
        actor_user_id=actor_user_id,
        action=action,
        project_id=project_id,
        target_user_id=target_user_id,
    )
    db.add(event)
    db.flush()
    return event


def _project(db: Session, project_id: int) -> Optional[Project]:
    return db.query(Project).filter(Project.id == project_id).first()


def _has_share(db: Session, project_id: int, user_id: int) -> bool:
    row = (
        db.query(ProjectShare.id)
        .filter(
            ProjectShare.project_id == project_id,
            ProjectShare.recipient_user_id == user_id,
        )
        .first()
    )
    return row is not None


def _usable_filter(principal: Principal):
    if is_platform_admin(principal.role):
        return None
    shared_ids = select(ProjectShare.project_id).where(
        ProjectShare.recipient_user_id == principal.user_id
    )
    return or_(
        Project.owner_user_id == principal.user_id,
        Project.id.in_(shared_ids),
    )


def can_see_project(db: Session, principal: Principal, project_id: int) -> bool:
    query = db.query(Project.id).filter(Project.id == project_id)
    usable = _usable_filter(principal)
    if usable is not None:
        query = query.filter(usable)
    return query.first() is not None


def visible_id_set(db: Session, principal: Principal) -> frozenset:
    query = db.query(Project.id)
    usable = _usable_filter(principal)
    if usable is not None:
        query = query.filter(usable)
    return frozenset(int(row[0]) for row in query.all())


def _artifact_filter(principal: Principal):
    """產物跟著明確分享走：自己建立的專案，或分享給自己的專案。

    平台管理員「看得到所有專案」只含專案清單，不含別人的需求欄位、架構圖與成本方案。
    """
    shared_ids = select(ProjectShare.project_id).where(
        ProjectShare.recipient_user_id == principal.user_id
    )
    return or_(
        Project.owner_user_id == principal.user_id,
        Project.id.in_(shared_ids),
    )


def artifacts_follow_project(db: Session, principal: Principal, project_id: int) -> bool:
    if not principal.is_approved:
        return False
    return (
        db.query(Project.id)
        .filter(Project.id == project_id)
        .filter(_artifact_filter(principal))
        .first()
        is not None
    )


def artifact_project_ids(db: Session, principal: Principal) -> frozenset:
    if not principal.is_approved:
        return frozenset()
    rows = db.query(Project.id).filter(_artifact_filter(principal)).all()
    return frozenset(int(row[0]) for row in rows)


def diagram_visible_via_project(
    db: Session, principal: Principal, diagram: UserDiagram
) -> bool:
    """圖掛在呼叫者擁有或被分享的專案的系統上。沒掛系統的圖不跟著專案走。"""
    if not principal.is_approved or diagram.system_id is None:
        return False
    project_id = (
        db.query(System.project_id).filter(System.id == diagram.system_id).scalar()
    )
    if project_id is None:
        return False
    return artifacts_follow_project(db, principal, int(project_id))


def diagrams_on_visible_projects(
    db: Session, principal: Principal
) -> List[UserDiagram]:
    """自己的或被分享的專案底下、已掛到系統的架構圖。未掛系統的圖仍只屬擁有者。"""
    if not principal.is_approved:
        return []
    return (
        db.query(UserDiagram)
        .join(System, UserDiagram.system_id == System.id)
        .join(Project, System.project_id == Project.id)
        .filter(_artifact_filter(principal))
        .all()
    )


def list_usable_projects(db: Session, principal: Principal) -> List[Project]:
    """大腦與對話可用的專案：自己建立的，加上分享給自己的。平台管理員是全部。一條 SQL。"""
    query = db.query(Project)
    usable = _usable_filter(principal)
    if usable is not None:
        query = query.filter(usable)
    return query.order_by(Project.id).all()


def my_project_ids(db: Session, principal: Principal) -> List[int]:
    query = db.query(Project.id)
    if not is_platform_admin(principal.role):
        query = query.filter(Project.owner_user_id == principal.user_id)
    rows = query.order_by(Project.id).all()
    return [int(row[0]) for row in rows]


def shared_project_ids(db: Session, principal: Principal) -> List[int]:
    rows = (
        db.query(Project.id)
        .join(ProjectShare, ProjectShare.project_id == Project.id)
        .filter(
            ProjectShare.recipient_user_id == principal.user_id,
            Project.owner_user_id != principal.user_id,
        )
        .order_by(Project.id)
        .all()
    )
    return [int(row[0]) for row in rows]


def caller_may_edit(db: Session, principal: Principal, project_id: int) -> bool:
    if not user_can(db, principal.role, PROJECT_STORY, "edit"):
        return False
    return can_see_project(db, principal, project_id)


def _require_editor(db: Session, principal: Principal, project_id: int) -> Project:
    if not principal.is_approved:
        raise ProjectAccessRejected(403, "權限不足：需要 K2.edit")
    if not user_can(db, principal.role, PROJECT_STORY, "edit"):
        raise ProjectAccessRejected(403, "沒有編輯這個專案的權限")
    project = _project(db, project_id)
    if project is None or not can_see_project(db, principal, project_id):
        raise ProjectAccessRejected(404, "查不到專案")
    return project


def list_share_users(db: Session, principal: Principal) -> List[ShareUser]:
    """可被選來分享的帳號。要有 K2 編輯。不含系統保留帳號。"""
    if not principal.is_approved or not user_can(db, principal.role, PROJECT_STORY, "edit"):
        raise ProjectAccessRejected(403, "沒有編輯專案的權限")
    from services.system_accounts import RESERVED_SYSTEM_USERNAMES

    rows = (
        db.query(User.id, User.username)
        .filter(User.username.notin_(sorted(RESERVED_SYSTEM_USERNAMES)))
        .order_by(User.username.asc(), User.id.asc())
        .all()
    )
    return [ShareUser(id=row.id, username=row.username) for row in rows]


def share_project(
    db: Session,
    principal: Principal,
    *,
    project_id: int,
    recipient_user_id: int,
) -> ShareOutcome:
    project = _require_editor(db, principal, project_id)
    if recipient_user_id == principal.user_id:
        raise ProjectAccessRejected(400, "不能分享給自己")
    if recipient_user_id == project.owner_user_id:
        raise ProjectAccessRejected(400, "不能分享給這個專案的建立者")
    recipient = db.query(User.id).filter(User.id == recipient_user_id).first()
    if recipient is None:
        raise ProjectAccessRejected(400, "帳號不存在")
    existing = (
        db.query(ProjectShare)
        .filter(
            ProjectShare.project_id == project_id,
            ProjectShare.recipient_user_id == recipient_user_id,
        )
        .first()
    )
    if existing is not None:
        return ShareOutcome(
            share_id=existing.id,
            project_id=existing.project_id,
            recipient_user_id=existing.recipient_user_id,
            shared_by_user_id=existing.shared_by_user_id,
            already_shared=True,
        )
    share = ProjectShare(
        project_id=project_id,
        recipient_user_id=recipient_user_id,
        shared_by_user_id=principal.user_id,
    )
    try:
        db.add(share)
        db.flush()
        add_audit(
            db,
            actor_user_id=principal.user_id,
            action=ACTION_SHARE_CREATED,
            project_id=project_id,
            target_user_id=recipient_user_id,
        )
        db.commit()
        db.refresh(share)
    except IntegrityError:
        db.rollback()
        existing = (
            db.query(ProjectShare)
            .filter(
                ProjectShare.project_id == project_id,
                ProjectShare.recipient_user_id == recipient_user_id,
            )
            .first()
        )
        if existing is None:
            raise
        return ShareOutcome(
            share_id=existing.id,
            project_id=existing.project_id,
            recipient_user_id=existing.recipient_user_id,
            shared_by_user_id=existing.shared_by_user_id,
            already_shared=True,
        )
    return ShareOutcome(
        share_id=share.id,
        project_id=share.project_id,
        recipient_user_id=share.recipient_user_id,
        shared_by_user_id=share.shared_by_user_id,
        already_shared=False,
    )


def revoke_share(
    db: Session,
    principal: Principal,
    *,
    project_id: int,
    recipient_user_id: int,
) -> None:
    _require_editor(db, principal, project_id)
    share = (
        db.query(ProjectShare)
        .filter(
            ProjectShare.project_id == project_id,
            ProjectShare.recipient_user_id == recipient_user_id,
        )
        .first()
    )
    if share is None:
        raise ProjectAccessRejected(404, "沒有這筆分享")
    db.delete(share)
    add_audit(
        db,
        actor_user_id=principal.user_id,
        action=ACTION_SHARE_REVOKED,
        project_id=project_id,
        target_user_id=recipient_user_id,
    )
    db.commit()


def list_shares(db: Session, principal: Principal, *, project_id: int) -> List[ShareView]:
    _require_editor(db, principal, project_id)
    rows = (
        db.query(ProjectShare, User.username)
        .join(User, User.id == ProjectShare.recipient_user_id)
        .filter(ProjectShare.project_id == project_id)
        .order_by(ProjectShare.id)
        .all()
    )
    return [
        ShareView(share_id=share.id, recipient_user_id=share.recipient_user_id, username=username)
        for share, username in rows
    ]


def deletion_preview(
    db: Session, principal: Principal, *, project_id: int
) -> DeletionPreview:
    if not principal.is_approved or not user_can(db, principal.role, PROJECT_STORY, "view"):
        raise ProjectAccessRejected(403, "權限不足：需要 K2.view")
    project = _project(db, project_id)
    if project is None:
        raise ProjectAccessRejected(404, "查不到專案")
    is_owner = project.owner_user_id == principal.user_id
    if not is_platform_admin(principal.role) and not is_owner:
        if not can_see_project(db, principal, project_id):
            raise ProjectAccessRejected(404, "查不到專案")
        raise ProjectAccessRejected(403, "不是建立者，也不是平台管理員")
    systems = [
        name
        for (name,) in db.query(System.name)
        .filter(System.project_id == project_id)
        .order_by(System.id)
        .all()
    ]
    members = [
        MemberView(user_id=user_id, username=username)
        for user_id, username in db.query(ProjectMember.user_id, User.username)
        .join(User, User.id == ProjectMember.user_id)
        .filter(ProjectMember.project_id == project_id)
        .order_by(ProjectMember.id)
        .all()
    ]
    shares = [
        ShareView(
            share_id=share_id,
            recipient_user_id=recipient_user_id,
            username=username,
        )
        for share_id, recipient_user_id, username in db.query(
            ProjectShare.id, ProjectShare.recipient_user_id, User.username
        )
        .join(User, User.id == ProjectShare.recipient_user_id)
        .filter(ProjectShare.project_id == project_id)
        .order_by(ProjectShare.id)
        .all()
    ]
    return DeletionPreview(
        project_id=project.id,
        name=project.name,
        systems=systems,
        members=members,
        shares=shares,
    )
