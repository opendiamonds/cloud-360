<!-- INVARIANT: examples are single-line HTML comments so a fresh template parses to total=0 (MEMORY_EMPTY). Do NOT un-comment or split across lines. t100 guards this. -->
> This file is kept up to date automatically while the stage runs. Add observations at the review step, not by editing here directly.

## Interpretations
<!-- example: 2026-05-29T10:14:32Z — chose REST over GraphQL; the consuming team only needs CRUD, revisit if subscriptions land -->
- 2026-12-25T17:35:31Z — collaborators 關閉故 practices-discovery 以 lead-only 起草；訪談只問證據無法建立的 8 題，沿用 team.md 已核可基線。草稿把過期數字依 HEAD 7a9da75 重算，不把 Skip 的 tcms-test-cases 讀成廢止 Mandated。

## Deviations
<!-- example: 2026-05-29T10:14:32Z — skipped the optional caching layer the stage prose suggested; the dataset is small enough that it adds risk -->

## Tradeoffs
<!-- example: 2026-05-29T10:14:32Z — picked TDD over BDD this run; the team is unit-first and the domain is well-understood -->

## Open questions
<!-- example: 2026-05-29T10:14:32Z — confirm the retention window with compliance before the next stage hardens the schema -->
- 2026-12-25T17:35:31Z — 本 intent 是否因信箱／MFA 重開 walking skeleton、認證測試義務、寄信分桶、tcms Skip vs Mandated，均待訪談。lead 另標：ut required checks 未用 gh api 複驗；user_router.py 的 5 處 try 未逐塊分類。
