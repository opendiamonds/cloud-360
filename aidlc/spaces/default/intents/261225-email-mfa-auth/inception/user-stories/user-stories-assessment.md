# User Stories Assessment

## Decision

Execute

## Rationale

這次改的是登入與註冊這條使用者必經路徑：新帳號要以信箱註冊並驗證信箱，登入要用 Google 或信箱加密碼，通過後還要完成驗證器 App 的第二因子。既有只有 `username` 的帳號要過渡綁定；分享、成員與管理畫面仍用 `username` 指人。對象不只一種人，失敗與中斷狀態也不同。只有 `requirements.md` 的條文時，後續設計不容易對到每一種人的操作。

## Factors considered

- 專案類型：既有產品上的身分與登入變更（brownfield）。
- 使用者面對的範圍：`/login`、等待核准、既有帳號綁定、密碼重設、第二因子挑戰，以及登入後仍用 `username` 的畫面。
- 複雜度：新註冊者、Google 新帳號、既有未綁定帳號、已綁定並啟用第二因子的人、待核准者、管理員，以及本機豁免帳號，各自可走的步驟不同。
- 上游：`business-overview.md` 記載現況是 `username`＋密碼且無 MFA；`component-inventory.md` 記載 `LoginPage` 與 `/me`；`team-practices.md` 鎖定測試底線與 e2e 斷言。

## Where stories add value

- 把註冊驗證、兩條登入路、第二因子、既有帳號綁定、密碼重設與恢復碼拆成可獨立驗收的故事。
- 把「未完成第二因子不得進產品」寫成可測試的故事，避免和核准流混成一則。
- 把「對外仍用 username 指人」寫成約束，避免登入識別字改信箱時誤改分享／成員畫面。
