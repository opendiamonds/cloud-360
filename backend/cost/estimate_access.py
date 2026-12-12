"""EstimateSet visibility — owner, share list, or a diagram mounted on a visible project.

Does not import collab_router private helpers.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from models import EstimateSet, EstimateShare


def is_owner(estimate_set: EstimateSet, user_id: int) -> bool:
    return int(estimate_set.owner_user_id) == int(user_id)


def is_shared_with(db: Session, estimate_set_id: int, user_id: int) -> bool:
    row = (
        db.query(EstimateShare)
        .filter(
            EstimateShare.estimate_set_id == estimate_set_id,
            EstimateShare.user_id == user_id,
        )
        .first()
    )
    return row is not None


def _via_shared_project(db: Session, estimate_set: EstimateSet, user_id: int) -> bool:
    """方案掛在看得到的專案底下的架構圖上，就跟專案一起可見。"""
    if estimate_set.diagram_id is None:
        return False
    from models import User, UserDiagram
    from services.hierarchy_facade import mint_principal
    from services.project_access import diagram_visible_via_project

    user = db.query(User).filter(User.id == user_id).first()
    diagram = (
        db.query(UserDiagram)
        .filter(UserDiagram.id == estimate_set.diagram_id)
        .first()
    )
    if user is None or diagram is None:
        return False
    return diagram_visible_via_project(db, mint_principal(user), diagram)


def can_view_set(db: Session, estimate_set: EstimateSet, user_id: int) -> bool:
    if is_owner(estimate_set, user_id):
        return True
    if is_shared_with(db, estimate_set.id, user_id):
        return True
    return _via_shared_project(db, estimate_set, user_id)


def get_visible_set(
    db: Session, set_id: int, user_id: int
) -> EstimateSet | None:
    row = db.query(EstimateSet).filter(EstimateSet.id == set_id).first()
    if row is None:
        return None
    if not can_view_set(db, row, user_id):
        return None
    return row


def list_visible_set_ids(db: Session, user_id: int) -> list[int]:
    owned = (
        db.query(EstimateSet.id)
        .filter(EstimateSet.owner_user_id == user_id)
        .all()
    )
    shared = (
        db.query(EstimateShare.estimate_set_id)
        .filter(EstimateShare.user_id == user_id)
        .all()
    )
    ids = {int(r[0]) for r in owned} | {int(r[0]) for r in shared}
    from models import System, User, UserDiagram
    from services.hierarchy_facade import mint_principal
    from services.project_access import artifact_project_ids

    user = db.query(User).filter(User.id == user_id).first()
    if user is not None:
        project_ids = artifact_project_ids(db, mint_principal(user))
        if project_ids:
            mounted = (
                db.query(EstimateSet.id)
                .join(UserDiagram, EstimateSet.diagram_id == UserDiagram.id)
                .join(System, UserDiagram.system_id == System.id)
                .filter(System.project_id.in_(project_ids))
                .all()
            )
            ids |= {int(row[0]) for row in mounted}
    return sorted(ids)
