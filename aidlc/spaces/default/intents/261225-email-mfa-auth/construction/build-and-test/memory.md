<!-- INVARIANT: examples are single-line HTML comments so a fresh template parses to total=0 (MEMORY_EMPTY). Do NOT un-comment or split across lines. t100 guards this. -->
> This file is kept up to date automatically while the stage runs. Add observations at the review step, not by editing here directly.

## Interpretations
- 2026-12-25T20:19:04Z — Standard 策略下因 NFR 效能與安全需求存在，仍產出 performance 與 security 指示檔；classic 範圍不以 80% 行覆蓋率當閘門，因 org 該門檻點名的是 mvp／enterprise／feature／infra，且 repo 無 coverage 工具。

## Deviations
- 2026-12-25T20:28:21Z — 第一次把 Playwright 打在 Vite 5173：瀏覽器請求走 VITE_API_BASE_URL 到 8020 所以登入案通過，但 page.request 打同源 /api 得到 404，且本機 APP_ENV=local 不回 verify_token。改在 8090 測試 stack 重跑，對齊 ui-regression。
- 2026-12-25T20:39:00Z — 8090 先後踩到兩件環境問題：BASE_URL 用 127.0.0.1 時 CORS 只允許 localhost；本機 shell 的 REDIS_URL 覆寫 compose，大腦握手 redis_unreachable。清掉覆寫並改打 localhost:8090 後全量 259 則通過。NFR2.2 staging 寄信、NFR6.1 TCMS、NFR9.1 真實 TOTP 時窗仍 Unverified，本階段不能標成功。

## Tradeoffs
- 2026-12-25T20:19:04Z — 登入 e2e 沿用攔截 HTTP，與 code-generation 相同；真實後端門檻改由 TestClient 與本機探測承擔，避免本階段依賴未開通的外部身分服務。

## Open questions
<!-- example: 2026-05-29T10:14:32Z — confirm the retention window with compliance before the next stage hardens the schema -->
