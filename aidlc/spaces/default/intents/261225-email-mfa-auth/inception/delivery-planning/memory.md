<!-- INVARIANT: examples are single-line HTML comments so a fresh template parses to total=0 (MEMORY_EMPTY). Do NOT un-comment or split across lines. t100 guards this. -->
> This file is kept up to date automatically while the stage runs. Add observations at the review step, not by editing here directly.

## Interpretations
<!-- example: 2026-05-29T10:14:32Z — chose REST over GraphQL; the consuming team only needs CRUD, revisit if subscriptions land -->
- 2026-12-25T18:48:10Z — Q1–Q6 皆 A。只有一個單元，所以一個 Bolt 包住 email-mfa-auth；walking skeleton 維持關閉。外部依賴沒備妥時用測試替身，真實寄信與 Google 留到手動與 staging。費用方案須先問使用者。

## Deviations
<!-- example: 2026-05-29T10:14:32Z — skipped the optional caching layer the stage prose suggested; the dataset is small enough that it adds risk -->

## Tradeoffs
<!-- example: 2026-05-29T10:14:32Z — picked TDD over BDD this run; the team is unit-first and the domain is well-understood -->
- 2026-12-25 — Standard 深度出 6 題，只問先證明什麼、正式分數、Bolt 大小、平行、外部依賴、最擔心什麼。產品、單元與契約不重問。walking skeleton 維持關閉。
- 2026-12-25T18:48:10Z — 不把前後端拆成兩個 Bolt。單拆會讓合入後仍走不完登入；本專案先前也要求可單獨上線的故事把契約與畫面放同一 Bolt。

## Open questions
<!-- example: 2026-05-29T10:14:32Z — confirm the retention window with compliance before the next stage hardens the schema -->
- 2026-12-25T18:48:10Z — Q5、Q6 使用者皆選 A。後續若出現會影響資安、登入體驗或費用的方案，仍先問使用者。

