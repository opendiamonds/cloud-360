"""專案擁有者與平台管理員的允許與拒絕。"""

import tests.helpers  # noqa: F401

import unittest

from starlette.testclient import TestClient

from database import get_db
from main import app
from models import Project, ProjectAuditEvent, ProjectMember, RolePermission
from services.auth import get_current_user
from services.hierarchy_facade import mint_principal
from services.membership_facade import MembershipFacade
from services.rbac import user_can
from services.rbac_seed_data import DEFAULT_ROLE_PERMISSIONS
from tests.helpers import close_session, make_session, make_user

EDIT_ROLES = ("Project_Architect", "Project_Editor", "Project_Admin")
VIEW_ONLY_ROLES = (
    "Developer",
    "FinOps_Analyst",
    "SRE",
    "Ops_Lead",
    "Platform_Engineer",
    "Security_Reviewer",
    "Platform_Owner",
)


def _flags(role: str, story_id: str):
    for row_role, sid, view, edit, review in DEFAULT_ROLE_PERMISSIONS:
        if row_role == role and sid == story_id:
            return (view, edit, review)
    raise AssertionError(f"缺少 {role} {story_id}")


class ProjectAccessRoleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db = make_session()
        app.dependency_overrides[get_db] = lambda: self.db

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        close_session(self.db)

    def test_project_owner_can_edit_projects_and_nothing_else(self):
        self.assertEqual(_flags("Project_Owner", "K2"), (True, True, False))
        others = [
            (sid, flags)
            for role, sid, *flags in (
                (r, s, v, e, rv)
                for r, s, v, e, rv in DEFAULT_ROLE_PERMISSIONS
                if r == "Project_Owner" and s != "K2"
            )
        ]
        self.assertEqual(len(others), 31)
        self.assertTrue(all(flags == [False, False, False] for _, flags in others))
        self.assertTrue(user_can(self.db, "Project_Owner", "K2", "edit"))
        self.assertFalse(user_can(self.db, "Project_Owner", "K3", "view"))

    def test_editor_roles_may_still_create_and_edit(self):
        for role in EDIT_ROLES:
            self.assertEqual(_flags(role, "K2")[1], True, role)
            self.assertTrue(user_can(self.db, role, "K2", "edit"), role)

    def test_view_only_roles_may_view_and_may_not_edit(self):
        for role in VIEW_ONLY_ROLES:
            view, edit, _review = _flags(role, "K2")
            self.assertTrue(view, role)
            self.assertFalse(edit, role)
            self.assertTrue(user_can(self.db, role, "K2", "view"), role)
            self.assertFalse(user_can(self.db, role, "K2", "edit"), role)

    def test_platform_admin_may_view_every_project_story_and_may_not_edit(self):
        self.assertEqual(_flags("Platform_Admin", "K2"), (True, False, False))
        self.assertTrue(user_can(self.db, "Platform_Admin", "K2", "view"))
        self.assertFalse(user_can(self.db, "Platform_Admin", "K2", "edit"))

    def test_platform_admin_create_is_denied_and_audited(self):
        admin = make_user(self.db, username="admin", role="Platform_Admin")
        app.dependency_overrides[get_current_user] = lambda: admin
        response = TestClient(app).post("/api/hierarchy/projects", json={"name": "不准建"})
        self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(self.db.query(Project).count(), 0)
        events = self.db.query(ProjectAuditEvent).all()
        self.assertEqual([event.action for event in events], ["admin_write_denied"])
        self.assertEqual(events[0].actor_user_id, admin.id)
        self.assertIsNone(events[0].project_id)

    def test_platform_admin_can_create_when_matrix_grants_edit(self):
        row = (
            self.db.query(RolePermission)
            .filter(
                RolePermission.role == "Platform_Admin",
                RolePermission.story_id == "K2",
            )
            .one()
        )
        row.can_edit = True
        self.db.commit()
        admin = make_user(self.db, username="admin", role="Platform_Admin")
        app.dependency_overrides[get_current_user] = lambda: admin
        response = TestClient(app).post("/api/hierarchy/projects", json={"name": "管理員建立"})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(self.db.query(Project).count(), 1)
        actions = [event.action for event in self.db.query(ProjectAuditEvent).all()]
        self.assertIn("project_created", actions)
        self.assertNotIn("admin_write_denied", actions)

    def test_project_owner_create_writes_owner_and_admin_membership(self):
        owner = make_user(self.db, username="owner", role="Project_Owner")
        project = MembershipFacade(self.db).create_project_with_owner(
            mint_principal(owner), name="擁有的專案"
        )
        self.assertEqual(project.owner_user_id, owner.id)
        member = (
            self.db.query(ProjectMember)
            .filter(ProjectMember.project_id == project.id, ProjectMember.user_id == owner.id)
            .one()
        )
        self.assertEqual(member.role, "project_admin")
        created = (
            self.db.query(ProjectAuditEvent)
            .filter(ProjectAuditEvent.action == "project_created")
            .one()
        )
        self.assertEqual(created.project_id, project.id)
        self.assertEqual(created.actor_user_id, owner.id)

    def test_developer_cannot_create_and_owner_duplicate_name_keeps_one_project(self):
        developer = make_user(self.db, username="dev", role="Developer")
        app.dependency_overrides[get_current_user] = lambda: developer
        denied = TestClient(app).post("/api/hierarchy/projects", json={"name": "開發者"})
        self.assertEqual(denied.status_code, 403, denied.text)
        self.assertEqual(self.db.query(Project).count(), 0)

        owner = make_user(self.db, username="owner", role="Project_Owner")
        app.dependency_overrides[get_current_user] = lambda: owner
        client = TestClient(app)
        first = client.post("/api/hierarchy/projects", json={"name": "同一個"})
        second = client.post("/api/hierarchy/projects", json={"name": "同一個"})
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(second.status_code, 409, second.text)
        self.assertEqual(self.db.query(Project).filter(Project.name == "同一個").count(), 1)
