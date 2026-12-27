# 元件清單

元件名稱就是下面的二級標題。職責只寫程式裡看得到的邊界。端點明細在 api-documentation.md。

## 身分與全域權限

`services/auth.py` 以 bcrypt 驗證密碼、簽 HS256 JWT（`sub`＝username，預設 8 小時）、`get_current_user` 從 Bearer 還原 User。`services/rbac.py` 讀 `role_permissions`，提供 `user_can`、`require_story_action`。`services/user_router.py` 提供註冊、登入、`/me`、授權申請、使用者管理與矩陣。`services/activity.py` 節流寫 `last_activity_at`。前端 `LoginPage` 以帳號密碼登入或註冊；`AuthContext` 把 token 放 sessionStorage，並用 `/me` 的 permissions 做 `can`／`canArch`。`WaitingApprovalPage` 服務 pending 帳號。

現況：沒有 email 欄、沒有寄信、沒有 MFA。註冊與登入成功即發完整 access token。

依賴：`models.User`、`models.RoleAuthorizationRequest`、`models.RolePermission`、bcrypt、pyjwt。

## 專案階層

`hierarchy_router.py`、`hierarchy_facade.py`、`hierarchy_service.py` 管理 `projects`、`systems`、圖的 `system_id`、`diagram_change_records` 與 `project_shares`。前端 `ProjectsListPage`、`SharedProjectsPage`、`ProjectCreatePage`、`ProjectDetailPage`。

依賴：`models.Project`、`models.System`、`models.UserDiagram`、`project_access`、K2。

## 專案成員

`membership_types.py`、`membership_service.py`、`membership_facade.py`、`membership_router.py`。成員列、最後管理者守門、改選。前端 `MembersListPage`、`MemberDetailPage`、`InviteMemberDialog`、`ReselectionBanner`。

依賴：`ProjectMember`、`ReselectionEvent`、`User`、K3。

## 分享面

- 專案分享：`project_shares`；`SharedProjectsPage`、`ProjectShareControls`。
- 架構圖：`ShareModal` → `/api/collab/diagrams/{id}/share`。
- 估價：`EstimateShareModal` → `estimate_shares`。
- 大腦 shared／isolated 是對話段，不寫分享表。

分享對象以 `username` 列出與搜尋。

## 大腦閘道與對話

`brain_gateway.py` 是 `/api/brain/ws`。認證用子協定 `bearer.<jwt>`。`intent_routing*` 做分類；`work_orchestrator.py` 交辦。前端 `BrainConnectionProvider`、`EntryPage`、`featureGroups.ts`、小助手元件。

依賴：注入的可見性、`HierarchyFacade`、Redis session、記憶 prefetch、同一套 JWT。

## 架構工作區與評核

`agent_router.py`、`design_agent.py`、`diagram_builder.py`；`collab_router.py`（含 `/ws/{workspace_id}`）；`review_router.py`、`wa_rule_engine.py`、`lens_router.py`。前端 `WorkspacePage`、`AssessmentPage`。閘門 A1／A3。

## 成本估算

`backend/cost/` 與前端 `CostPage`／`components/cost/`。閘門 C1。估價來自使用者上傳表；目錄價走 `pricing_client`。

## IaC 產製

`backend/iac/`；前端 `IacPage` 與 `iacNav.ts`（D1／D2／D3）。草稿可存 `iac_saved_drafts`。掃描呼叫 checkov。

## 記憶

`memory_router.py`／`memory_service.py`；前端 `MemoryPage`。不包 story 路由。可選第二條 DB 連線角色 `cloud360_memory`。

## 需求欄位

`requirement_field_router.py`；K4；專案詳情需求籤。

## MCP Bridge

`backend/mcp_bridge/` 獨立行程；backend 不 import。工具表由 openapi＋allowlist 產生。

## Web 殼層

`App.tsx` 路由與 `CapabilityRoute`。`DefaultRedirect` 在 pending 之後依序試 K1、A1、A3、C1、D1–D3、J3a、J3b。`Sidebar.tsx` 依 view 旗標顯示入口、專案、架構、成本、基礎建設、系統管理、記憶。

## 部署堆疊

`deploy/docker-compose.deploy.yml`：db、backend、redis、ollama、frontend、cloudflared、mcp-bridge。空庫首次啟動跑 `schema_rbac.sql`。`deploy.yml` 在 PR 合併進 `ut` 後於自架 runner 部署。本機 `docker-compose.yml` 只提供 Postgres＋Adminer。

## 契約與品質閘門

`openapi.json`、`ws-contract.json`、`mcp_bridge/generated_tools.json` 為 committed 契約。CI：repo-contract、frontend lint／type／build、backend unittest 與三份 dump --check、memory-schema、concurrency、docker-build。`scripts/validate_repo_contract.py`、`validate_env_contract.py` 為阻擋項。
