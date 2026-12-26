## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-25T19:12:47Z
**Iteration:** 1

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261225-email-mfa-auth/construction/email-mfa-auth/nfr-design/security-design.md > ## 登入門檻 | 設計要求「切換當下記下最早可接受簽發時間」以使所有切換前發出的完整 JWT 失效，但未指明這個時間戳的持久化位置（記憶體、PostgreSQL 或其他）。若只保存在行程記憶體，行程在切換後、JWT 到期前（最多 8 小時）因任何原因重啟，失效門檻即消失，切換前發出的舊憑證可再次通過驗證，與 NFR8.2「切換當下所有舊完整登入憑證失效」的安全保證矛盾。 | 在安全設計中明確指出切換閾值的持久化位置（例如寫入 PostgreSQL 的設定表或 `users` 相關表），並說明行程重啟時的讀取行為，確保失效邊界在重啟後仍有效。 | New |
| R-02 | Minor | aidlc/spaces/default/intents/261225-email-mfa-auth/construction/email-mfa-auth/nfr-design/scalability-design.md > ## 並行 | 設計宣稱「同一枚恢復碼以使用時間寫入保證只成功一次」，但未說明保證原子性的 SQL 機制。若實作者採用「先讀狀態、再更新」的兩步模式，在兩個請求同時提交相同恢復碼的競爭條件下，兩次讀取都可能讀到 `unused`，進而讓同一枚碼被使用兩次，違反 NFR8.9。 | 在擴展設計或邏輯元件中補充說明使用恢復碼時的原子機制，例如：以單一 `UPDATE recovery_codes SET used_at=now() WHERE code_hash=? AND used_at IS NULL` 的受影響列數判斷成功，確保只有一個請求寫入成功。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261225-email-mfa-auth/construction/email-mfa-auth/nfr-design/performance-design.md > ## 預算 | 設計宣稱本機路徑 p95 ≤ 300 毫秒（NFR8.3）及外部路徑 p95 ≤ 3 秒（NFR8.4），但未說明量測方式或驗收條件（例如使用 TestClient 計時、k6 負載測試、或其他工具），也未指出量測時的基礎設施前提（資料庫行數、網路環境）。在沒有量測方案的情況下，這些目標在交付時無法被判定為達成或未達成。 | 在效能設計中補充驗收量測方式，例如說明「以 TestClient 在開發機上計時視為代替量測」或指定負載測試工具與情境，使 p95 目標成為可判定的驗收標準。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| sensor-traceability | PASS：findings_count=0，無 gaps、orphans 或 invalid entries | 所有 NFR 編號均有對應覆蓋，且追溯 JSON 結構完整 |
| sensor-required-sections | PASS：findings_count=0，security-design.md 含 5 個 H2 標題 | 必要段落齊全 |
| sensor-upstream-coverage | PASS：findings_count=0，8 個上游來源均有被引用 | 所有上游輸入均已涵蓋 |

### Summary

三個驗證工具全部通過，NFR 設計在追溯、結構與上游覆蓋上無結構性缺口。主要需要人工確認的一點是：切換 JWT 失效機制（NFR8.2）的持久化位置在設計中未明確，行程重啟後的安全保證存在疑慮，建議在批准前確認或補充說明。另有兩個較小的實作細節缺口（恢復碼競爭條件的原子性說明、p95 目標的量測方式），不阻擋整體設計可行性。
