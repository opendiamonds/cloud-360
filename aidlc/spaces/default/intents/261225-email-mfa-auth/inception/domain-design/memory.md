<!-- INVARIANT: examples are single-line HTML comments so a fresh template parses to total=0 (MEMORY_EMPTY). Do NOT un-comment or split across lines. t100 guards this. -->
> This file is kept up to date automatically while the stage runs. Add observations at the review step, not by editing here directly.

## Interpretations
<!-- example: 2026-05-29T10:14:32Z — chose REST over GraphQL; the consuming team only needs CRUD, revisit if subscriptions land -->
- 2026-12-25 — Q1–Q6 皆答 A：身分維持一塊、完成第二因子後仍簽 Cloud-360 JWT、恢復碼由 Cloud-360 自管、瀏覽器不直連 Supabase、信箱與外部識別記在 users、後端保存短效挑戰狀態。
- 2026-12-25 — F1＝A：未綁定舊帳號仍用本系統雜湊核對密碼；綁定完成或新註冊後改由 Supabase 核對。
- 2026-12-25 — 模糊點：OQ3 密碼核對歸屬仍未定，已加開 F1，產出元件前先收這題。
- 2026-12-25 — Q2＝A 解讀為 JWT 仍用現行格式，sub 維持 username。OQ4（/me 是否另回傳信箱）留給契約設計。

## Deviations
<!-- example: 2026-05-29T10:14:32Z — skipped the optional caching layer the stage prose suggested; the dataset is small enough that it adds risk -->

## Tradeoffs
<!-- example: 2026-05-29T10:14:32Z — picked TDD over BDD this run; the team is unit-first and the domain is well-understood -->
- 2026-12-25T18:23:34Z — Standard 深度出 6 題，只問元件邊界、通行證、恢復碼歸屬、瀏覽器是否直連 Supabase、外部識別存放、挑戰中間狀態。產品行為不重問。

## Open questions
<!-- example: 2026-05-29T10:14:32Z — confirm the retention window with compliance before the next stage hardens the schema -->
- 2026-12-25 — Google 新帳號的申請角色仍是故事／畫面已接受的缺口，本站不重開產品題；元件先沿用現行申請角色實體，缺口留給後續契約。
- 2026-12-25 — IdentityAndSession 與 Authorization 保留現行互依，已在理由寫明。



