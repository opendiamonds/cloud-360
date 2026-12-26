<!-- INVARIANT: examples are single-line HTML comments so a fresh template parses to total=0 (MEMORY_EMPTY). Do NOT un-comment or split across lines. t100 guards this. -->
> This file is kept up to date automatically while the stage runs. Add observations at the review step, not by editing here directly.

## Interpretations
<!-- example: 2026-05-29T10:14:32Z — chose REST over GraphQL; the consuming team only needs CRUD, revisit if subscriptions land -->
- 2026-12-25T17:25:39Z — collaborators 關閉，developer 同時完成掃描與九份綜合；身分驗證路徑深讀，其餘標 skimmed。


## Deviations
<!-- example: 2026-05-29T10:14:32Z — skipped the optional caching layer the stage prose suggested; the dataset is small enough that it adds risk -->
- 2026-12-25T17:25:39Z — 使用者選 Full rescan，但 Standard 深度未逐檔深讀全庫，Scope 誠實記 kind: partial 且 analyzed.paths 不含 ./；因此相對上一份 store 出現 NARROWER。


## Tradeoffs
<!-- example: 2026-05-29T10:14:32Z — picked TDD over BDD this run; the team is unit-first and the domain is well-understood -->
- 2026-12-25T17:25:39Z — 深讀優先放在登入／註冊／JWT／users schema，而不是把大腦入口路徑再掃一遍；本 intent 的缺口在信箱與 MFA，不在入口 UX。


## Open questions
<!-- example: 2026-05-29T10:14:32Z — confirm the retention window with compliance before the next stage hardens the schema -->
- 2026-12-25T17:25:39Z — 既有帳號以 username 為唯一鍵與 JWT sub；改信箱註冊時既有使用者如何對應、MFA 用 TOTP 還是信箱 OTP，需在 requirements 定案。

