# 元件清單

元件名稱就是下面的二級標題。職責只寫程式裡看得到的邊界。端點明細在 api-documentation.md，不在這裡重列。

## 身分與全域權限

`services/auth.py` 發行與驗證 JWT。`services/rbac.py` 讀 `role_permissions`，提供 `user_can`、`require_story_action`、`require_arch_action`。`services/user_router.py` 提供註冊、登入、`/me`、使用者管理與矩陣維護，並持有 11 個角色的顯示名與 story 中文標籤。`RolePermissionsPage` 編輯矩陣，但標籤表沒有 K1–K4。`AuthContext` 把 `/me` 的 permissions 做成 `can`／`canArch`。

依賴：`models.User`、`models.RolePermission`、`passlib`／`bcrypt`、`pyjwt`。

## 專案階層

`hierarchy_router.py`、`hierarchy_facade.py`、`hierarchy_service.py` 管理 `projects`、`systems`、架構圖的 `system_id`，以及 `diagram_change_records`。建立走 `MembershipFacade.create_project_with_owner`，避免兩段交易。可見性不在本模組重寫，由呼叫端注入。

依賴：`models.Project`、`models.System`、`models.UserDiagram`、注入的 membership 可見性與 `project_admin` 檢查、`rbac.user_can` 的 K2。

## 專案成員

`membership_types.py` 定義 `project_admin` 與 `member`。`membership_service.py` 是成員列、可見性 UNION、最後管理者守門、合格接手人與自動改選的唯一實作。`membership_facade.py` 是對外方法與交易邊界。`membership_router.py` 掛在 `/api/membership`。`membership_backfill.py` 在啟動時為零成員專案補上擁有者的 `project_admin` 列。

前端 `MembersListPage` 用伺服器回傳的自身 `role` 加上 `can("K3","edit")` 決定管理控件。`InviteMemberDialog` 與 `ReselectionBanner` 是這條流程的畫面。

依賴：`ProjectMember`、`ReselectionEvent`、`User`、K3、hierarchy 的專案存在檢查。

## 分享面

三條互不相通的路：

- `SharedProjectsPage` 只有空狀態，不讀專案 API。
- `ShareModal` 呼叫 `/api/collab/diagrams/{id}/share`，寫 `diagram_shares`。
- 成本頁的 `EstimateShareModal` 對應 `estimate_shares` 與 `/api/cost/v1/sets/{set_id}/shares`。

大腦的 shared／isolated 是對話段，元件是 `ContextBar` 與 WebSocket 的 `SharingModePayload`，不寫分享表。

## 大腦閘道與對話

`brain_gateway.py` 是唯一的 `/api/brain/ws`。它呼叫 `intent_routing`，能力只有 `architecture-design`、`well-architected-review`、`cost-finops`。`work_orchestrator.py` 把決定交辦成工作項，再經 capability client 回打既有 HTTP。

前端 `BrainConnectionProvider` 在路由內、Routes 外保持一條連線。`EntryPage` 用 `EntryEmptyState` 與 `ConversationView`。其他頁在有 K1 時用 `BrainAssistant`。`ProjectDetailPage` 在有 K1 時掛 `ContextBar`，連線的 page 仍是 `entry`，因為契約沒有專案頁這個 page 值。

依賴：注入的 membership 可見性、`HierarchyFacade` 的對象名稱、Redis session、記憶 prefetch。閘道檔頭寫明它不新增 LLM 呼叫、不直讀表。

## 架構工作區與評核

`agent_router.py`、`design_agent.py`、`diagram_builder.py` 產生 draw.io XML。`collab_router.py` 存圖、聊天與圖的分享。`review_router.py`、`review_agent.py`、`wa_rule_engine.py`、`lens_router.py` 做評核與 custom lens。前端主畫面是 `WorkspacePage` 與 `AssessmentPage`。

依賴：A1 或 A3、`user_diagrams`、`architecture_reviews`、`wa_lenses`、LangGraph／LangChain。

## 成本估算

`backend/cost/` 接收估價檔、計價、寫 `estimate_sets` 與列項，並串建議工作。前端在 `pages/CostPage.tsx` 與 `components/cost/`。閘門是 C1。C2、C3 只有矩陣列。

依賴：openpyxl、boto3、C1、可選的 diagram id。

## IaC 產製

`backend/iac/` 從架構圖產生 Terraform 草稿、跑 Checkov 掃描、改寫 secret。前端三個步驟由 `iacNav.ts` 對到 D1、D2、D3。草稿可存 `iac_saved_drafts`。

依賴：Checkov CLI、D1／D2／D3、架構圖擁有者檢查。

## 記憶

`memory_router.py` 與 `memory_service.py` 讀寫 `memory_records`。可見範圍是擁有者，放寬走 `visibility_scope`。前端 `MemoryPage` 不包 story 路由。清除 SQL 在 `backend/scripts/purge_expired_memory.sql`，CI 有 memory-schema job。

依賴：PostgreSQL pgvector、嵌入埠、已核准帳號。

## 需求欄位

`requirement_field_router.py` 與 facade 讀寫 `system_requirement_fields`。欄位定義在 `requirement_field_definitions.py`，不在資料庫。專案詳情的需求籤要 K4 view，寫入要 K4 edit，而且呼叫者必須是該專案成員。

依賴：K4、`System`、成員身份。

## MCP Bridge

`backend/mcp_bridge/` 由 `python -m mcp_bridge` 起 uvicorn，對 MCP client 暴露工具，再 httpx 呼叫 backend。`mcp==2.3.0`。backend 的 HTTP 行程不 import 這個套件。

依賴：mcp SDK、backend 的 HTTP、compose 的 `mcp` 網路。

## Web 殼層

`App.tsx` 定義路由與 `CapabilityRoute`。`DefaultRedirect` 依序試 K1、A1、A3、C1、D1、D2、D3、J3a、J3b，都沒有則 `/403`。`Sidebar.tsx` 用同一組 view 旗標顯示項目；有 K2 view 時同時顯示「我的專案」與「共享專案」。`RouteGuard` 擋未登入與 story 不足。

依賴：react-router 7、`AuthContext`。

## 部署堆疊

`deploy/docker-compose.deploy.yml` 的服務是 db（pgvector/pgvector:pg18）、backend、redis、ollama、frontend、cloudflared、mcp-bridge。本機 `docker-compose.yml` 只有 db 與 Adminer，埠公開是給開發者連線用。`schema_rbac.sql` 在空資料量第一次啟動時由 Postgres entrypoint 執行。

依賴：Cloudflare tunnel、`deploy/render-env.sh` 產生的 `deploy/.env`。
