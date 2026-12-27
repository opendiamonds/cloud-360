<!-- INVARIANT: examples are single-line HTML comments so a fresh template parses to total=0 (MEMORY_EMPTY). Do NOT un-comment or split across lines. t100 guards this. -->
> This file is kept up to date automatically while the stage runs. Add observations at the review step, not by editing here directly.

## Interpretations
<!-- example: 2026-05-29T10:14:32Z — chose REST over GraphQL; the consuming team only needs CRUD, revisit if subscriptions land -->
- 2026-12-25 — Q1–Q5 皆答 A：一個單元、粗粒度、只畫真依賴、接縫沿用現行 HTTP／WS 與 Cloud-360 JWT、同一次部署。

## Deviations
<!-- example: 2026-05-29T10:14:32Z — skipped the optional caching layer the stage prose suggested; the dataset is small enough that it adds risk -->

## Tradeoffs
<!-- example: 2026-05-29T10:14:32Z — picked TDD over BDD this run; the team is unit-first and the domain is well-understood -->
- 2026-12-25 — Standard 深度出 5 題，只問單元邊界、粗細、並行標示、接縫契約、部署模型。產品與領域邊界不重問；不排施工順序。

## Open questions
<!-- example: 2026-05-29T10:14:32Z — confirm the retention window with compliance before the next stage hardens the schema -->
- 2026-12-25 — 問答收齊後無新矛盾，進入計畫確認。一個單元時沒有並行集合。
- 2026-12-25 — 計畫核准後產出 U1 `email-mfa-auth`，種類不標，traceability 目標用 U1。




