## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-25T19:05:59Z
**Iteration:** 1

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/construction/email-mfa-auth/functional-design/entities.md > AuthChallenge.failed_attempts ／ rules.md > BR3.5 | 功能設計在 `AuthChallenge.failed_attempts`（上限 5）與 BR3.5「前後各 1 步」時窗中，讓 Cloud-360 自行計數並執行 TOTP 驗證行為，但 `components.md` 與 `requirements.md FR9.1` 皆明定 TOTP「由 Supabase 核對」。若 Supabase TOTP API 有自己的失敗計數器或時窗政策，Cloud-360 的 `failed_attempts` 計數可能與 Supabase 內部狀態分歧，實作者無法確定要以哪一方為準，也無法保證「前後各 1 步」時窗在 Supabase 核對路徑上成立。 | 在功能規格「第二因子挑戰」流程補一段說明：Cloud-360 呼叫 Supabase TOTP 核對 API 後，`failed_attempts` 計數由 Cloud-360 在 `AuthChallenge` 層自行維護；時窗「前後各 1 步」由 Supabase TOTP 設定達成（若 Supabase 預設即符合）或由後端包裝層補算；明確指出 Supabase 內部失敗計數器若存在，以哪一個先到上限為準。若此設計與 Supabase 實際 API 能力有衝突，在此閘門前說明。 | New |
| R-02 | Minor | aidlc/spaces/default/intents/261225-email-mfa-auth/construction/email-mfa-auth/functional-design/entities.md > AuthChallenge.purpose > allowed_values | `AuthChallenge.purpose` 允許值包含 `confirm_recovery`，但在 `functional-spec.md` 的所有流程、`rules.md` 的所有規則與 `frontend-components.md` 中均無對應使用場景。此值在追溯中也無對應目標，是孤兒允許值。 | 移除 `confirm_recovery`；若該值是預留給未來用途，加一行內文說明它目前不在本輪使用範圍，以免實作者誤以為存在未記錄的流程。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261225-email-mfa-auth/construction/email-mfa-auth/functional-design/functional-spec.md > 實體關係 > mermaid | ER 圖標示 `User --> EmailLink`，但 `verify_email` 用途的 `EmailLink` 建立時 User 尚不存在（此時主體是 `PendingSignup`）；`entities.md` 中 `EmailLink` 也無 `user_id` 外鍵，關聯是透過正規化信箱字串而非 FK。派生 ER 圖在此處語意不精確，可能讓實作者誤以為 `verify_email` 連結可透過 User FK 查詢。 | 將 ER 圖中 `User --> EmailLink` 改為 `PendingSignup --> EmailLink`（verify_email）與 `User --> EmailLink`（reset_password）兩條邊，或加文字備註說明此關聯透過正規化信箱而非外鍵。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| sensor-traceability | PASS（gaps=0, orphans=0） | 所有 AC 均對應至少一條 BRx.y；無說明的孤兒規則為零 |
| sensor-required-sections (entities.md) | PASS（h2=3） | 必要段落齊全 |
| sensor-required-sections (rules.md) | PASS（h2=2） | 必要段落齊全 |
| sensor-required-sections (functional-spec.md) | PASS（h2=7） | 必要段落齊全 |
| sensor-required-sections (frontend-components.md) | PASS（h2=15） | 必要段落齊全 |
| sensor-upstream-coverage | PASS（unreferenced=0） | 所有上游 consumes 均有對應引用；deliverables 齊全 |

### Summary

所有感測器全部通過，追溯覆蓋完整，業務規則與驗收條件對應一致，整體設計已具備實作所需的基礎。需要人工在閘門確認的主要事項是：TOTP 核對由 Supabase 負責，但 Cloud-360 在 `AuthChallenge` 層自行維護失敗計數與時窗規則，這兩層控制的互動方式在本輪設計中尚未明確說明，建議在批准前確認或補充。
