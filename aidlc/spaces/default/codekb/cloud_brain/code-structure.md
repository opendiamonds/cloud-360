# 程式結構

## 套件組織

repo 根目錄的應用程式目錄：

| 路徑 | 內容 |
|---|---|
| backend/ | `main.py`、`models.py`、`database.py`、`services/`、`cost/`、`iac/`、`mcp_bridge/`、`lenses/`、`prompts/`、`scripts/`、`tests/` |
| frontend/src/ | `pages/`、`components/`、`brain/`、`projects/`、`membership/`、`memory/`、`cost/`、`iac/`、`context/` |
| frontend/tests/e2e/ | Playwright |
| scripts/ | 契約驗證、TCMS、同步輔助 |
| deploy/ | staging／測試 compose、`render-env.sh`、cloudflared |
| .github/workflows/ | 產品 CI 與部署 |

`backend/services/` 以一個功能一個 router／facade／service 並排。階層與成員刻意分成兩個 facade；可見／分享另外集中在 `project_access.py`。

## 檔案分類（本次聚焦）

| 類別 | 代表檔 |
|---|---|
| Model/Entity | `models.Project`、`ProjectShare`、`System`、`UserDiagram` |
| Controller/Handler | `hierarchy_router.py`、`brain_gateway.py` |
| Service/UseCase | `project_access.py`、`hierarchy_facade.py`、`intent_routing*.py`、`work_orchestrator*.py`、`membership_facade.py` |
| Utility/Helper | `objectPickerModel.ts`、`objectPickerData.ts`、`projectsApi.ts`、`iacNav.ts` |
| Static/UI | `EntryEmptyState.tsx`、`ObjectPicker*.tsx`、`ClarifyCandidates.tsx`、`Sidebar.tsx`、`SharedProjectsPage.tsx` |

## 程式模式

- FastAPI `Depends` 做全域 story 閘門；專案可見性經注入閉包或 `project_access`。
- 前端權限是 `useAuth().can(storyId, action)`；側欄與 CapabilityRoute 共用同一組 view 旗標。
- 抓取兩層：`projectsApi`／`objectPickerData` 只發請求；state 在元件。
- 意圖路由純函式區（types／decisions／predicate）與閘道 I/O 分離；`ROUTABLE_CAPABILITIES` 為能力 id 唯一清單。
- ObjectPicker 擁有者判定唯一落點 `isOwnedByMe`（畫面可選性，非伺服器授權）。

## 本次意圖相關目錄樹（節選）

```
frontend/src/components/brain/   EntryEmptyState, ObjectPicker*, ClarifyCandidates, …
frontend/src/brain/              objectPickerData/Model, session, protocol
frontend/src/projects/           projectsApi, fanoutQueue, share controls
backend/services/                project_access, intent_routing*, brain_gateway*, work_orchestrator*
```
