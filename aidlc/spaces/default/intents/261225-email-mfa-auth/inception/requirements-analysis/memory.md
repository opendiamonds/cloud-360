<!-- INVARIANT: examples are single-line HTML comments so a fresh template parses to total=0 (MEMORY_EMPTY). Do NOT un-comment or split across lines. t100 guards this. -->
> This file is kept up to date automatically while the stage runs. Add observations at the review step, not by editing here directly.

## Interpretations
<!-- example: 2026-05-29T10:14:32Z — chose REST over GraphQL; the consuming team only needs CRUD, revisit if subscriptions land -->
- 2026-12-25T17:48:11Z — Standard 深度出 8 題：只問權威請求與 codekb 仍缺的產品不變量（識別字、第一因子、MFA 種類與強制範圍、信箱驗證、對外顯示名、恢復、寄信通道）。practices Q3–Q6／Q8 與 pending 核准流不重問。
- 2026-12-25T17:59:32Z — Q2 原文保留使用者用字（含「直些」「使用使用supabase」），不代為改寫成選項字母。


## Deviations
<!-- example: 2026-05-29T10:14:32Z — skipped the optional caching layer the stage prose suggested; the dataset is small enough that it adds risk -->

## Tradeoffs
<!-- example: 2026-05-29T10:14:32Z — picked TDD over BDD this run; the team is unit-first and the domain is well-understood -->
- 2026-12-25T17:48:11Z — 每題收斂為 4 選項以符合 harness 上限：過渡期限併入 Q1-B；WebAuthn 不列 Q3；本機 sandbox／staging 正式供應商併入 Q8-A。問題檔為準，不在提問時另換一組。


## Open questions
<!-- example: 2026-05-29T10:14:32Z — confirm the retention window with compliance before the next stage hardens the schema -->
- 2026-12-25T17:48:11Z — Q1–Q8 待使用者作答；若 Q2／Q3／Q5／Q8 互相矛盾（例如拿掉密碼卻選本輪不寄信），收齊後加開追問。
- 2026-12-25T17:59:32Z — Q2／Q3／Q7 為 Other 重新框定（Google 登入、Supabase、重設密碼），與 Q6＝B 的 username 顯示未對齊；已加開 F1–F6，不把未選定的供應商範圍或 MFA 種類寫成已決。
- 2026-12-25T18:02:46Z — F5 原文「第二因子是otp應該不會有遺失問題」與 F3＝A（TOTP）衝突；另因 F2＝A 整套改 Supabase，既有 username 帳號如何遷入尚未定。加開 F7、F8。Q7 的重設密碼仍視為使用者要求，不因 F5 改口而拿掉。
- 2026-12-25T18:05:00Z — F7＝A、F8＝A、F9＝A 後無剩餘空白作答。F7＝A 的「及／或」以 F9 收斂為只發恢復碼。summary_confirmation 關閉，直接產 requirements.md。

