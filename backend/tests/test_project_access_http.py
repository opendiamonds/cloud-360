"""專案清單、分享、收回與刪除的狀態碼和回應形狀。"""

import tests.helpers  # noqa: F401

import unittest

from starlette.testclient import TestClient

from database import get_db
from main import app
from models import (
    ArchitectureReview,
    EstimateSet,
    IacSavedDraft,
    Project,
    ProjectAuditEvent,
    ProjectMember,
    ProjectShare,
    System,
    UserDiagram,
)
from services.auth import get_current_user
from services.hierarchy_facade import mint_principal
from services.membership_facade import MembershipFacade
import services.hierarchy_service as hierarchy_service
from tests.helpers import close_session, make_diagram, make_session, make_user

PROJECT_FIELDS = {"id", "name", "owner_user_id", "is_default", "created_at"}


class ProjectAccessHttpTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db = make_session()
        app.dependency_overrides[get_db] = lambda: self.db
        self.owner = make_user(self.db, username="owner", role="Project_Owner")
        self.editor = make_user(self.db, username="editor", role="Project_Editor")
        self.stranger = make_user(self.db, username="stranger", role="Project_Editor")
        self.admin = make_user(self.db, username="admin", role="Platform_Admin")
        self.project = MembershipFacade(self.db).create_project_with_owner(
            mint_principal(self.owner), name="我的專案"
        )

    def tearDown(self) -> None:
        hierarchy_service.delete_project.before_commit = None
        app.dependency_overrides.clear()
        close_session(self.db)

    def client_as(self, user) -> TestClient:
        app.dependency_overrides[get_current_user] = lambda: user
        return TestClient(app)

    def ids(self, user, path: str) -> list:
        response = self.client_as(user).get(path)
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        for row in body:
            self.assertEqual(set(row), PROJECT_FIELDS)
        return [row["id"] for row in body]

    def test_unauthenticated_requests_are_rejected(self):
        app.dependency_overrides.pop(get_current_user, None)
        client = TestClient(app)
        paths = [
            ("GET", "/api/hierarchy/projects"),
            ("GET", "/api/hierarchy/projects/shared"),
            ("GET", "/api/hierarchy/projects/share-users"),
            ("POST", f"/api/hierarchy/projects/{self.project.id}/shares"),
            ("DELETE", f"/api/hierarchy/projects/{self.project.id}/shares/{self.editor.id}"),
            ("DELETE", f"/api/hierarchy/projects/{self.project.id}"),
        ]
        for method, path in paths:
            response = client.request(method, path, json={"recipient_user_id": self.editor.id})
            self.assertEqual(response.status_code, 401, f"{method} {path} {response.text}")
            self.assertNotIn("name", response.json())

    def test_share_user_list_is_everyone_with_edit_and_hidden_without_it(self):
        viewer = make_user(self.db, username="viewer", role="Developer")
        allowed = self.client_as(self.owner).get("/api/hierarchy/projects/share-users")
        self.assertEqual(allowed.status_code, 200, allowed.text)
        self.assertEqual(
            [(row["username"], row["id"]) for row in allowed.json()],
            sorted(
                [
                    ("admin", self.admin.id),
                    ("editor", self.editor.id),
                    ("owner", self.owner.id),
                    ("stranger", self.stranger.id),
                    ("viewer", viewer.id),
                ]
            ),
        )
        denied = self.client_as(viewer).get("/api/hierarchy/projects/share-users")
        self.assertEqual(denied.status_code, 403, denied.text)
        self.assertEqual(denied.json()["detail"], "沒有編輯專案的權限")

    def test_own_and_shared_lists_do_not_overlap_for_a_non_admin(self):
        other = MembershipFacade(self.db).create_project_with_owner(
            mint_principal(self.editor), name="編輯者的專案"
        )
        shared = self.client_as(self.owner).post(
            f"/api/hierarchy/projects/{self.project.id}/shares",
            json={"recipient_user_id": self.editor.id},
        )
        self.assertEqual(shared.status_code, 201, shared.text)
        back = self.client_as(self.editor).post(
            f"/api/hierarchy/projects/{other.id}/shares",
            json={"recipient_user_id": self.owner.id},
        )
        self.assertEqual(back.status_code, 201, back.text)
        self.assertEqual(self.ids(self.owner, "/api/hierarchy/projects"), [self.project.id])
        self.assertEqual(self.ids(self.owner, "/api/hierarchy/projects/shared"), [other.id])
        self.assertEqual(
            self.ids(self.editor, "/api/hierarchy/projects"),
            [other.id],
        )
        self.assertEqual(
            self.ids(self.editor, "/api/hierarchy/projects/shared"),
            [self.project.id],
        )

    def test_platform_admin_sees_every_project_and_also_shares_not_created_by_them(self):
        second = MembershipFacade(self.db).create_project_with_owner(
            mint_principal(self.editor), name="第二個"
        )
        shared = self.client_as(self.editor).post(
            f"/api/hierarchy/projects/{second.id}/shares",
            json={"recipient_user_id": self.admin.id},
        )
        self.assertEqual(shared.status_code, 201, shared.text)
        mine = self.client_as(self.admin).get("/api/hierarchy/projects")
        self.assertEqual(mine.status_code, 200, mine.text)
        self.assertEqual(
            [row["id"] for row in mine.json()],
            sorted(row["id"] for row in mine.json()),
        )
        self.assertEqual(
            {row["id"] for row in mine.json()},
            {self.project.id, second.id},
        )
        self.assertTrue(all("owner_user_id" in row for row in mine.json()))
        shared_ids = self.ids(self.admin, "/api/hierarchy/projects/shared")
        self.assertEqual(shared_ids, [second.id])
        self.assertIn(second.id, [row["id"] for row in mine.json()])

    def test_missing_view_is_forbidden_and_invisible_project_has_no_content(self):
        blocked = make_user(self.db, username="blocked", role="Not_A_Canonical_Role")
        listing = self.client_as(blocked).get("/api/hierarchy/projects")
        shared = self.client_as(blocked).get("/api/hierarchy/projects/shared")
        self.assertEqual(listing.status_code, 403, listing.text)
        self.assertEqual(shared.status_code, 403, shared.text)
        self.assertNotEqual(listing.json(), [])
        direct = self.client_as(self.stranger).get(
            f"/api/hierarchy/projects/{self.project.id}/systems"
        )
        self.assertEqual(direct.status_code, 404, direct.text)
        self.assertEqual(set(direct.json()), {"detail"})
        self.assertNotIn(self.project.name, direct.text)

    def test_share_is_created_once_and_rejects_self_unknown_and_admin(self):
        created = self.client_as(self.owner).post(
            f"/api/hierarchy/projects/{self.project.id}/shares",
            json={"recipient_user_id": self.editor.id},
        )
        again = self.client_as(self.owner).post(
            f"/api/hierarchy/projects/{self.project.id}/shares",
            json={"recipient_user_id": self.editor.id},
        )
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(again.status_code, 200, again.text)
        self.assertTrue(again.json()["already_shared"])
        self.assertEqual(
            self.db.query(ProjectShare)
            .filter(ProjectShare.project_id == self.project.id)
            .count(),
            1,
        )
        self.assertEqual(
            self.db.query(ProjectAuditEvent)
            .filter(ProjectAuditEvent.action == "share_created")
            .count(),
            1,
        )
        self_share = self.client_as(self.owner).post(
            f"/api/hierarchy/projects/{self.project.id}/shares",
            json={"recipient_user_id": self.owner.id},
        )
        unknown = self.client_as(self.owner).post(
            f"/api/hierarchy/projects/{self.project.id}/shares",
            json={"recipient_user_id": 999999},
        )
        self.assertEqual(self_share.status_code, 400, self_share.text)
        self.assertEqual(unknown.status_code, 400, unknown.text)
        admin_share = self.client_as(self.admin).post(
            f"/api/hierarchy/projects/{self.project.id}/shares",
            json={"recipient_user_id": self.editor.id},
        )
        self.assertEqual(admin_share.status_code, 403, admin_share.text)
        self.assertNotIn("password", created.text)
        self.assertNotIn("credential", created.text)

    def test_revoke_takes_effect_on_the_next_request(self):
        self.client_as(self.owner).post(
            f"/api/hierarchy/projects/{self.project.id}/shares",
            json={"recipient_user_id": self.editor.id},
        )
        revoked = self.client_as(self.owner).delete(
            f"/api/hierarchy/projects/{self.project.id}/shares/{self.editor.id}"
        )
        self.assertEqual(revoked.status_code, 204, revoked.text)
        self.assertEqual(self.ids(self.editor, "/api/hierarchy/projects/shared"), [])
        hidden = self.client_as(self.editor).get(
            f"/api/hierarchy/projects/{self.project.id}/systems"
        )
        self.assertEqual(hidden.status_code, 404, hidden.text)
        self.assertEqual(
            self.db.query(ProjectAuditEvent)
            .filter(ProjectAuditEvent.action == "share_revoked")
            .count(),
            1,
        )

    def test_delete_removes_children_unmounts_diagrams_and_second_delete_is_gone(self):
        system = System(project_id=self.project.id, name="系統", is_default=False)
        self.db.add(system)
        self.db.commit()
        self.db.refresh(system)
        diagram = make_diagram(self.db, owner=self.editor, title="留下的圖")
        diagram.system_id = system.id
        self.db.commit()
        system_id = system.id
        diagram_id = diagram.id
        denied = self.client_as(self.stranger).delete(
            f"/api/hierarchy/projects/{self.project.id}"
        )
        self.assertEqual(denied.status_code, 404, denied.text)
        self.assertEqual(set(denied.json()), {"detail"})
        self.client_as(self.owner).post(
            f"/api/hierarchy/projects/{self.project.id}/shares",
            json={"recipient_user_id": self.editor.id},
        )
        forbidden = self.client_as(self.editor).delete(
            f"/api/hierarchy/projects/{self.project.id}"
        )
        self.assertEqual(forbidden.status_code, 403, forbidden.text)
        self.assertNotIn("name", forbidden.json())
        deleted = self.client_as(self.owner).delete(
            f"/api/hierarchy/projects/{self.project.id}"
        )
        self.assertEqual(deleted.status_code, 204, deleted.text)
        self.db.expire_all()
        self.assertIsNone(self.db.get(Project, self.project.id))
        self.assertIsNone(self.db.get(System, system_id))
        self.assertEqual(
            self.db.query(ProjectMember)
            .filter(ProjectMember.project_id == self.project.id)
            .count(),
            0,
        )
        self.assertEqual(
            self.db.query(ProjectShare)
            .filter(ProjectShare.project_id == self.project.id)
            .count(),
            0,
        )
        kept = self.db.get(UserDiagram, diagram_id)
        self.assertIsNotNone(kept)
        self.assertIsNone(kept.system_id)
        self.assertEqual(kept.user_id, self.editor.id)
        again = self.client_as(self.owner).delete(
            f"/api/hierarchy/projects/{self.project.id}"
        )
        self.assertEqual(again.status_code, 404, again.text)

    def test_failed_delete_rolls_back_and_leaves_every_row(self):
        system = System(project_id=self.project.id, name="還在", is_default=False)
        self.db.add(system)
        self.db.commit()

        def fail(_db):
            raise RuntimeError("刪除中斷")

        hierarchy_service.delete_project.before_commit = fail
        response = self.client_as(self.owner).delete(
            f"/api/hierarchy/projects/{self.project.id}"
        )
        self.assertEqual(response.status_code, 500, response.text)
        self.assertEqual(response.json()["detail"], "刪除沒有完成")
        self.assertNotIn("name", response.json())
        self.db.expire_all()
        self.assertIsNotNone(self.db.get(Project, self.project.id))
        self.assertEqual(
            self.db.query(System).filter(System.project_id == self.project.id).count(),
            1,
        )
        self.assertEqual(
            self.db.query(ProjectAuditEvent)
            .filter(ProjectAuditEvent.action == "project_deleted")
            .count(),
            0,
        )

    def test_sharing_a_project_shares_the_artifacts_under_it(self):
        system = System(project_id=self.project.id, name="結帳", is_default=False)
        self.db.add(system)
        self.db.commit()
        mounted = make_diagram(self.db, owner=self.owner, title="結帳架構")
        mounted.system_id = system.id
        loose = make_diagram(self.db, owner=self.owner, title="還沒掛上")
        self.db.add(mounted)
        review = ArchitectureReview(
            diagram_id=mounted.id,
            created_by=self.owner.id,
            provider="aws",
            status="complete",
            findings_json="[]",
            archived=False,
        )
        estimate = EstimateSet(
            owner_user_id=self.owner.id,
            diagram_id=mounted.id,
            is_saved=True,
        )
        draft = IacSavedDraft(
            user_id=self.owner.id,
            diagram_id=mounted.id,
            draft_id="draft-1",
            files_json='[{"path":"main.tf","content":"resource \\"aws_s3_bucket\\" \\"b\\" {}"}]',
        )
        self.db.add_all([review, estimate, draft])
        self.db.commit()

        before = self.client_as(self.editor).get(f"/api/collab/diagrams/{mounted.id}")
        self.assertEqual(before.status_code, 403, before.text)
        fields_before = self.client_as(self.editor).get(
            f"/api/requirements/systems/{system.id}/fields"
        )
        self.assertEqual(fields_before.status_code, 404, fields_before.text)

        shared = self.client_as(self.owner).post(
            f"/api/hierarchy/projects/{self.project.id}/shares",
            json={"recipient_user_id": self.editor.id},
        )
        self.assertEqual(shared.status_code, 201, shared.text)

        listed = self.client_as(self.editor).get("/api/collab/diagrams")
        self.assertEqual(listed.status_code, 200, listed.text)
        rows = {row["id"]: row for row in listed.json()}
        self.assertIn(mounted.id, rows)
        self.assertEqual(rows[mounted.id]["system_id"], system.id)
        self.assertFalse(rows[mounted.id]["is_owner"])
        self.assertNotIn(loose.id, rows)

        opened = self.client_as(self.editor).get(f"/api/collab/diagrams/{mounted.id}")
        self.assertEqual(opened.status_code, 200, opened.text)
        self.assertEqual(opened.json()["title"], "結帳架構")
        self.assertIn("xml_data", opened.json())

        reviews = self.client_as(self.editor).get(
            "/api/architecture/reviews", params={"diagram_id": mounted.id}
        )
        self.assertEqual(reviews.status_code, 200, reviews.text)
        self.assertEqual([row["id"] for row in reviews.json()], [review.id])

        fields = self.client_as(self.editor).get(
            f"/api/requirements/systems/{system.id}/fields"
        )
        self.assertEqual(fields.status_code, 200, fields.text)
        self.assertEqual(fields.json()["system_id"], system.id)

        from cost.estimate_access import can_view_set

        self.assertTrue(can_view_set(self.db, estimate, self.editor.id))
        self.assertFalse(can_view_set(self.db, estimate, self.stranger.id))

        session = self.client_as(self.editor).get(
            "/api/iac/session", params={"diagram_id": mounted.id}
        )
        self.assertEqual(session.status_code, 200, session.text)
        self.assertIn("main.tf", session.text)

        hidden = self.client_as(self.stranger).get(f"/api/collab/diagrams/{mounted.id}")
        self.assertEqual(hidden.status_code, 403, hidden.text)

        revoked = self.client_as(self.owner).delete(
            f"/api/hierarchy/projects/{self.project.id}/shares/{self.editor.id}"
        )
        self.assertEqual(revoked.status_code, 204, revoked.text)
        gone = self.client_as(self.editor).get(f"/api/collab/diagrams/{mounted.id}")
        self.assertEqual(gone.status_code, 403, gone.text)
