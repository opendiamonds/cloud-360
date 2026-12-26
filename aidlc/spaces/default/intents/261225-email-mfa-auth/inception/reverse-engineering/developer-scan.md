## Developer Code Scan Results

本次為 Standard 深度、整庫 full rescan（intent `email-mfa-auth`，commit `7a9da7599a3743e2c21e6f102f7794ddcd5e9242`）。未宣稱對每一個原始檔逐行深讀；身分驗證相關路徑已深讀。

### Scan Coverage
- **Analyzed deeply**:
  - backend/main.py
  - backend/models.py（User、RoleAuthorizationRequest 與 class 清單）
  - backend/database.py（連線、init_db、_ensure_j5_schema、bootstrap admin）
  - backend/requirements.txt
  - backend/.env.example
  - backend/Dockerfile
  - backend/services/auth.py
  - backend/services/user_router.py
  - backend/services/rbac.py（CANONICAL_ROLES 與 seed 開頭）
  - backend/services/activity.py（政策常數）
  - backend/services/brain_gateway.py（檔頭契約）
  - backend/services/collab_router.py（websocket 授權與路由裝飾）
  - backend/services/hierarchy_router.py（檔頭）
  - backend/services/membership_router.py（檔頭）
  - backend/services/memory_router.py（檔頭）
  - backend/services/agent_router.py（檔頭）
  - backend/services/llm_provider.py（檔頭）
  - backend/cost/estimate_intake_router.py（檔頭）
  - backend/iac/iac_router.py（檔頭）
  - backend/mcp_bridge/app.py（檔頭）
  - backend/tests/test_auth.py
  - backend/tests/test_me_endpoint.py
  - frontend/src/App.tsx
  - frontend/src/pages/LoginPage.tsx
  - frontend/src/pages/WaitingApprovalPage.tsx
  - frontend/src/pages/EntryPage.tsx（檔頭）
  - frontend/src/context/AuthContext.tsx
  - frontend/src/components/RouteGuard.tsx
  - frontend/src/components/Sidebar.tsx（權限顯示開頭）
  - frontend/src/nav/featureGroups.ts（檔頭）
  - frontend/src/config/api.ts
  - frontend/package.json
  - frontend/package-lock.json（react／vite／react-router-dom 實際版本）
  - frontend/vite.config.ts
  - schema.sql
  - schema_rbac.sql（檔頭、users DDL、authorization_status 註解、CREATE TABLE 清單）
  - openapi.json（73 條 HTTP path 機械盤點）
  - ws-contract.json（僅開頭 schema）
  - docker-compose.yml
  - deploy/docker-compose.deploy.yml（服務清單與 backend 環境）
  - deploy/.env.example（開頭）
  - .github/workflows/ci.yml（job 清單與關鍵步驟）
  - .github/workflows/deploy.yml（觸發條件）
  - README.md、AGENTS.md、.gitignore
  - scripts/、backend/scripts/、backend/tests_pg/、backend/tests_redis/、frontend/tests/e2e/ 的檔名盤點
- **Skimmed only**:
  - backend/services/（其餘實作：diagram_builder、work_orchestrator、membership_service、session_store、intent_routing*、design_agent、review_* 等僅檔頭或行數）
  - backend/cost/、backend/iac/、backend/mcp_bridge/、backend/lenses/、backend/prompts/
  - backend/tests/（154 支，僅 auth／me 深讀）
  - frontend/src/pages/、frontend/src/components/、frontend/src/brain/（除上列深讀檔）
  - frontend/tests/e2e/
  - scripts/
  - .github/workflows/（除 ci.yml／deploy.yml）
  - .github/actions/
  - DEPLOY.md、LOCAL-DEV.md、TESTING.md、DB-ER-MODEL.md
- **Left out**:
  - .claude/、.cursor/、.agents/、aidlc/（AI-DLC 安裝與工作區）
  - aidlc-docs/（歷史殘檔）
  - node_modules/、frontend/node_modules/、backend/.venv/
  - dist/、frontend/dist/、__pycache__/、.pytest_cache/、backend/.hypothesis/
  - test-results/、frontend/test-results/、playwright-report/
  - frontend/src/types/api.d.ts、frontend/src/types/ws-contract.d.ts（產生檔）
  - backend/.env、deploy/.env（gitignored）
  - backend/cost/.pricing_offer_cache/
  - langgraph_diagram.html、aidlc_output_*.json
  - .github/skills/、.github/aw/（gh-aw 產物；workflows 內 lock.yml 未深讀）

### Packages Found
- backend — 應用服務 — Python — FastAPI 模組化單體
- frontend — Web SPA — TypeScript — React／Vite
- deploy — 部署堆疊 — YAML／shell — compose、render-env、nginx 前置
- scripts — 契約驗證與 TCMS — Python — 開發者執行的檢查腳本
- schema.sql／schema_rbac.sql — 資料庫 — SQL — 可攜 schema

### Build System
- **Type**: pip（backend/requirements.txt）＋ npm（frontend/package.json）
- **Config Files**: backend/requirements.txt、backend/Dockerfile、frontend/package.json、frontend/vite.config.ts、frontend/tsconfig*.json、deploy/docker-compose.deploy.yml、docker-compose.yml
- **Build Dependencies**: frontend 建置讀 committed openapi.json／ws-contract.json 產型別；CI backend job 先 dump_openapi --check 再跑 unittest

