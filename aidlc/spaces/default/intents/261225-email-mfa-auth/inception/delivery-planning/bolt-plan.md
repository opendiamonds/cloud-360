# Bolt 計畫 — 信箱註冊與雙因子登入

上游：`requirements.md`、`stories.md`、`mockups.md`、`components.md`、`unit-of-work.md`、`unit-of-work-dependency.md`、`unit-of-work-story-map.md`、`contract-summary.md`、`team-practices.md`。
作答：Delivery Planning Q1–Q6 皆為 A。

**Bolt** 是一次 Construction 建置切片，結束時要有可驗證的完成定義，並交出能跑的結果。本計畫只有一個 Bolt。

## 沿用的既有實務

| 事項 | 定案 | 來源 |
|---|---|---|
| 整合主幹 | `ut` | `team-practices.md`、`team.md` |
| Bolt 分支合併 | Construction Bolt 以 squash-merge 進 `ut` | `team-practices.md` |
| walking skeleton（先做一條能跑通的最小端到端切片） | 本 intent 維持關閉；第一個 Bolt 照常開工 | `team-practices.md`、本站未重問 |
| 部署 | 合併進 `ut` 後部署到自有 staging | `team-practices.md`、`project.md` |
| 建置節奏 | 一個單元做完再做下一個；一次只做一件 | 現行狀態，本站不改 |
| 作用中工作分支 | `luojingting/feat/email-mfa-auth` | `team.md` |

## 序列總覽

```mermaid
flowchart LR
  B1["B1 email-mfa-auth"]
```

文字說明：圖上只有一個節點。`unit-of-work-dependency.md` 只有 `email-mfa-auth`，`depends_on` 為空。沒有第二個 Bolt 可排。

經濟上先證明風險：未完成第二因子不得拿到完整登入；舊帳號在綁定完成前仍能用 `username` 進入綁定流程，綁定後不得被鎖在門外。契約與登入卡同一 Bolt 交付，避免只改 API 或只改畫面。

`tcms-test-cases` 在這個 Bolt 可演示之後跑一次，不另開 Bolt。classic 計畫雖列 Skip，`team-practices.md` 已定本 intent 仍須跑完。

---

## B1 — `email-mfa-auth`

**包含單元**：U1 `email-mfa-auth`，目錄 `u1-email-mfa-auth`。

**Walking skeleton 標記**：否。

**對應故事**：US1.1、US1.2、US2.1、US2.2、US2.3、US2.4、US3.1、US3.2、US3.3、US4.1、US5.1、US5.2、US6.1。見 `unit-of-work-story-map.md`。

**畫面**：登入、註冊、驗證信、Google 補資料、第二因子、綁定驗證器、保存恢復碼、舊帳號綁定、重設密碼。見 `mockups.md`。

**Definition of Done**：

- 信箱註冊在驗證完成前沒有完整登入；驗證後帳號為 pending。重複正規化信箱被拒絕。
- 信箱加密碼與 Google 通過第一因子後，進入短效挑戰；完成 TOTP 或一枚未使用恢復碼之前，不發可打業務 HTTP、大腦連線或協作連線的完整 JWT。
- 新帳號與舊帳號綁定都必須完成驗證器綁定，並確認已保存一次性恢復碼。
- 尚無已驗證信箱的舊帳號，第一次仍可用 `username` 加密碼進入綁定；綁定完成後，再用 `username` 登入被拒絕。
- 重設密碼只換密碼，不解除第二因子；申請重設不揭露信箱是否存在。
- 分享、成員、管理與側欄繼續用 `username` 指人與顯示。`/me` 保留 `username`、`role`、`authorization_status`、`permissions`，並加上 `email` 與 `mfa_enabled`。
- 本機豁免只適用現行不安全預設開關下的 bootstrap 與 demo 帳號。
- 瀏覽器不直連 Supabase。新環境變數寫進對應範本；若改資料表或部署必知 seed，同步 `schema_rbac.sql` 與 `DEPLOY.md`；本機前置若變，同步 `LOCAL-DEV.md`。
- 新或改的認證 HTTP 端點有 TestClient。CI 與單元測試 stub 寄信埠。登入頁 e2e 至少斷言出現信箱欄，並在完成必要第二因子後進入已登入。
- `login`／`register` 成功回應必有 `next`；只有 `next=session` 才帶完整 `access_token`。契約路徑與 `contract-summary.md` 一致，並同步 `openapi.json`。
- 既有升級前發出、尚未完成第二因子語意的完整 JWT，在新門檻生效後不得繼續打業務。

契約審查留下的三項意見已在核准時接受為風險，本 Bolt 不重開契約設計。功能設計要把挑戰有效秒數與 TOTP 時窗寫成可測值。Google 新帳號申請角色仍是已接受的產品缺口。

**信心假說**：未完成第二因子的人拿不到完整登入；舊帳號能走完綁定而不被鎖在門外；完整登入後的業務與連線門檻只認新的完整 JWT。

**預期展示**：用測試替身走完註冊、驗證、第二因子綁定與挑戰；舊帳號用 `username` 進入綁定。真實寄信與 Google 在環境備妥後，於手動與 staging 驗證。本機與 staging 的寄出或寄失敗須能被看見。

**Bolt 內施工順序**（不是另開 Bolt）：先把未完成登入擋在完整 JWT 之外，再接登入卡與畫面，最後補重設、舊帳號過渡與連線門檻。前後端同一輪合入，避免畫面先上、門檻未擋。

---

## Bolt 間約束

| 約束 | 說明 |
|---|---|
| 契約擁有 | 單元 `email-mfa-auth` |
| 外部依賴 | 見 `external-dependency-map.md`；沒備妥時本 Bolt 用測試替身繼續，真實寄信與 Google 不作為合入前的唯一證據 |
| 費用 | 開立 Supabase、Google、寄信的付費方案或超出免費額度前，須先問過使用者 |
| 部署 | squash-merge 進 `ut` 後部署 staging |
