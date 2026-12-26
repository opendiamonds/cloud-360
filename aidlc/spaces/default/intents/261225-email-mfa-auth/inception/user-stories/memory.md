<!-- INVARIANT: examples are single-line HTML comments so a fresh template parses to total=0 (MEMORY_EMPTY). Do NOT un-comment or split across lines. t100 guards this. -->
> This file is kept up to date automatically while the stage runs. Add observations at the review step, not by editing here directly.

## Interpretations
<!-- example: 2026-05-29T10:14:32Z — chose REST over GraphQL; the consuming team only needs CRUD, revisit if subscriptions land -->
- 2026-12-25T18:11:19Z — 本站判定 Execute：登入路徑有多種帳號狀態與可中斷步驟，只有需求條文不夠對到每種人的操作。collaborators 關閉，lead 獨自起草。

## Deviations
<!-- example: 2026-05-29T10:14:32Z — skipped the optional caching layer the stage prose suggested; the dataset is small enough that it adds risk -->

## Tradeoffs
<!-- example: 2026-05-29T10:14:32Z — picked TDD over BDD this run; the team is unit-first and the domain is well-understood -->
- 2026-12-25T18:11:19Z — Standard 深度出 6 題，只問故事寫法；需求分析已定的信箱／MFA／Google／重設／恢復碼／username 顯示不重問。每題收斂為 A／B／C／X 以符合提問上限。
- 2026-12-25T18:20:00Z — 故事依工作流程拆、一個使用者目標一則；非功能測試與設定類 NFR 延後到 nfr-requirements／nfr-design／tcms-test-cases，NFR3 與 NFR8 因可寫成登入驗收而留在故事。

## Open questions
<!-- example: 2026-05-29T10:14:32Z — confirm the retention window with compliance before the next stage hardens the schema -->
- 2026-12-25T18:11:19Z — Q1–Q6 待使用者作答；若人物分法與拆法互相矛盾（例如選依人拆卻選兩種人），收齊後加開追問。
- 2026-12-25T18:20:00Z — Q4＝B 與已核准需求衝突，F1＝A 收斂為重設與恢復碼故事亦 Must Have。Q1＝A 與 Q5＝A 以 F2＝A 收斂：人物仍列管理員，這次不寫管理員新故事。

