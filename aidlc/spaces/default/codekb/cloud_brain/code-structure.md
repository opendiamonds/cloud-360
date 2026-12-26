# 程式結構

## 頂層

| 路徑 | 角色 |
|---|---|
| `backend/` | FastAPI 應用、服務、測試、MCP bridge 套件 |
| `frontend/` | Vite＋React SPA 與 Playwright e2e |
| `deploy/` | staging compose、render-env、nginx 前置、initdb |
| `scripts/` | repo／環境契約、成本邊界、TCMS、aidlc-sync |
| `schema.sql` | 精簡核心 DDL 參考 |
| `schema_rbac.sql` | 完整 schema＋RBAC seed，空庫初始化 |
| `openapi.json` | HTTP 契約真實來源（由後端 dump） |
| `ws-contract.json` | 大腦 WS 契約 |
| `.github/workflows/` | CI、deploy、gh-aw |

`aidlc/`、`.claude/` 是方法論工作區，不屬應用執行路徑。

## Backend 分類

**進入點／組裝**：`main.py`、`env_bootstrap.py`、`database.py`、`models.py`

**Controller／Handler**（HTTP）：
- `services/user_router.py` — 登入、註冊、使用者、授權申請、權限矩陣
- `services/agent_router.py`、`review_router.py`、`lens_router.py` — `/api/architecture`
- `services/collab_router.py` — 圖、聊天、分享、collab WS
- `services/hierarchy_router.py`、`membership_router.py`、`memory_router.py`、`requirement_field_router.py`
- `cost/estimate_intake_router.py`、`cost/advice_stream_router.py`
- `iac/iac_router.py`
- `services/brain_gateway.py` — `/api/brain/ws`

**Service／UseCase**：`auth.py`、`rbac.py`、`activity.py`、各 `*_facade.py`／`*_service.py`、`design_agent.py`、`diagram_builder.py`、`work_orchestrator.py`、`intent_routing*.py`、`session_store.py`、`llm_provider.py`、`cost/*`、`iac/*`

**Middleware／授權**：FastAPI `HTTPBearer`（`auth.security_bearer`）；story 閘 `require_story_action`；部分 router 把授權放 facade 而不掛 dependency。

**Model**：`models.py` 的 ORM class（User 至 MemoryAuditEvent）

**Migration／schema 補丁**：`database._ensure_*`、`backend/scripts/run_hierarchy_migration.py`、`run_meta_schema_migration.py`

**Test**：`backend/tests/`（SQLite 為主）、`tests_pg/`、`tests_redis/`

**獨立行程**：`backend/mcp_bridge/`（`python -m mcp_bridge`）

## Frontend 分類

**殼層**：`main.tsx`、`App.tsx`、`Layout.tsx`、`Sidebar.tsx`、`RouteGuard.tsx`

**身分**：`pages/LoginPage.tsx`、`WaitingApprovalPage.tsx`、`context/AuthContext.tsx`、`auth-context.ts`

**頁面**：Entry、Workspace、Assessment、Cost、Iac、Memory、Projects*、Members*、Admin、RolePermissions、AuthorizationRequests、Forbidden

**功能模組**：`components/brain/`、`brain/`、`projects/`、`cost/`、`components/cost/`、`iac/`、`memory/`、`membership/`、`nav/featureGroups.ts`

**契約型別（產生）**：`types/api.d.ts`、`types/ws-contract.d.ts`

## 程式模式

- 後端以套件＋router 分功能，授權有的在 dependency、有的在 facade。
- 前端以路由＋CapabilityRoute 分頁；權限地圖來自 `/api/auth/me`。
- 啟動時 `create_all` 加上一串 `_ensure_*`，不是 Alembic。
- 契約檔 committed，CI 比對漂移。

## 與本 intent 直接相關的檔案

登入／註冊狀態機只經過：`LoginPage` → `user_router.register|login` → `auth.create_access_token` → `AuthContext.login` → `GET /me`。沒有郵件模組、沒有 OTP 模組、沒有 MFA 中介層。
