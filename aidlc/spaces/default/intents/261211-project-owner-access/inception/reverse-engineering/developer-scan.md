## Developer Code Scan Results

本次為 brownfield、Standard 深度、breadth full 的第一次掃描（NO_STORE）。快照路徑是 `./`。應用程式本體在 repo 根目錄；AI-DLC 安裝與 `aidlc/` 工作區未打開。

### Scan Coverage
- **Analyzed deeply**:
  - ./
  - backend/main.py
  - backend/models.py
  - backend/database.py（啟動 seed 與 schema 補丁的呼叫點）
  - backend/services/rbac.py
  - backend/services/rbac_seed_data.py
  - backend/services/auth.py
  - backend/services/user_router.py（角色目錄與 story 標籤）
  - backend/services/membership_types.py
  - backend/services/membership_service.py
  - backend/services/membership_facade.py
  - backend/services/membership_router.py
  - backend/services/membership_backfill.py
  - backend/services/hierarchy_router.py
  - backend/services/hierarchy_facade.py
  - backend/services/hierarchy_service.py（可見性與擁有者檢查相關區段）
  - backend/services/collab_router.py（架構圖分享）
  - backend/services/brain_gateway.py（契約檔頭與端點）
  - backend/services/brain_ws_contract.py（SharingMode、WorkTarget）
  - backend/services/intent_routing_types.py
  - backend/services/requirement_field_router.py
  - backend/services/memory_router.py
  - backend/cost/estimate_intake_router.py
  - backend/cost/advice_stream_router.py
  - backend/iac/iac_router.py（端點與 story 閘門）
  - backend/mcp_bridge/server.py
  - frontend/src/App.tsx
  - frontend/src/context/AuthContext.tsx
  - frontend/src/components/Sidebar.tsx
  - frontend/src/components/ShareModal.tsx
  - frontend/src/components/brain/EntryEmptyState.tsx
  - frontend/src/components/brain/ConversationView.tsx
  - frontend/src/components/brain/BrainAssistant.tsx
  - frontend/src/pages/ProjectsListPage.tsx
  - frontend/src/pages/SharedProjectsPage.tsx
  - frontend/src/pages/ProjectCreatePage.tsx
  - frontend/src/pages/ProjectDetailPage.tsx
  - frontend/src/pages/MembersListPage.tsx（canManage）
  - frontend/src/pages/RolePermissionsPage.tsx（story 標籤；不含 K1–K4）
  - frontend/src/iac/iacNav.ts
  - frontend/package.json
  - backend/requirements.txt
  - backend/Dockerfile
  - openapi.json（路徑鍵）
  - docker-compose.yml
  - deploy/docker-compose.deploy.yml（服務名單）
  - .github/workflows/ci.yml（job 結構）
  - README.md
- **Skimmed only**:
  - backend/tests/
  - backend/tests_pg/
  - backend/tests_redis/
  - frontend/tests/
  - backend/services/diagram_builder.py
  - backend/cost/（HTTP router 以外的定價與試算核心）
  - backend/iac/（iac_router.py 以外的產製、掃描、session）
  - backend/mcp_bridge/（server.py 以外的工具實作）
  - backend/lenses/
  - backend/prompts/
  - backend/scripts/
  - scripts/
  - frontend/src/components/cost/
  - frontend/src/components/memory/
  - frontend/src/components/iac/
  - frontend/src/pages/WorkspacePage.tsx
  - frontend/src/pages/CostPage.tsx
  - frontend/src/pages/AssessmentPage.tsx
  - frontend/src/pages/MemoryPage.tsx
  - frontend/src/pages/IacPage.tsx
  - frontend/src/pages/AdminPage.tsx
  - .github/workflows/（ci.yml 以外、且名稱不是 aidlc 的 workflow）
  - deploy/（compose 服務名單以外）
  - schema.sql
  - schema_rbac.sql（對照 ORM 註解，未逐行對完整份 DDL）
- **Left out**:
  - .claude/
  - .cursor/
  - .agents/（aidlc 具名規則）
  - .github/workflows/aidlc-sync-*.yml
  - .github/skills/（未打開；依指示不把 AI-DLC 具名 skill 當產品程式）
  - aidlc/
  - frontend/node_modules/
  - backend/.venv/
  - 建置輸出、coverage、IDE 快取（工作樹未把這些當來源打開）

### Packages Found
- backend — application — Python — FastAPI 單體：認證、RBAC、架構、專案階層、成員、成本、IaC、記憶、需求欄位、大腦 WebSocket
- backend/mcp_bridge — application — Python — 獨立行程的 MCP bridge，backend 行程不 import 它
- backend/cost — application — Python — 估價上傳、分享、建議
- backend/iac — application — Python — Terraform 產出、掃描、secret 改寫
- frontend — application — TypeScript / React — 路由、側欄、專案頁、大腦對話
- scripts — tooling — Python — repo／環境契約、TCMS、OpenAPI 無關的輔助腳本
- deploy — configuration — YAML / shell — staging compose、環境渲染
- .github/workflows — CI — YAML — 產品自己的 CI、部署與回歸（aidlc-sync 工作流排除）

