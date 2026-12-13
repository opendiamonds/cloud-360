## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-11T12:52:58Z
**Iteration:** 1

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | aidlc/spaces/default/intents/261211-project-owner-access/inception/contract-design/contract-summary.md > 契約 1 OpenAPI spec（所有 paths 的 responses） | OpenAPI spec 中所有端點的 responses 只有 HTTP 狀態碼與文字描述，沒有任何 `content` / `schema`。`GET /api/hierarchy/projects` 與 `GET /api/hierarchy/projects/shared` 要回傳專案清單，但文件裡完全沒有定義「專案物件」的欄位。尤其是契約散文裡提到平台管理員的清單「每筆含 owner_user_id」，這個欄位只出現在散文，不在任何 schema。開發者無法從這份契約決定要渲染哪些欄位、要在前端對映什麼型別，或要怎麼寫 contract test。 | 在 OpenAPI spec 裡，為 `GET /api/hierarchy/projects`（200）、`GET /api/hierarchy/projects/shared`（200）、`POST /api/hierarchy/projects/{project_id}/shares`（200/201）各補上 `content.application/json.schema`，至少定義專案物件的必要欄位（包含 `project_id`、名稱欄位、`owner_user_id`（若有））以及分享結果物件。錯誤回應也建議加 `content` 以利客戶端顯示訊息，但不阻擋 READY。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261211-project-owner-access/inception/contract-design/contract-summary.md > 未決定表格（第一列） | 「平台管理員被分享的他人專案，是否同時出現在兩個清單」明確標記為 Blocks `project-access`。`GET /api/hierarchy/projects/shared` 對平台管理員的行為因此不確定：若該專案同時在兩個清單，與 FR3.3「同一專案只出現在其中一個」的精神相衝突；若不出現，則契約散文對平台管理員的「我的專案」描述（全部專案）與共享清單行為沒有完整對應。開發者目前無法實作也無法測試平台管理員查詢共享清單的情境。 | 在契約摘要或需求文件中明確決定：被分享給平台管理員的專案，他的「共享專案」清單是否應包含它。決定後更新契約散文並在 OpenAPI spec 的對應 response description 裡反映（例如「平台管理員的共享專案為分享給本人且非本人建立者，與一般使用者相同」），並清除未決定表格的這一筆。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261211-project-owner-access/inception/contract-design/contract-summary.md > 契約 1 OpenAPI spec（頂層） | OpenAPI spec 沒有 `securitySchemes` 區塊，也沒有 `security` 欄位。認證方式（cookie-based session、JWT 等）僅在散文以「呼叫者必須已登入」帶過，各端點的 401 回應也只有文字說明。外部開發者或測試工具（如 Swagger UI、contract test harness）無法自動化帶入認證標頭。 | 在 OpenAPI spec 加上 `components.securitySchemes` 並宣告現有的認證機制（例如 `cookieAuth`），並在各需要登入的端點加上 `security` 參照。若認證沿用現有設計且團隊已知，可用一行 description 說明來源文件（例如指向現有 `openapi.json`），以保持一致性。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| (無宣告的驗證工具) | N/A | 本 stage 定義未列出可執行的驗證工具；審查依文件內容與交叉比對進行。 |

### Summary

契約散文對業務邏輯（分享規則、刪除行為、平台管理員限制）描述完整，與 requirements.md 的 FR1–FR7 高度對應；但 OpenAPI spec 缺乏所有回應的 body schema，尤其是兩個清單端點的物件結構，讓這份契約在技術上無法作為可實作的規格。另有一個明確標記為 blocking 的未決定問題（平台管理員的共享清單行為），必須解決後才能讓開發者安心實作。