### APIs Discovered
- HTTP REST — backend FastAPI，committed 於 openapi.json — 73 條 path（含 GET /）
- WebSocket — /api/brain/ws（brain_gateway；契約 ws-contract.json）與 /api/collab/ws/{workspace_id}（query token）
- MCP streamable HTTP — 獨立行程 mcp-bridge，backend 不 import

### Frameworks & Libraries
- FastAPI — 0.111.0（精確釘選）— HTTP API
- pydantic — 2.13.4（精確釘選）— 請求／回應模型
- SQLAlchemy＋psycopg v3 — 未釘選 — ORM／PostgreSQL
- passlib[bcrypt]、bcrypt、pyjwt — 密碼雜湊與 JWT
- langgraph、langchain-core／anthropic／openai — LLM 編排
- redis、websockets — session 與 WS
- mcp==2.3.0、sse-starlette==3.0.3、mcp-types==2.3.0 — MCP bridge
- hypothesis、checkov==3.4.3、boto3、openpyxl==3.1.5
- React 19.2.6、react-router-dom 7.18.2、Vite 8.2.2、TypeScript ~6.0.2
- Playwright、axe-core — e2e／a11y
- PostgreSQL 18＋pgvector、Redis、Ollama — 部署依賴

### Test Coverage
- **Test Directories**: backend/tests/、backend/tests_pg/、backend/tests_redis/、frontend/tests/e2e/
- **Test Frameworks**: unittest、hypothesis、Playwright、真實 PostgreSQL job、真實列鎖 job
- **Coverage Config**: 未見 coverage 門檻設定；CI 跑 unittest discover 與 Playwright 不在主 CI（ui-regression 為獨立 gh-aw workflow）

### Code Quality Indicators
- **Linting**: frontend eslint.config.js（CI `npm run lint`）；backend 未見獨立 ruff／flake8 job
- **CI/CD**: .github/workflows/ci.yml（gate、repo-contract、frontend、backend、memory-schema、concurrency、docker-build）；deploy.yml 在 PR 合併進 ut 後於自架 runner 部署
- **Documentation**: README、LOCAL-DEV.md、DEPLOY.md、TESTING.md、CLAUDE.md；程式註解密度高

### Technical Debt Signals
- users 表沒有 email 欄；註冊／登入識別字是 username（schema.sql:10、models.py:41、user_router.py LoginRequest／RegisterRequest）
- schema_rbac.sql 的 users DDL 不含 authorization_status，靠後端啟動 _ensure_j5_schema 補欄（schema_rbac.sql:666-672、database.py:339-384）
- user_router.py 1459 行、WorkspacePage 1372 行、AssessmentPage 1934 行、brain_gateway.py 2602 行、diagram_builder.py 2474 行 — 多職責大檔
- 登入頁在 DEV 顯示硬編碼 persona 密碼（LoginPage.tsx:242-284）
- JWT 預設 8 小時、無 refresh、無第二因子（auth.py:33）
- collab WS 仍用 query string 帶 token（collab_router.py:306），與大腦 WS 的子協定帶法不一致
- CI 註解明寫 ut 沒有 required status checks（ci.yml:583-585）

## Handoff Summary
- **Intent-relevant finding**: 現行登入是「帳號＋密碼」單因子，**沒有信箱欄、沒有寄信、沒有 MFA**。
  - 註冊 `POST /api/auth/register`：body 為 `username`、`password`、`requested_role`（user_router.py:143-146、709-768）。username 轉小寫，長度 3–20，只允許 `[a-zA-Z0-9_]`；密碼 6–30。成功即回 `access_token`，`authorization_status=pending`，`role=None`。
  - 登入 `POST /api/auth/login`：body 為 `username`、`password`（user_router.py:138-140、771-798）。查 `User.username`，`verify_password`（bcrypt），停用回 403。成功回 JWT（`sub`＝username，HS256，預設 8 小時，auth.py:47-55）。
  - 使用者表 `users` 欄位：id、username（unique）、password_hash、role、is_active、authorization_status、last_opened_diagram_id、last_activity_at（models.py:37-54）。無 email、無 MFA secret、無 OTP 表。
  - 全庫搜尋 backend／frontend／schema 的業務碼：沒有 SMTP、沒有 email 驗證流程；`email` 命中多為測試 git config 或 diagram_builder 的 SES 服務別名。
  - 前端 `/login` 同一頁切換登入／註冊（LoginPage.tsx），欄位標籤是「帳號」；token 存 sessionStorage（AuthContext.tsx:9-16）；pending 導向 `/waiting-approval`。
  - 後續請求：`Authorization: Bearer` → `get_current_user` → `User.username == payload.sub`（auth.py:58-97）。大腦 WS 以子協定 `bearer.<jwt>` 認證，仍走同一 JWT。
- **Risks / follow-up**:
  - 改成信箱註冊會動 username 唯一鍵、JWT `sub`、所有以 username 顯示／邀請／分享的 API 與 UI。
  - MFA 是登入狀態機的新步驟：現行 login／register 成功即發完整 access token，前端 `login()` 立刻寫 sessionStorage。
  - 既有 J5 待核准、停用帳號、系統保留帳號、bootstrap `admin` 都綁在同一條登入路徑上。
  - schema 變更必須同步 schema_rbac.sql 與 DEPLOY.md（project.md Mandated）；authorization_status 已示範「SQL 與啟動補丁兩處並存」。
  - 寄信屬新外部依賴；repo 內目前沒有郵件設定變數。
  - 登入頁 demo 快速填入與 bcrypt／JWT 測試都假設 username 登入。
