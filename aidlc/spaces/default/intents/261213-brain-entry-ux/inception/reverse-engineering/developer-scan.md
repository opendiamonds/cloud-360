## Developer Code Scan Results

### Scan Coverage
- **Analyzed deeply**:
  - `frontend/src/components/brain/EntryEmptyState.tsx`
  - `frontend/src/components/brain/ObjectPicker.tsx`
  - `frontend/src/components/brain/ObjectPickerGroup.tsx`
  - `frontend/src/components/brain/ClarifyCandidates.tsx`
  - `frontend/src/components/Sidebar.tsx`
  - `frontend/src/App.tsx`
  - `frontend/src/brain/objectPickerData.ts`
  - `frontend/src/brain/objectPickerModel.ts`
  - `frontend/src/projects/projectsApi.ts`
  - `frontend/src/pages/SharedProjectsPage.tsx`
  - `frontend/src/iac/iacNav.ts`（側欄 IaC 頂層對照）
  - `backend/services/intent_routing_types.py`
  - `backend/services/intent_routing_decisions.py`
  - `backend/services/work_orchestrator_rules.py`
  - `backend/services/project_access.py`
  - `backend/services/hierarchy_facade.py`（`list_projects`／`list_shared_projects`／`list_systems`）
  - `backend/services/membership_facade.py`（`list_visible_projects`／`list_visible_systems`／`project_visibility`）
  - `backend/services/hierarchy_router.py`（`/projects`、`/projects/shared`、shares、systems）
  - `backend/services/brain_gateway.py`（clarify／catalog 路徑）
- **Skimmed only**:
  - `frontend/src/components/brain/` 其餘元件（`BrainAssistant`、`ContextBar`、`BrainSession` 等）
  - `frontend/src/brain/` 其餘模組（連線、協議、transcript）
  - `frontend/src/projects/` 其餘（`fanoutQueue`、`ProjectShareControls`、`objectCreateAction`）
  - `frontend/src/pages/ProjectDetailPage.tsx`（擁有者／共享返回路徑）
  - `backend/services/intent_routing.py`、`intent_routing_port.py`、`intent_routing_predicate.py`、`intent_routing_config.py`、`intent_routing_context.py`
  - `backend/services/brain_gateway_rules.py`
  - `backend/services/work_orchestrator.py`
  - `backend/services/hierarchy_service.py`（`assert_project_owned_by`）
  - `backend/services/membership_service.py`（舊成員可見性 UNION，與 `project_access` 對照）
- **Left out**:
  - `.claude/`、`.cursor/`、`aidlc/`（除讀既有 CodeKB 供合併）
  - `node_modules/`、`.venv/`、`dist/`、`build/`、`coverage/`、`__pycache__/`
  - 快照路徑集以外的後端／前端套件

### Packages Found
- `frontend` — Web SPA — TypeScript／React — 入口大腦 UI、側欄、對象選單、專案頁
- `backend` — API／WS — Python／FastAPI — 意圖路由、閘道、專案分享與可見性、工作編排

### Build System
- **Type**: Vite（前端）＋ pip／Dockerfile（後端）
- **Config Files**: `frontend/package.json`、`frontend/vite.config.*`、`backend/requirements.txt`、`backend/Dockerfile`
- **Build Dependencies**: 前端依賴後端 OpenAPI／WS 契約產生型別；後端單行程掛 HTTP 與 `/api/brain/ws`

### APIs Discovered
- REST — `hierarchy_router` — 專案／共享／shares／systems（本次聚焦）
- WebSocket — `brain_gateway` — clarify、work_target、work_items、token／done
- 內部 — `intent_routing` Decisions API → `ROUTABLE_CAPABILITIES` 三能力；`work_orchestrator` 回打既有 HTTP

### Frameworks & Libraries
- React 19 — SPA UI
- react-router-dom 7 — `App.tsx` 路由與 `CapabilityRoute`
- FastAPI — REST／WebSocket
- SQLAlchemy — `project_access`／hierarchy／membership 讀寫

### Test Coverage
- **Test Directories**: `backend/tests`（含 `test_project_access_http.py`、`test_intent_routing_decisions.py`）、`frontend/tests/e2e`
- **Test Frameworks**: unittest、hypothesis（路由）、Playwright（e2e）
- **Coverage Config**: CI 無覆蓋率門檻（與既有 CodeKB 一致）

### Code Quality Indicators
- **Linting**: 前端 ESLint（含 U16 ObjectPicker 檔案集合禁令）
- **CI/CD**: `ci.yml`、`ui-regression`、`deploy.yml`
- **Documentation**: 模組檔頭契約註解清楚；既有 CodeKB 對分享／入口空狀態已過期

### Technical Debt Signals
- 入口空狀態仍硬編碼 agent 範例卡，與側欄頂層功能組不同步
- `ROUTABLE_CAPABILITIES` 僅三個；IaC（D1–D3）等側欄能力無法交辦，也無「導向功能頁」按鈕路徑
- ObjectPicker 資料層已合併共享專案，但 UI 以 `isOwnedByMe` 鎖死選取；大腦 catalog 的 `list_systems` 仍 `assert_project_owned_by`
- CodeKB「分享尚未實作／SharedProjectsPage 空頁」敘述已與現況矛盾

## Handoff Summary
- **Intent-relevant finding**:
  1. **空狀態 vs 側欄**：`EntryEmptyState` 的 `AGENT_PROMPTS` 是六張 agent 範例句（架構設計／檢視／成本／Terraform／掃描／Secret），依 `can`／`canArch` 過濾；側欄頂層功能組是「架構」「成本」「基礎建設」（`IAC_GROUP_LABEL`）與「入口」，並排除「專案管理」「系統管理／使用者管理」。兩者資料來源與粒度不同——修 intent-1 需改空狀態為側欄同層功能組，而非繼續堆 agent 卡。
  2. **選功能後的路由**：後端 `ROUTABLE_CAPABILITIES`＝`architecture-design`、`well-architected-review`、`cost-finops`；clarify `kind=intent` 候選 label 來自 `clarify_label`／`CAPABILITY_NAMES`。IaC 與需上傳的能力不在封閉集合；`ClarifyCandidates` 只有選候選／回絕，沒有導向功能頁的 button／link。修 intent-2 需擴充路由或另開「導頁」回應，並讓選頂層功能後再問其下 agent／服務。
  3. **對象選單與共享**：`listUsableProjects`＝`listProjects`∪`listSharedProjects`；`objectPickerData.fetchProjects` 已用它。但 `ObjectPicker` 以 `isOwnedByMe` 設 `selectable`／`canCreateSystem`，共享專案／系統列顯示 `NOT_OWNED_TARGET_NOTE`（「大腦目前只能以你建立的專案為作業對象」）且點選無效。後端 `project_access` 已以 owner＋`project_shares` 定義可見／可用；HTTP systems 經 `can_see_project` 可讀共享。大腦 `_build_catalog` 的 `list_systems` 仍要求擁有者——共享專案進目錄後展開系統會失敗。修 intent-3 需打通 UI 可選性與 catalog／`resolve_work_target` 對共享的一致性。
- **Risks / follow-up**: 可見性已從「成員 UNION」遷到 `project_access`（owner＋share），但部分檔頭／舊 `membership_service._visible_project_ids_select` 與 router docstring 仍描述成員可見性——實作與註解並存，改動前勿假設單一來源。`Platform_Admin` 專案清單看全部，產物過濾另有 `_artifact_filter`。既有 CodeKB 分享／空狀態段落必須在 staging 合併中更正，否則下游設計會依過期事實。