### Build System
- **Type**: Python pip（backend/requirements.txt）＋ npm（frontend/package-lock.json）＋ Docker（backend/Dockerfile、frontend/Dockerfile、compose）
- **Config Files**: backend/requirements.txt、backend/Dockerfile、frontend/package.json、frontend/vite.config.ts、frontend/tsconfig*.json、frontend/eslint.config.js、docker-compose.yml、deploy/docker-compose.deploy.yml、deploy/docker-compose.test.yml、.github/workflows/ci.yml
- **Build Dependencies**: frontend 建置讀已提交的 openapi.json／ws-contract.json 產生型別；backend 映像 `pip install -r requirements.txt` 後以 uvicorn 跑 `main:app`；部署 compose 把 frontend nginx 放在對外路徑，backend 不對外開埠

### APIs Discovered
- HTTP — openapi.json — 68 條路徑（含 `GET /`）；WebSocket `/api/brain/ws` 與 `/api/collab/ws/{workspace_id}` 不在這份規格裡
- 權限 — backend/services/rbac.py — story × view／edit／review；執行期以 `role_permissions` 為準
- 專案 — /api/hierarchy、/api/membership、/api/requirements — 見 api-documentation.md
- 大腦 — WebSocket `/api/brain/ws` — 子協定 `cloud360.brain.v1`，關閉碼 4403 表示沒有 K1

### Frameworks & Libraries
- Python 3.12 — backend/Dockerfile 與 CI setup-python — 後端執行環境
- FastAPI 0.111.0、Pydantic 2.13.4 — requirements.txt 精確釘選 — HTTP
- SQLAlchemy、psycopg — requirements.txt 未釘版本；DATABASE_URL 使用 `postgresql+psycopg://` — PostgreSQL
- React 19.2.6、react-router-dom 7.18.2、Vite 8、TypeScript 6 — frontend/package.json — 前端
- Node 22 — ci.yml frontend job — 前端 CI
- langgraph、langchain-* — requirements.txt 未釘版本 — 架構／評核／成本的 LLM 路徑
- mcp 2.3.0 — requirements.txt — 只給 mcp_bridge 行程

### Test Coverage
- **Test Directories**: backend/tests、backend/tests_pg、backend/tests_redis、frontend/tests/e2e
- **Test Frameworks**: unittest（CI `python -m unittest discover`）、hypothesis（requirements.txt，property-based）、Playwright（frontend `test:e2e`，不在讀到的 ci.yml frontend job 步驟裡）
- **Coverage Config**: ci.yml 讀到的 backend／frontend job 沒有 coverage 門檻

### Code Quality Indicators
- **Linting**: frontend `npm run lint`（eslint）在 CI frontend job；backend CI 步驟是 import smoke、OpenAPI dump 漂移與 unittest，未看到 ruff／flake8 步驟
- **CI/CD**: .github/workflows/ci.yml 的 gate、repo-contract、frontend、backend、memory-schema、concurrency、docker-build；另有 deploy.yml
- **Documentation**: README.md 是產品願景；實作註解在 membership、hierarchy、brain 模組很密。權限矩陣的 B／E／F／G／H story 有中文標籤，router 沒有對應的 `require_story_action`

### Technical Debt Signals
- `role_permissions` 有 B1–B3、E1–E3、F1–F3、G1–G3、H1–H3 列與註冊目錄標籤，backend 的 `require_story_action("…")` 沒有這些 story id
- `SharedProjectsPage` 寫明清單來源尚未定義，固定顯示「共享專案的清單尚未提供。」
- `ProjectRole` 封閉列舉只有 `project_admin` 與 `member`；`membership_types.py` 寫明刻意不含 `project_owner`
- `MembersListPage` 註解仍寫自動改選升任沒有 `K3.edit` 過濾；`membership_service.reselect_for_project` 經 `qualified_successors`／`is_qualified_successor` 要求 `K3.edit`
- 多個超過千行的檔：diagram_builder.py 2474、brain_gateway.py 2010、user_router.py 1455、WorkspacePage.tsx 1359、membership_service.py 1274
- requirements.txt 多數套件未釘版本；fastapi、pydantic、openpyxl、checkov、mcp 有釘

## Handoff Summary
- **Intent-relevant finding**: 程式裡沒有名為 viewer 或 project owner 的角色。全域 11 個 canonical role 的專案能力在 `K2`（專案／系統階層）：`Project_Architect`、`Project_Editor`、`Project_Admin`、`Platform_Admin` 是 view+edit；其餘七個角色在 seed 裡是 K2 view-only。可見專案不是「管理員看全部」，而是 `project_members` 成員列，加上「擁有者且該專案零成員列」的聯集（`membership_service._visible_project_ids_select`）。`Platform_Admin` 的 K2.edit 是 True，看得到的仍只是自己的可見集合。專案分享沒有資料表也沒有 API；`/projects/shared` 是空頁。架構圖分享在 `diagram_shares`，估價分享在 `estimate_shares`。大腦入口空狀態只依 `A1/A3 view` 與 `C1 view` 顯示兩張卡片，註解寫其餘六張不渲染。可路由能力只有 `architecture-design`、`well-architected-review`、`cost-finops`。
- **Risks / follow-up**: 不要把 intent 想要的「擁有者看自己建立或被分享的專案、viewer 只看被分享的、系統管理員看全部但不能改」寫成現況。現況的擁有者是 `projects.owner_user_id`，被移出成員列後不再可見。沒有專案改名端點。`K2.edit` 把關的是建立專案／系統、刪除（另要 per-project `project_admin`）、以及把架構圖掛到系統。
