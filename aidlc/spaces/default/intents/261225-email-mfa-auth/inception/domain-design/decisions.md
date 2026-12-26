# 架構決策

上游：`requirements.md`、`stories.md`、`architecture.md`、`component-inventory.md`、`team-practices.md`。
作答見 `domain-design-questions.md`。

本檔的 ADR-001～ADR-009 是領域設計站的**局部編號草稿**，不是 repo 慣例要求的全域 ADR。跨 intent 生效的認證架構決策見 [`../decisions/0026-supabase-auth-mfa-and-cloud360-jwt.md`](../decisions/0026-supabase-auth-mfa-and-cloud360-jwt.md)。

## ADR-001: 身分與工作階段維持一塊

- **Context** — 現行登入、註冊、`/me` 在 `user_router`，JWT 在 `auth`。這次多了信箱、Google、第二因子與 Supabase 對應。若拆成多塊，挑戰狀態與使用者列容易分屬兩個擁有者。
- **Decision** — 維持 `IdentityAndSession` 一塊。對 Supabase 的呼叫放在同一塊的轉接。
- **Consequences** — 登入狀態機、使用者列、恢復碼與挑戰狀態同一擁有者。這一塊會變大。安全：完整登入前不套用業務權限；瀏覽器不持有 Supabase 管理金鑰；外連只從後端出去；註冊、登入、第二因子、恢復碼使用與綁定留下可區分事件，日誌不含密碼、TOTP、恢復碼。
- **Alternatives Rejected** — 拆成使用者與 RBAC、以及 Supabase 登入兩塊。再拆恢復碼與舊帳號綁定成第三塊。兩種都會讓「未完成第二因子不得發完整登入」跨元件協調。

## ADR-002: 第二因子完成後仍簽 Cloud-360 JWT

- **Context** — 業務 HTTP 與大腦連線現行都認 Cloud-360 自簽 JWT，`sub` 為 username。需求允許改認 Supabase token，但必須擋住只通過第一因子的狀態。
- **Decision** — 第二因子完成後，仍由 Cloud-360 簽發現行格式的 JWT。業務與大腦繼續認這顆。`sub` 維持 username。
- **Consequences** — 既有業務與大腦不必改認另一種通行證。舊的、只通過密碼就發出的 JWT 必須在切換後失效，這點已在需求審查被接受為風險，實作時要處理。安全：未完成第二因子不發這顆 JWT；停用與 pending 仍在還原後檢查。
- **Alternatives Rejected** — 業務與大腦改認 Supabase access token。瀏覽器持有 Supabase token，後端每次核對後再換短效 Cloud-360 JWT。後者與 Q4＝A 的後端轉送疊加後，多一次來回，且與現行大腦握手不相容。

## ADR-003: 恢復碼由 Cloud-360 自管

- **Context** — 需求要求綁定時產生一次性恢復碼。若整套交給 Supabase，託管專案的恢復碼可能不可用。需求分析審查已指出此點，核准時接受為風險。
- **Decision** — Cloud-360 產生、雜湊保存、登入時核對恢復碼。通過後仍須換到完整登入狀態。這是對 FR9.1「TOTP 由 Supabase 承擔」的明示例外：TOTP 核對仍走 Supabase，恢復碼走本系統。
- **Consequences** — 本系統多一張恢復碼紀錄。遺失驗證器且恢復碼用盡時，本輪仍沒有自助或管理員重設路。安全：只存雜湊；展示一次；使用事件入稽核且不含碼原文。
- **Alternatives Rejected** — 只用 Supabase 恢復碼，不能啟用再改需求。本輪不做恢復碼。後者推翻已核准的 US3.1／US3.2。

## ADR-004: 瀏覽器不直連 Supabase

