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
| .github/workflows/ | 產品 CI 與部署；名稱以 aidlc-sync 開頭的工作流不在本次產品掃描內 |

`backend/services/` 以一個功能一個 router／facade／service 並排，不是依層次再分子套件。階層與成員刻意分成兩個 facade：hierarchy 不 import 成員模組，可見性由 router 注入。

## 檔案分類

| 類別 | 代表檔 |
|---|---|
| Model/Entity | `backend/models.py`：`User`、`RolePermission`、`Project`、`System`、`ProjectMember`、`ReselectionEvent`、`UserDiagram`、`diagram_shares`、`EstimateShare`、`MemoryRecord`、`SystemRequirementField` |
| Controller/Handler | `*_router.py`、`backend/iac/iac_router.py`、`backend/cost/*_router.py`、`brain_gateway.py` 的 WebSocket |
| Service/UseCase | `membership_facade.py`、`hierarchy_facade.py`、`membership_service.py`、`intent_routing.py`、`work_orchestrator.py` |
| Repository/DAO | 沒有獨立 repository 層；service 直接用 SQLAlchemy `Session` |
| Middleware | `services/auth.py` 的 `get_current_user`；`rbac.require_story_action`／`require_arch_action` |
| Configuration | `backend/.env.example`、`deploy/.env.example`、`frontend/.env.example`、compose |
| Test | `backend/tests`、`backend/tests_pg`、`backend/tests_redis`、`frontend/tests/e2e` |
| Migration | `schema_rbac.sql` 為部署用完整腳本；`database.py` 與 `backend/scripts/run_*_migration.py` 補既有庫 |
| Static/Asset | `frontend/public`、`frontend/index.html` |

前端頁面依功能分目錄。專案頁在 `pages/` 與 `components/projects/`，成員對話框在 `components/membership/`，大腦在 `components/brain/` 與 `src/brain/`。

## 程式模式

- FastAPI `Depends` 做全域 story 閘門。專案可見性與 per-project 角色不放在 dependency，而放在 facade，讓「不存在」與「不可見」可以回同一種 404。
- 錯誤型別在各模組的 `*_errors.py`，router 的 `_translate` 轉成 HTTP。成員最後一位 `project_admin` 的守門回 409，本體是 `LastAdminGuardReport`，不是 `{"detail": ...}`。
- 前端權限是 `useAuth().can(storyId, action)`。view 在旗標語意上包含「有 edit 或 review 也算看得到」。A1／A2／A4 在前端也收成 A1。
- 專案列表的系統清單用 `fanoutQueue`，同時最多 4 個請求。缺鍵表示還在載入，失敗不得顯示成 0 個系統。
- 大腦契約訊息走 pydantic 模型，閘道禁止手組 dict。時間與同步 I/O 有測試鎖在指定的型別裡。
