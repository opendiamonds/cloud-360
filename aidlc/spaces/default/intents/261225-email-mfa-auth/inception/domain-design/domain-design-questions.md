# Domain Design 訪談問題

> intent `261225-email-mfa-auth`｜深度 Standard
> 上游：`requirements.md`、`stories.md`、`architecture.md`、`component-inventory.md`、`team-practices.md`
> 每題最後選項為 `X. Other (please specify)`。
> 因本 harness 每題最多 4 個選項，各題收斂為 A／B／C 與 X。

## 已定案、本站不重問

- 身分流程由 Supabase Auth 承擔；Cloud-360 只接受已完成登入與第二因子的狀態，再套用 pending、停用與 RBAC（`requirements.md`）。
- 本系統 `users` 列仍是授權與專案歸屬的主體；`users.id` 仍是業務外鍵。
- 現行後端是模組化單體：`user_router`、`auth` JWT、`rbac`（`architecture.md`、`component-inventory.md`）。
- 未完成第二因子不得打業務 HTTP 或升級大腦／collab WS。
- 部署拓撲、技術堆疊細節與 NFR 模式留待後續階段。

本站只問元件邊界、實體歸屬、登入後工作階段怎麼接上現行 JWT，以及瀏覽器要不要直連 Supabase。

## Q1. 身分相關邏輯要怎麼切元件？

現況登入、註冊、`/me` 都在 `user_router`，JWT 在 `auth`。這次多了信箱、Google、第二因子與對應 Supabase 身分。這題決定要不要從既有身分塊拆出新元件。

A. 維持一塊「身分與工作階段」：擴充現行登入／使用者元件，對 Supabase 的呼叫放在同一塊的轉接
B. 拆兩塊：一塊管 Cloud-360 使用者與 RBAC，一塊專責 Supabase 登入、驗證與第二因子，再對回本系統使用者
C. 拆三塊：使用者與 RBAC、登入與第二因子、恢復碼與舊帳號綁定
X. Other (please specify)

[Answer]: A. 維持一塊「身分與工作階段」：擴充現行登入／使用者元件，對 Supabase 的呼叫放在同一塊的轉接

## Q2. 業務 API 與大腦連線，完成第二因子後要帶哪一種通行證？

需求允許兩種做法，但必須擋住「只通過第一因子」的狀態。現行業務與大腦都認 Cloud-360 自簽 JWT。這題決定切換後的通行證。

A. 第二因子完成後，仍由 Cloud-360 簽發現行格式的 JWT；業務與大腦繼續認這顆
B. 業務與大腦改認 Supabase 的 access token；Cloud-360 不再自簽登入 JWT
C. 瀏覽器持有 Supabase token，後端每次向 Supabase 核對後再換成短效 Cloud-360 JWT
X. Other (please specify)

[Answer]: A. 第二因子完成後，仍由 Cloud-360 簽發現行格式的 JWT；業務與大腦繼續認這顆

## Q3. 恢復碼由誰保管與核對？

需求要求綁定時產生一次性恢復碼。需求分析審查曾指出：若整套交給 Supabase，託管專案的恢復碼可能不可用；若改由 Cloud-360 自管，就要在需求上承認這是例外。你已核准需求並接受該審查意見。這題把保管責任定下來。

A. Cloud-360 自管恢復碼：產生、雜湊保存、登入時核對；通過後仍須換到完整登入狀態
B. 只用 Supabase 的恢復碼能力；若目標專案不能啟用，再停下來改需求
C. 本輪不做恢復碼，只靠驗證器（這會推翻已核准的恢復碼需求）
X. Other (please specify)

[Answer]: A. Cloud-360 自管恢復碼：產生、雜湊保存、登入時核對；通過後仍須換到完整登入狀態

## Q4. 瀏覽器要不要直接呼叫 Supabase？

註冊、Google、驗證信、重設密碼都可以由前端直連 Supabase，或一律經 Cloud-360 後端轉送。這題決定誰持有對 Supabase 的呼叫，以及後端能否看見失敗事件。

A. 一律經 Cloud-360 後端轉送；瀏覽器不持有可管理使用者的 Supabase 金鑰
B. 瀏覽器直連 Supabase 做登入與第二因子；Cloud-360 後端只接收完成後的結果並對應本系統使用者
C. 登入與 Google 可由瀏覽器直連；註冊、重設、恢復碼與舊帳號綁定仍經後端
X. Other (please specify)

[Answer]: A. 一律經 Cloud-360 後端轉送；瀏覽器不持有可管理使用者的 Supabase 金鑰

## Q5. 信箱與 Supabase 使用者識別要記在哪個實體？

本系統使用者仍是授權主體。這題決定對應資料放哪。

A. 記在現行 `users`：新增正規化信箱與 Supabase 使用者識別；一個本系統使用者對一個外部身分
B. 另開對照實體，由身分元件擁有；`users` 不直接持有外部識別
C. 只在登入當下向 Supabase 查，本系統不持久保存外部識別（之後無法穩定對應）
X. Other (please specify)

[Answer]: A. 記在現行 `users`：新增正規化信箱與 Supabase 使用者識別；一個本系統使用者對一個外部身分

## Q6. 「已過第一因子、尚未完成第二因子」的中間狀態放哪裡？

需求要求中間狀態會失效，且不得拿去打業務 API。現行沒有這種狀態。

A. 後端保存短效挑戰狀態；完成第二因子前不發完整 JWT
B. 只靠 Supabase 的未完成工作階段；Cloud-360 在完成前不建立本系統登入
C. 前端暫存在記憶體；後端仍可能誤發完整 JWT（此選項與需求衝突，僅供你明確否決）
X. Other (please specify)

[Answer]: A. 後端保存短效挑戰狀態；完成第二因子前不發完整 JWT

## 追問

Q1–Q6 收齊後，密碼放在哪裡仍未定。需求 OQ3 把這件事留給設計，但 FR9.1 寫密碼由 Supabase 承擔，現行帳號的密碼雜湊卻在本系統。這題不重問已定的產品行為，只定既有帳號在綁定前後由誰核對密碼。

## F1. 既有帳號與之後的密碼，由誰核對？

既有帳號第一次仍可用 username＋密碼登入。信箱註冊的新帳號依 FR9.1 把密碼交給 Supabase。這題決定兩段時期的核對責任，避免登入時對不上同一個人。

A. 過渡期：既有未綁定帳號仍由 Cloud-360 用現行密碼雜湊核對；綁定完成或新註冊後，密碼改由 Supabase 核對，Cloud-360 不再用舊雜湊當登入依據
B. 一律把密碼核對交給 Supabase：既有帳號第一次 username 登入前，先把該帳號匯入 Supabase 並帶上可核對的密碼
C. 密碼繼續只由 Cloud-360 核對；Supabase 只管驗證信、Google、TOTP 與重設流程（這會放寬 FR9.1 的密碼承擔）
X. Other (please specify)

[Answer]: A. 過渡期：既有未綁定帳號仍由 Cloud-360 用現行密碼雜湊核對；綁定完成或新註冊後，密碼改由 Supabase 核對，Cloud-360 不再用舊雜湊當登入依據
