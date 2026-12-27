<!-- INVARIANT: examples are single-line HTML comments so a fresh template parses to total=0 (MEMORY_EMPTY). Do NOT un-comment or split across lines. t100 guards this. -->
> This file is kept up to date automatically while the stage runs. Add observations at the review step, not by editing here directly.

## Interpretations
<!-- example: 2026-05-29T10:14:32Z — chose REST over GraphQL; the consuming team only needs CRUD, revisit if subscriptions land -->
- 2026-12-25 — Q1–Q4 答 A：寫瀏覽器契約、維持現行 HTTP／WS、單元擁有、舊路徑改回下一步。Q5–Q6 待答。
- 2026-12-25 — Q5＝A、Q6＝B：失敗維持模糊與不自動重試；`/me` 另回傳 email 與 mfa_enabled，仍保留 username。
- 2026-12-25 — 路徑名稱由本站釘成契約，因為領域設計不點名公開方法。

## Deviations
<!-- example: 2026-05-29T10:14:32Z — skipped the optional caching layer the stage prose suggested; the dataset is small enough that it adds risk -->

## Tradeoffs
<!-- example: 2026-05-29T10:14:32Z — picked TDD over BDD this run; the team is unit-first and the domain is well-understood -->
- 2026-12-25 — Standard 深度出 6 題，只問對外契約範圍、機制、擁有者、舊路徑怎麼改、失敗行為、`/me` 是否加欄。產品與單元邊界不重問。

## Open questions
<!-- example: 2026-05-29T10:14:32Z — confirm the retention window with compliance before the next stage hardens the schema -->
- 2026-12-25 — 挑戰秒數與 TOTP 時窗留給功能設計。Google 申請角色仍是已接受缺口。



