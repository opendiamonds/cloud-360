# Reverse Engineering Timestamp

## Run Record

- Date: 2026-12-11
- Commit: 2ad499aab0e32a034a3d0c034a3b0a3f844556bb

本次是 NO_STORE 的 full scan。深度 Standard。`analyzed.paths` 使用快照路徑 `./`，因為掃描範圍是整個 repo：每個應用套件的職責、HTTP 表面與資料模型都對過入口，角色、成員、分享與大腦對話讀到實作。`shallow.paths` 是只做到目錄與抽樣、沒有逐函式讀完的區域。Left out 的 AI-DLC 安裝、`aidlc/` 工作區、依賴目錄與建置輸出不寫進這個區塊。

## Scope of Analysis

```yaml
scope_version: 1
kind: full
intent: 261211-project-owner-access
fingerprint: aa6f7f25db5357fac33883227488e591d98064e2
analyzed:
  paths:
    - ./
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
shallow:
  paths:
    - backend/tests/
    - backend/tests_pg/
    - backend/tests_redis/
    - frontend/tests/
    - backend/services/diagram_builder.py
    - backend/cost/
    - backend/iac/
    - backend/mcp_bridge/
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
    - .github/workflows/
    - deploy/
    - schema.sql
    - schema_rbac.sql
```