- **Context** — 註冊、Google、驗證信、重設都可以由前端直連 Supabase。需求要求 service 金鑰不得給瀏覽器，且後端要能看見失敗事件。
- **Decision** — 一律經 Cloud-360 後端轉送。瀏覽器不持有可管理使用者的 Supabase 金鑰。
- **Consequences** — 後端成為唯一外連點，便於稽核與隱藏金鑰。後端要轉送 Google 導向與回呼。安全：網路暴露面是後端對 Supabase 與 Google；回呼 URL 須列入允許清單。
- **Alternatives Rejected** — 瀏覽器直連做登入與第二因子。登入與 Google 直連、其餘經後端。兩種都會讓失敗事件與金鑰邊界變模糊。

## ADR-005: 信箱與 Supabase 識別記在 users

- **Context** — 本系統使用者仍是授權與專案歸屬的主體。`users.id` 仍是業務外鍵。
- **Decision** — 在現行 `users` 新增正規化信箱與 Supabase 使用者識別。一個本系統使用者對一個外部身分。
- **Consequences** — 對應查詢不必另開對照表。schema 變更必須同步 `schema_rbac.sql` 與 `DEPLOY.md`。安全：信箱是個資，日誌避免整段信箱；對應失敗拒絕進入。
- **Alternatives Rejected** — 另開對照實體。只在登入當下向 Supabase 查、本系統不保存。後者無法穩定對應。

## ADR-006: 後端保存短效挑戰狀態

- **Context** — 現行沒有「已過第一因子、尚未完成第二因子」的狀態。需求要求中間狀態會失效，且不得拿去打業務 API。
- **Decision** — 後端保存短效挑戰狀態。完成第二因子前不發完整 JWT。挑戰放 PostgreSQL，不放 Redis。
- **Consequences** — 前端不能靠記憶體冒充已登入。逾時須重新登入。`tests_redis` 仍不在 CI。安全：挑戰識別不能當業務 Bearer；錯誤 TOTP 可在同一挑戰重試。
- **Alternatives Rejected** — 只靠 Supabase 未完成工作階段。前端暫存在記憶體。後者與需求衝突。

## ADR-007: 過渡期密碼核對分兩段

- **Context** — 既有帳號第一次仍可用 username 加密碼登入。新註冊依 FR9.1 把密碼交給 Supabase。OQ3 留給設計。
- **Decision** — 既有未綁定帳號仍由 Cloud-360 用現行密碼雜湊核對。綁定完成或新註冊後，密碼改由 Supabase 核對，Cloud-360 不再用舊雜湊當登入依據。
- **Consequences** — 不必在第一次登入前批次匯入全部舊帳號。綁定完成當下要把可登入密碼交到 Supabase。安全：舊雜湊不進日誌；重設只走已驗證信箱且不解除第二因子。
- **Alternatives Rejected** — 第一次登入前把既有帳號匯入 Supabase。密碼繼續只由 Cloud-360 核對。後者放寬 FR9.1。

## ADR-008: 登入識別改信箱，對外仍用 username

- **Context** — 分享、成員、管理、側欄現行用 username。需求鎖定不改為以信箱指人。
- **Decision** — `CollaborationDirectory` 繼續以 username 列出與指定對象。登入後探測不得拿掉 username。`/me` 是否另回傳信箱留給契約設計。
- **Consequences** — 登入頁與協作畫面使用不同識別字。Google 新帳號的申請角色仍是故事與畫面已接受的缺口，本站不補產品選擇。
- **Alternatives Rejected** — 分享與成員改以信箱指人。在本站決定 `/me` 必回傳信箱。

## ADR-009: 本機豁免不擴大到一般帳號

- **Context** — bootstrap `admin` 依營運規定不走信箱。demo persona 只在本機不安全預設開關下維持單因子。
- **Decision** — `IdentityAndSession` 對 `username=admin` 在任何環境豁免信箱綁定與第二因子。demo persona 仍依環境與開關判斷。一般已註冊帳號在任何環境都要第二因子。
- **Consequences** — staging 管理員可用帳號密碼進入。本機自動化若走一般帳號，仍要能完成第二因子或走手動桶。安全：豁免範圍寫死為 `admin`，避免設定漂移把 staging 一般帳號放成單因子。
- **Alternatives Rejected** — 本機全部帳號單因子。staging 連 `admin` 也強制信箱與 TOTP。
