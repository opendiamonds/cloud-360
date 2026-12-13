# 元件清單

元件名稱就是下面的二級標題。職責只寫程式裡看得到的邊界。端點明細在 api-documentation.md，不在這裡重列。

## 身分與全域權限

`services/auth.py` 發行與驗證 JWT。`services/rbac.py` 讀 `role_permissions`，提供 `user_can`、`require_story_action`、`require_arch_action`。`services/user_router.py` 提供註冊、登入、`/me`、使用者管理與矩陣維護。`AuthContext` 把 `/me` 的 permissions 做成 `can`／`canArch`。

依賴：`models.User`、`models.RolePermission`、`passlib`／`bcrypt`、`pyjwt`。

## 專案階層

`hierarchy_router.py`、`hierarchy_facade.py`、`hierarchy_service.py` 管理 `projects`、`systems`、架構圖的 `system_id`，以及 `diagram_change_records`。建立走 `MembershipFacade.create_project_with_owner`。列「我的專案」經 `project_access.my_project_ids`；列系統經 `can_see_project`＋`list_systems_unscoped`。大腦目錄用的 `HierarchyFacade.list_projects` 讀 `list_usable_projects`；同 facade 的 `list_systems` 仍 `assert_project_owned_by`。

依賴：`models.Project`、`models.System`、`models.UserDiagram`、`project_access`、`rbac` 的 K2。

## 專案成員

`membership_types.py`、`membership_service.py`、`membership_facade.py`、`membership_router.py`。成員列、最後管理者守門、改選。`project_visibility` 閉包現改讀 `project_access.visible_id_set`（檔頭仍可能提到舊 UNION）。前端 `MembersListPage`、`InviteMemberDialog`、`ReselectionBanner`。

依賴：`ProjectMember`、`ReselectionEvent`、`User`、K3。

## 分享面

三條＋一條專案分享：

- **專案分享（現行）**：`project_shares`；`project_access.share_project`／`revoke_share`／`list_shares`；`SharedProjectsPage` 呼叫 `listSharedProjects` 並列系統；`ProjectShareControls` 在專案頁操作分享。
- `ShareModal` → `/api/collab/diagrams/{id}/share`（`diagram_shares`）。
- 成本 `EstimateShareModal` → `estimate_shares`。
- 大腦 shared／isolated 是對話段（`ContextBar`），不寫分享表。

## 大腦閘道與對話

`brain_gateway.py` 是唯一的 `/api/brain/ws`。呼叫 `intent_routing`；能力只有 `architecture-design`、`well-architected-review`、`cost-finops`。`work_orchestrator.py` 交辦工作項並回打既有 HTTP。

前端：`BrainConnectionProvider`；入口 `EntryEmptyState`（目前六張 agent 範例卡）＋`ConversationView`；`ClarifyCandidates` 處理反問；`ObjectPicker` 經 `listUsableProjects` 載入，但以 `isOwnedByMe` 限制可選。其他頁在有 K1 時用 `BrainAssistant`／`ContextBar`。

依賴：注入的可見性、`HierarchyFacade`、Redis session、記憶 prefetch。

## 架構工作區與評核

`agent_router.py`、`design_agent.py`、`diagram_builder.py`；`collab_router.py`；`review_router.py`、`wa_rule_engine.py`。前端 `WorkspacePage`、`AssessmentPage`。閘門 A1／A3。

## 成本估算

`backend/cost/` 與前端 `CostPage`／`components/cost/`。閘門 C1。

## IaC 產製

`backend/iac/`；前端 `iacNav.ts` 對 D1／D2／D3（側欄「基礎建設」組）。草稿可存 `iac_saved_drafts`。

## 記憶

`memory_router.py`／`memory_service.py`；前端 `MemoryPage`。不包 story 路由。

## 需求欄位

`requirement_field_router.py`；K4；專案詳情需求籤。

## MCP Bridge

`backend/mcp_bridge/` 獨立行程；backend 不 import。

## Web 殼層

`App.tsx` 路由與 `CapabilityRoute`。`DefaultRedirect` 依序試 K1、A1、A3、C1、D1–D3、J3a、J3b。`Sidebar.tsx`：入口、專案管理（我的／共享）、架構、成本、基礎建設、系統管理、我的記憶——皆依 view 旗標。

## 部署堆疊

`deploy/docker-compose.deploy.yml`：db、backend、redis、ollama、frontend、cloudflared、mcp-bridge。`schema_rbac.sql` 空庫首次啟動。
