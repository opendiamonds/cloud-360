<!-- INVARIANT: examples are single-line HTML comments so a fresh template parses to total=0 (MEMORY_EMPTY). Do NOT un-comment or split across lines. t100 guards this. -->
> This file is kept up to date automatically while the stage runs. Add observations at the review step, not by editing here directly.

## Interpretations
<!-- example: 2026-05-29T10:14:32Z — chose REST over GraphQL; the consuming team only needs CRUD, revisit if subscriptions land -->
- 2026-12-25T19:16:00Z — [unit email-mfa-auth] 使用者要求直接採建議方案；基礎設施沿用單一自有主機 Compose，不新增容器，付費方案先問。
- 2026-12-25T19:16:00Z — [unit email-mfa-auth] NFR 設計未寫切換門檻保存位置；本站把它落到 PostgreSQL 設定列，避免重啟後舊完整憑證復活。

## Deviations
<!-- example: 2026-05-29T10:14:32Z — skipped the optional caching layer the stage prose suggested; the dataset is small enough that it adds risk -->
- 2026-12-25T19:16:00Z — [unit email-mfa-auth] 未採用 AWS 託管運算或 CDK；本專案 staging 是自有主機 Compose，production 不在範圍。

## Tradeoffs
<!-- example: 2026-05-29T10:14:32Z — picked TDD over BDD this run; the team is unit-first and the domain is well-understood -->
- 2026-12-25T19:16:00Z — [unit email-mfa-auth] 回滾程式碼時仍保留最早可接受簽發時間，寧可要求重新登入，也不讓切換前完整憑證復活。

## Open questions
<!-- example: 2026-05-29T10:14:32Z — confirm the retention window with compliance before the next stage hardens the schema -->
- 2026-12-25T19:16:00Z — [unit email-mfa-auth] staging 真實寄信若超出免費額度，需先問是否開通付費方案。

