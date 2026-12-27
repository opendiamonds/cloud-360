# Reverse Engineering Timestamp

## Run Record

- Date: 2026-12-26
- Commit: 7a9da7599a3743e2c21e6f102f7794ddcd5e9242

本次是 intent `email-mfa-auth` 的 Standard 深度 full rescan。九份候選由本輪重建。實際深讀集中在身分、殼層、契約、schema 與 CI／部署進入點；其餘模組標為 skimmed。因此 `kind: partial`，`analyzed.paths` 不含 `./`。

## Scope of Analysis

```yaml
scope_version: 1
kind: partial
intent: email-mfa-auth
fingerprint: 6d3dcd3ca73f0abae038d979970c110a49331d50
analyzed:
  paths:
    - backend/main.py
    - backend/models.py
    - backend/database.py
    - backend/requirements.txt
    - backend/.env.example
    - backend/Dockerfile
    - backend/services/auth.py
    - backend/services/user_router.py
    - backend/services/rbac.py
    - backend/services/activity.py
    - backend/services/brain_gateway.py
    - backend/services/collab_router.py
    - backend/services/hierarchy_router.py
    - backend/services/membership_router.py
    - backend/services/memory_router.py
    - backend/services/agent_router.py
    - backend/services/llm_provider.py
    - backend/cost/estimate_intake_router.py
    - backend/iac/iac_router.py
    - backend/mcp_bridge/app.py
    - backend/tests/test_auth.py
    - backend/tests/test_me_endpoint.py
    - frontend/src/App.tsx
    - frontend/src/pages/LoginPage.tsx
    - frontend/src/pages/WaitingApprovalPage.tsx
    - frontend/src/pages/EntryPage.tsx
    - frontend/src/context/AuthContext.tsx
    - frontend/src/components/RouteGuard.tsx
    - frontend/src/components/Sidebar.tsx
    - frontend/src/nav/featureGroups.ts
    - frontend/src/config/api.ts
    - frontend/package.json
    - frontend/package-lock.json
    - frontend/vite.config.ts
    - schema.sql
    - schema_rbac.sql
    - openapi.json
    - ws-contract.json
    - docker-compose.yml
    - deploy/docker-compose.deploy.yml
    - deploy/.env.example
    - .github/workflows/ci.yml
    - .github/workflows/deploy.yml
    - README.md
    - AGENTS.md
    - .gitignore
  components:
    - 身分與全域權限
    - 專案階層
    - 專案成員
    - 分享面
    - 大腦閘道與對話
    - 架構工作區與評核
    - 成本估算
    - IaC 產製
    - 記憶
    - 需求欄位
    - MCP Bridge
    - Web 殼層
    - 部署堆疊
    - 契約與品質閘門
shallow:
  paths:
    - backend/services/
    - backend/cost/
    - backend/iac/
    - backend/mcp_bridge/
    - backend/lenses/
    - backend/prompts/
    - backend/scripts/
    - backend/tests/
    - backend/tests_pg/
    - backend/tests_redis/
    - frontend/src/
    - frontend/tests/
    - scripts/
    - .github/workflows/
    - .github/actions/
    - DEPLOY.md
    - LOCAL-DEV.md
    - TESTING.md
    - DB-ER-MODEL.md
```
