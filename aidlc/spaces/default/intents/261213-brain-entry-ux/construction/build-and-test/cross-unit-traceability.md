# Cross-Unit Traceability — 261213-brain-entry-ux

零 Unit bugfix：對應 stage-level code-generation 追溯。

## FR → 測試

| FR | 主要測試 |
|---|---|
| FR1 入口大功能 | `brain-entry-ux.spec.ts`；`entry-page`／`project-access`；`NavDriftTest` |
| FR2 子服務交辦／導頁 | `brain-entry-ux.spec.ts`；`GatewayRecommendTest`（capability 交辦） |
| FR3 共享專案對象 | `test_hierarchy_shared_project`；`object-picker.spec.ts` |
| FR4 自行輸入推薦 | `test_brain_entry_recommend`（純函式＋PBT＋閘道 recommend） |

## 產物對照

詳見 `construction/code-generation/traceability.json`；本階段執行證據見 `test-results.md`。

## 建置產物

- 應用程式碼：workspace `frontend/`、`backend/`（非 record 目錄）
- 本階段文件：本目錄七份 md
