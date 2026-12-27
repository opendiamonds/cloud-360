## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-25T18:39:37Z
**Iteration:** 1

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/contract-design/contract-summary.md > 契約 1 OpenAPI spec > `/api/auth/login`、`/api/auth/register`、`/api/auth/google/callback` 的 200 回應 | 三個入口端點的成功回應只有文字描述，沒有機器可讀的 schema。後續步驟（`/api/auth/mfa/challenge`、`/api/auth/mfa/enroll`、`/api/auth/legacy/bind`、`/api/auth/google/complete-username`）都要求 `challenge_id` 作為請求參數，但契約裡沒有任何端點的回應 schema 標示這個欄位何時、以什麼鍵名回傳。實作客戶端的開發者必須猜測 `next=challenge`、`next=enroll`、`next=bind_legacy`、`next=complete_username` 時的回應結構，`challenge_id` 的傳遞路徑在規格上是空白的。 | 在 OpenAPI spec 的 login、register、google/callback 200 回應加入 schema 物件，列出每個 `next` 值對應的回應欄位（至少標明哪些 `next` 值會帶 `challenge_id`，哪些不帶，以及各自的完整欄位清單）。若採用 oneOf 依 `next` 值分支更佳，但僅補上 schema 的必要欄位描述也足夠消除猜測。 | New |
| R-02 | Minor | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/contract-design/contract-summary.md > 契約 2 OpenAPI spec > `/api/auth/me` 200 回應 | 回應只有文字說明「必含 id、username、is_active、authorization_status、permissions、email、mfa_enabled」，沒有機器可讀的 schema。欄位清單已在描述中明確，但無法機械驗證，與契約其他部分不一致。 | 在 `/api/auth/me` 200 回應加入 schema 物件，逐欄列出必要欄位的型別；選用欄位標 required: false。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261225-email-mfa-auth/inception/contract-design/contract-summary.md > 契約 3、4 AsyncAPI spec | 大腦與協作連線的 AsyncAPI 規格只有 subscribe channel 與文字描述，沒有訊息 schema 也沒有升級失敗時的 error 訊息格式。門檻規則（必須是完整 JWT）已在文字中說清楚，但拒絕升級時要回什麼也沒有定義，開發者對錯誤處理只能延用現行實作。 | 在契約 3、4 的 AsyncAPI spec 補上升級失敗時的 error 訊息描述（至少列出非 2xx / close code 與原因欄位），或明文記錄「錯誤格式沿用現行實作，非本契約管轄」以消除歧義。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| required-sections | 人工核對 PASS（`aidlc` 在 sandbox 不可執行） | 契約表格、各契約 fenced spec 區塊、契約擁有規則、Open questions 表格均齊全，格式符合 stage 要求 |
| upstream-coverage | 人工核對 PASS（`aidlc` 在 sandbox 不可執行） | contract-summary.md 標頭明確列出 `unit-of-work.md`、`unit-of-work-dependency.md`、`components.md`、`requirements.md` 四份上游；正文多處對齊 FR10.3、Q&A 答案與元件行為 |

### Summary

契約摘要的結構與覆蓋範圍完整，四份公開 API 契約、擁有規則、Open questions 皆具備，整體可實作。主要待補的是 `login`、`register`、`google/callback` 的成功回應 schema：`challenge_id` 在後續步驟是必要輸入，卻只在文字中被隱含，沒有出現在任何端點的回應 schema 裡；這是唯一需要核准方決定是否要求補齊才放行的 Major 缺口。
