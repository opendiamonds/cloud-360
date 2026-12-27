# Practices Discovery 訪談問題

> intent `261225-email-mfa-auth`｜HEAD `7a9da75`｜re-run：現行 `team.md` 五節為已核可基線。
> 證據與草稿見同目錄 `team-practices.md`、`evidence.md`。本題只問證據無法替團隊決定的事。
> 每題最後選項為 `X. Other (please specify)`。

## Q1. 這次改登入，要不要先做一條能從頭跑通的最小切片？

**Walking skeleton** 指的是先做一個最小版本，讓「註冊／登入／寄信或雙因子／發 token」整條路先跑通，用來證明零件接得上，再把真正的功能加進去。

團隊目前的預設是**不開**這一步：產品、CI、staging 部署都已在跑。這次會動到現行帳號密碼登入，並引入信箱與雙因子；repo 目前沒有郵件供應商，也沒有 MFA。

A. 維持團隊預設：不先做最小切片，第一個 Construction Bolt 照常開工
B. 這次逐案開啟：先做一條能從頭跑通的最小切片（含寄信或雙因子其中一條真實路徑），再展開完整功能
C. 先做最小切片，但範圍只限「信箱註冊＋寄出驗證信」，雙因子放到後面的 Bolt
D. 先做最小切片，範圍含「登入第二因子挑戰通過才發正式 token」
X. Other (please specify)

[Answer]: A

## Q2. 這次變更的測試方法論要記成哪一種？

草稿把方法論記成 `custom`：inception 的驗收條件用 Given/When/Then；construction 沒有「先寫失敗測試再寫實作」的閘門；已核可的 A／B／C 底線要求變更與測試同一輪落地。請確認本輪要 promote 進 `team.md` 的 token。

A. 維持草稿 `custom`（BDD 形狀的驗收條件＋變更與測試同一 PR；不強制 TDD）
B. 改記 `test-after`（先實作再補測試，仍須同一 PR 齊備）
C. 改記 `tdd`（Construction 對本 intent 先寫失敗測試再寫實作）
D. 改記 `bdd`（以情境／Gherkin 或等價 Given/When/Then 驅動實作，不只用於故事文件）
X. Other (please specify)

[Answer]: A

## Q3. 新的登入／註冊／雙因子 HTTP 端點，最小測試義務要到哪裡？

已核可的 B 規則要求新或改的 HTTP 端點要有 `TestClient`，斷言 status 與回應欄位。C1 另有「第一個消費者就必須 allow／deny 雙向」的專屬句。現行登入仍是帳號＋密碼；本 intent 會新增或改寫認證端點。

A. 只套用既有 B：每個新／改端點測 status 與 `response_model` 欄位集合即可
B. 比照 C1：認證端點必須有多向案例——至少「未登入／因子未完成／成功」；錯誤碼不得只測 happy path
C. B 加上：登入失敗、鎖定或節流（若本 intent 有做）也要有對應 TestClient
D. 把 B 與多向案例都做，並要求每個認證端點的 OpenAPI 欄位與測試斷言同一 PR 對齊
X. Other (please specify)

[Answer]: A

## Q4. 信箱正規化、OTP／TOTP 驗證這類純函式，要不要當成 property-based testing 的硬約束核心？

ADR-0006 目前點名的 PBT 核心是 IaC generator、cost calculator、agent routing。這次若抽出「信箱格式／正規化」「第二因子碼驗證」等不讀 DB 的函式，要不要同級要求 Hypothesis，而不只 example-based？

A. 不擴大 ADR-0006 清單；這些函式沿用一般 unittest，有純函式再視情況加 Hypothesis
B. 本 intent 把「信箱正規化」與「第二因子驗證」列為 PBT 核心，測試必須含 Hypothesis
C. 只把「第二因子驗證」列為 PBT 核心；信箱正規化維持 example-based
D. 只把「信箱正規化」列為 PBT 核心；第二因子驗證維持 example-based
X. Other (please specify)

[Answer]: A

## Q5. 寄信這條外部依賴，測試要怎麼分桶？

`TESTING.md` 把 CI 無法保證的外部服務列入手動桶。repo 目前沒有郵件供應商。請決定本機／CI 要怎麼驗證「有寄出／寄失敗」。

A. CI 與單元測試一律 stub／mock 寄信埠；真實寄信只走手動＋TCMS
B. CI 用 stub；本機開發允許接 sandbox 信箱，並在 `LOCAL-DEV.md` 寫明前置條件
C. 盡量讓 CI 打到可控的測試用 SMTP／郵件 sandbox（若做得到），失敗則降回 stub＋手動
D. 第一版不做真實寄信，驗證碼改走可測試的後端出口（仍須決定該出口的測試層）
X. Other (please specify)

[Answer]: A

## Q6. 登入從單頁帳密改成可能多步之後，Playwright e2e 最少要斷言哪些畫面？

已核可的 C 規則要求前端資料形狀變更要有 e2e。`/login` 目前是帳號＋密碼。這次可能變成信箱欄，並可能多出第二因子挑戰畫面。主 CI 不跑 Playwright；真閘門是每 PR 的 `ui-regression`。

A. 只斷言登入頁出現信箱欄、送出後能進入已登入狀態（第二因子若存在則在同案走完）
B. 至少三態：信箱＋密碼通過後看到第二因子挑戰、挑戰失敗仍停在未登入、挑戰成功才進入已登入
C. B 再加：註冊／驗證信箱流程至少一案（寄信可 stub）
D. 本 intent 的 e2e 只覆蓋改欄後的登入成功路徑；失敗與第二因子留給 TestClient
X. Other (please specify)

[Answer]: A

## Q7. `tests_redis` 目前不在任何 workflow。這次若雙因子或登入狀態用到 Redis，要不要納入閘門？

`backend/tests_redis/` 有測試，但 `.github/workflows/` 對 `tests_redis` 零命中。這是既有落差。是否因本 intent 而補上，證據不能定。

A. 本 intent 不重開：`tests_redis` 維持不在 CI；若用到 Redis，以既有 unit／TestClient 覆蓋應用層
B. 若本 intent 把第二因子或登入挑戰狀態放進 Redis，就把 `tests_redis`（或等價 Redis 測試）納入 CI 閘門
C. 不論本 intent 是否用 Redis，本輪一併把現有 `tests_redis` 納入 CI
D. 先查清雙因子狀態要放哪裡（資料庫或 Redis），本題延到 requirements-analysis 再定測試閘門
X. Other (please specify)

[Answer]: A

## Q8. 本 classic 計畫把 `tcms-test-cases` 列為 Skip，但 `project.md` 寫每個 intent 的 construction 必須跑它。哪一份對這次生效？

`project.md` 的 Mandated 寫 `tcms-test-cases` 為 blocking。本 intent 的 `aidlc-state.md` 把 `3.8 tcms-test-cases` 列在 Skip。草稿拒絕把 Skip 讀成廢止 Mandated，但哪一份對本 intent 生效須你定案。

A. Mandated 優先：即使計畫寫 Skip，construction 仍要跑完 `tcms-test-cases` 四項產出與驗證
B. 本 classic 計畫優先：本 intent 不跑該 stage；測案義務改由既有 unittest／TestClient／Playwright 承擔
C. 跑精簡版：只做覆蓋盤點與自動化腳本，手動測案與 TCMS 同步可省略
D. 先維持計畫 Skip，等 construction 開始前再決定是否加回該 stage
X. Other (please specify)

[Answer]: A
