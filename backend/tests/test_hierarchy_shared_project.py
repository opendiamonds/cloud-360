"""261213-brain-entry-ux FR3：被分享的專案可作為大腦作業對象（allow／deny 雙向）。

允許側：被分享者（非擁有者）可列出系統、解析作業對象、取得名稱。
拒絕側：未被分享者、已收回分享者、平台管理員（沒有全庫範圍，FR3.4）一律「查不到」，
且與真正不存在的 id 回同一句訊息，不洩漏存在性。
"""

import tests.helpers  # noqa: F401  必須最先匯入：處理 psycopg stub 與 sys.path

import unittest

from models import ProjectShare
import services.hierarchy_service as hierarchy_service
from services.hierarchy_facade import (
    PROJECT_NOT_FOUND_DETAIL,
    HierarchyFacade,
    HierarchyNotFound,
    mint_principal,
)
from tests.helpers import ALWAYS_VISIBLE, close_session, make_session, make_user


class SharedProjectTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db = make_session()
        self.owner = make_user(self.db, username="owner", role="Project_Architect")
        self.recipient = make_user(self.db, username="recipient", role="Project_Architect")
        self.stranger = make_user(self.db, username="stranger", role="Project_Architect")
        self.admin = make_user(self.db, username="admin", role="Platform_Admin")
        self.facade = HierarchyFacade(self.db)
        self.p_recipient = mint_principal(self.recipient)
        self.p_stranger = mint_principal(self.stranger)
        self.p_admin = mint_principal(self.admin)
        self.project = hierarchy_service.create_project(self.db, owner_user_id=self.owner.id, name="shared-p")
        self.system = hierarchy_service.create_system(self.db, project_id=self.project.id, name="shared-s")
        self.share = ProjectShare(
            project_id=self.project.id,
            recipient_user_id=self.recipient.id,
            shared_by_user_id=self.owner.id,
        )
        self.db.add(self.share)
        self.db.commit()

    def tearDown(self) -> None:
        close_session(self.db)

    # -- allow ---------------------------------------------------------------

    def test_recipient_can_list_systems_of_shared_project(self):
        """
        @purpose FR3.2：被分享者（非擁有者）展開共享專案時 list_systems 不再被「必須是擁有者」擋下。
        @given owner 建專案與系統，並分享給 recipient；project_visible 恆為真
        @step recipient 呼叫 list_systems | 回傳恰好該系統
        @pass 被分享者看得到系統
        @story US8.1
        """
        systems = self.facade.list_systems(
            self.p_recipient, project_id=self.project.id, project_visible=ALWAYS_VISIBLE
        )
        self.assertEqual([s.id for s in systems], [self.system.id])

    def test_recipient_can_resolve_and_name_shared_target(self):
        """
        @purpose FR3.2：選定共享專案／系統作為作業對象時，resolve 與 describe 都認得它。
        @given 同上
        @step resolve_work_target(project) 與 (system) | 回傳對應 id；系統層推導出所屬專案
        @step describe_work_target(system) | projectName／systemName 為實際名稱
        @pass 作業對象可被解析與命名
        @story US8.1
        """
        by_project = self.facade.resolve_work_target(
            self.p_recipient, project_id=self.project.id, project_visible=ALWAYS_VISIBLE
        )
        self.assertEqual(by_project["projectId"], self.project.id)
        by_system = self.facade.resolve_work_target(
            self.p_recipient, system_id=self.system.id, project_visible=ALWAYS_VISIBLE
        )
        self.assertEqual((by_system["projectId"], by_system["systemId"]), (self.project.id, self.system.id))
        names = self.facade.describe_work_target(
            self.p_recipient,
            system_id=self.system.id,
            project_id=self.project.id,
            project_visible=ALWAYS_VISIBLE,
        )
        self.assertEqual((names["projectName"], names["systemName"]), ("shared-p", "shared-s"))

    # -- deny ----------------------------------------------------------------

    def test_stranger_gets_the_same_not_found_as_a_missing_project(self):
        """
        @purpose FR3.2 的 deny 側：未被分享者查共享專案，與查不存在的專案逐字同一句訊息。
        @given stranger 沒有任何分享
        @step list_systems(共享專案) 與 list_systems(999999) | 都拋 HierarchyNotFound，訊息皆為 PROJECT_NOT_FOUND_DETAIL
        @step resolve_work_target(project／system) | 皆拋 HierarchyNotFound
        @pass 不洩漏存在性
        @story US8.1
        """
        for pid in (self.project.id, 999999):
            with self.assertRaises(HierarchyNotFound) as ctx:
                self.facade.list_systems(self.p_stranger, project_id=pid, project_visible=ALWAYS_VISIBLE)
            self.assertEqual(str(ctx.exception), PROJECT_NOT_FOUND_DETAIL)
        with self.assertRaises(HierarchyNotFound):
            self.facade.resolve_work_target(
                self.p_stranger, project_id=self.project.id, project_visible=ALWAYS_VISIBLE
            )
        with self.assertRaises(HierarchyNotFound):
            self.facade.resolve_work_target(
                self.p_stranger, system_id=self.system.id, project_visible=ALWAYS_VISIBLE
            )
        names = self.facade.describe_work_target(
            self.p_stranger, project_id=self.project.id, project_visible=ALWAYS_VISIBLE
        )
        self.assertEqual(names, {"projectName": None, "systemName": None, "diagramName": None})

    def test_invisible_closure_still_blocks_a_shared_project(self):
        """
        @purpose 可見性閉包仍是第二道門：被分享但 project_visible 判不可見 → 同一句查不到。
        @given recipient 已被分享，但 project_visible 恆為假
        @step list_systems | 拋 HierarchyNotFound
        @pass 兩道門皆須通過
        @story US8.1
        """
        with self.assertRaises(HierarchyNotFound):
            self.facade.list_systems(
                self.p_recipient, project_id=self.project.id, project_visible=lambda _pid: False
            )

    def test_revoked_share_is_denied(self):
        """
        @purpose 收回分享後立即查不到（allow 的反向）。
        @given recipient 先可列出系統，之後刪除分享列
        @step 刪除 ProjectShare 後再 list_systems | 拋 HierarchyNotFound
        @pass 收回即生效
        @story US8.1
        """
        self.facade.list_systems(self.p_recipient, project_id=self.project.id, project_visible=ALWAYS_VISIBLE)
        self.db.delete(self.share)
        self.db.commit()
        with self.assertRaises(HierarchyNotFound):
            self.facade.list_systems(
                self.p_recipient, project_id=self.project.id, project_visible=ALWAYS_VISIBLE
            )

    def test_platform_admin_has_no_catalog_wide_scope_in_the_brain(self):
        """
        @purpose FR3.4：平台管理員在大腦的範圍＝自建 ∪ 被分享，沒有全庫範圍。
        @given admin 未被分享、也不是擁有者
        @step list_systems／resolve_work_target(別人的專案) | 皆拋 HierarchyNotFound
        @pass 管理員不因角色而看到別人未分享的專案
        @story US8.1
        """
        with self.assertRaises(HierarchyNotFound):
            self.facade.list_systems(self.p_admin, project_id=self.project.id, project_visible=ALWAYS_VISIBLE)
        with self.assertRaises(HierarchyNotFound):
            self.facade.resolve_work_target(
                self.p_admin, project_id=self.project.id, project_visible=ALWAYS_VISIBLE
            )

    def test_owner_scope_is_unchanged(self):
        """
        @purpose 回歸：擁有者路徑不受放寬影響。
        @given owner 自己的專案
        @step list_systems | 回傳該系統
        @pass 擁有者仍可列出
        @story US8.1
        """
        owner = mint_principal(self.owner)
        systems = self.facade.list_systems(owner, project_id=self.project.id, project_visible=ALWAYS_VISIBLE)
        self.assertEqual([s.id for s in systems], [self.system.id])


if __name__ == "__main__":
    unittest.main()
