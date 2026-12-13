# 依賴

## 外部依賴

後端宣告在 `backend/requirements.txt`。精確釘選含 `fastapi==0.111.0`、`pydantic==2.13.4`、`openpyxl==3.1.5`、`checkov==3.4.3`、`mcp==2.3.0`。其餘多數未釘。

前端執行依賴：`react`、`react-dom`、`react-router-dom`、`html2canvas`、`jspdf`。開發依賴含 Vite、TypeScript、ESLint、Tailwind 4、Playwright、openapi-typescript。鎖檔 `frontend/package-lock.json`。

部署映像：`pgvector/pgvector:pg18`、`python:3.12-slim`、frontend nginx、cloudflared、ollama、redis。

## 內部依賴（本次聚焦更新）

- `main.py` 掛各 router，並把 `MembershipFacade` 注入大腦閘道。
- `hierarchy_facade` 不 import membership；列專案／共享／可用讀 `project_access`。
- `membership_facade.list_visible_projects` → `my_project_ids`；`list_visible_systems`／`project_visibility` → `can_see_project`／`visible_id_set`。
- `brain_gateway` → `intent_routing`（types／decisions／predicate／port）→ `work_orchestrator`；catalog 經 `HierarchyFacade.list_projects`／`list_systems`。
- 前端：`EntryEmptyState`／`Sidebar` → `AuthContext`；`ObjectPicker` → `objectPickerData` → `projectsApi`（`listUsableProjects`＝mine∪shared）；`ClarifyCandidates` → `brainSession.selectCandidate`。
- REST 型別 `api.d.ts` 由 `openapi.json` 產生；WS 型別由 `ws-contract.json` 產生。
- `mcp_bridge` 依賴 backend HTTP，反向不成立。

沒有在 facade 邊界上把 hierarchy／membership／brain 做成循環 import；分享邏輯集中在 `project_access`。
