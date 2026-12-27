## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-25T19:09:42Z
**Iteration:** 1

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Minor | aidlc/spaces/default/intents/261225-email-mfa-auth/construction/email-mfa-auth/nfr-requirements/security-requirements.md > ## 身分與授權 > NFR8.2 | NFR8.2 要求「切換當下所有舊完整登入憑證失效」，但整份 NFR 文件（含 tech-stack-decisions.md）均未指定使憑證失效的機制（如輪換 JWT_SECRET、新增版本 Claim、或設定截止時間戳記比對）。開發者沒有明確指引，可能直接部署新程式碼而舊憑證繼續有效，使此安全屬性無法落地。 | 在 tech-stack-decisions.md 或 security-requirements.md 補充選定的失效機制，例如：部署時輪換 `JWT_SECRET`、在 JWT payload 加入 `min_iat` 截止時間戳記比對，或其他可測試的作法；機制不需完整實作，但需明確到開發者能直接進行設計。 | New |
| R-02 | Minor | aidlc/spaces/default/intents/261225-email-mfa-auth/construction/email-mfa-auth/nfr-requirements/security-requirements.md > ## 資料保護 > NFR7.3 | NFR7.3 要求恢復碼「不得明文入庫」（保存的是雜湊），tech-stack-decisions.md 也確認「本系統產生與雜湊保存」，但兩份文件均未指定雜湊演算法。恢復碼格式（字元集、長度）依 requirements.md A5 由設計決定；若開發者選用 SHA-256 而未加鹽，則固定格式的短碼面臨彩虹表風險。 | 在 tech-stack-decisions.md 補充恢復碼的雜湊方式與格式（至少指定：演算法需配合足夠隨機的碼本身，或使用帶鹽的慢雜湊如 bcrypt，以及碼的最小熵位元數），讓實作者不需自行判斷安全邊界。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261225-email-mfa-auth/construction/email-mfa-auth/nfr-requirements/security-requirements.md > ## 次數與稽核 > NFR8.5 | NFR8.5 與 rules.md BR10.1 均以「同一來源加正規化識別字」作為速率限制的複合鍵，但「來源」在技術上從未定義（IP 位址？標頭？）。在 NAT 或反向代理後端的共用 IP 環境中，定義不明可能導致實作採用不同假設，影響限速精度或產生誤殺。 | 在 security-requirements.md 的 NFR8.5 或 tech-stack-decisions.md 補充「來源」的技術定義（例如：「`X-Forwarded-For` 最左 IP，若不存在則取 TCP 連線 IP」），以及在反向代理環境（nginx）下如何取得可信的用戶端 IP。 | New |
| R-04 | Minor | aidlc/spaces/default/intents/261225-email-mfa-auth/construction/email-mfa-auth/nfr-requirements/security-requirements.md > ## 身分與授權 > NFR9.1 | NFR9.1 要求「TOTP 使用受信任時鐘，接受前後各 1 步，一步 30 秒」，措辭類似 Cloud-360 自行實作 TOTP 驗證。但 tech-stack-decisions.md 明確說明 TOTP 由外部身分服務（Supabase Auth）承擔；Cloud-360 目前也無 TOTP 套件（technology-stack.md：「沒有 TOTP／WebAuthn 套件」）。開發者可能誤解需自行實作時鐘邏輯，或不知道需驗證 Supabase 預設配置是否符合此時窗要求。 | 在 NFR9.1 補充說明：此要求適用於 Supabase Auth 的 TOTP 配置（預設 ±1 步 30 秒已符合），Cloud-360 無需另行實作時鐘驗證邏輯，但需在驗收條件中確認 Supabase 專案 MFA 設定的時窗值。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| sensor-traceability | PASS：findings_count=0，gaps=[]，orphans=[] | NFR1–NFR11 全部有對應的 NFRx.y 子需求，追溯完整 |
| sensor-required-sections | PASS：h2_count=5，五個區段齊全 | security-requirements.md 結構符合要求 |
| sensor-upstream-coverage | PASS：findings_count=0，unreferenced=[] | 全部上游來源（functional-spec、rules、requirements、contract-summary、technology-stack）均被交付物引用 |

### Summary

NFR 文件整體架構完整、追溯清晰、感應器全部通過，安全邊界設計與功能規格一致，READY 判定成立。審查人建議核准者在閘門前留意四項 Minor 發現（切換失效機制、恢復碼雜湊規格、速率限制來源定義、TOTP 責任歸屬），這些項目不阻擋設計核准，但若在 construction 開始前補充將能減少實作階段的歧義。
