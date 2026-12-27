# Delivery Planning 訪談問題

> intent `261225-email-mfa-auth`｜深度 Standard
> 上游：`requirements.md`、`stories.md`、`mockups.md`、`components.md`、`unit-of-work.md`、`unit-of-work-dependency.md`、`unit-of-work-story-map.md`、`contract-summary.md`、`team-practices.md`
> 每題最後選項為 `X. Other (please specify)`。
> 因本 harness 每題最多 4 個選項，各題收斂為 A／B／C 與 X。

## 已定案、本站不重問

- 只有一個工作單元 `email-mfa-auth`，沒有單元之間的依賴。
- walking skeleton（先做一條能跑通的最小端到端切片）維持關閉。
- 產品行為、元件邊界、單元切法、對外契約不重問。契約審查留下的三項意見已在核准時接受。
- Construction 目前是一個單元做完再做下一個、一次只做一件。
- 團隊組成階段在 classic 範圍跳過；建置由本工作階段的開發執行。

本站決定先證明什麼、一次建置切片多大、能不能同時做、外面有誰會卡住、以及最擔心什麼。Bolt 指一次 Construction 建置切片，結束時要有可驗證的完成定義，並交出能跑的結果。

## Q1. 這次先證明什麼？

只有一個單元，拓樸沒有先後。仍要決定經濟上先證明哪一件。

A. 先證明風險：信箱登入、第二因子、舊帳號綁定與完整登入憑證這條狀態機能擋住未完成登入
B. 先證明看得到的價值：登入卡上的信箱、Google、第二因子畫面先出來，後端可暫用替身
C. 先做一條能跑通的最小端到端切片（這會打開已關閉的 walking skeleton）
X. Other (please specify)

[Answer]: A. 先證明風險：信箱登入、第二因子、舊帳號綁定與完整登入憑證這條狀態機能擋住未完成登入

## Q2. 要不要用正式分數幫工作排序？

WSJF 是一種正式排序：把價值、急迫與風險降低加總，再除以工作大小，分數高的先做。

A. 不用正式分數。只有一個單元，用文字說明先證明風險即可
B. 用正式分數，風險權重高於價值
C. 用正式分數，價值權重高於風險
X. Other (please specify)

[Answer]: A. 不用正式分數。只有一個單元，用文字說明先證明風險即可

## Q3. 一次 Bolt 要多大？

A. 一個 Bolt 包住整個 `email-mfa-auth` 單元，前後端與契約一起交付
B. 拆成兩個 Bolt：先做後端登入狀態機，再做登入卡與畫面
C. 拆成三個以上 Bolt：註冊、登入與第二因子、舊帳號與重設分開
X. Other (please specify)

[Answer]: A. 一個 Bolt 包住整個 `email-mfa-auth` 單元，前後端與契約一起交付

## Q4. 若之後拆成多個 Bolt，要同時做還是一個接一個？

A. 一個接一個。目前也只有一個單元
B. 能同時做的就同時做
C. 設計可以同時，寫程式仍一個接一個
X. Other (please specify)

[Answer]: A. 一個接一個。目前也只有一個單元

## Q5. 外面有什麼會卡住這次建置？

Supabase 專案、Google 登入用戶端、寄信與 staging 回呼網域都在本倉庫之外。

A. 有。Supabase、Google 與寄信由環境負責人準備；沒備妥時，Construction 先用測試替身，真實寄信與 Google 留到手動與 staging 驗證。這三項都可能要開帳號，免費額度用完或選付費方案時會產生費用
B. 有。沒備妥就不進 Construction，先等環境。一樣可能要開 Supabase、Google 與寄信帳號，費用發生在開工前
C. 沒有外部依賴，本機現況就夠開工。這會跟已定案的真實寄信與 Supabase 衝突
X. Other (please specify)

[Answer]: A. 有。Supabase、Google 與寄信由環境負責人準備；沒備妥時，Construction 先用測試替身，真實寄信與 Google 留到手動與 staging 驗證。這三項都可能要開帳號，免費額度用完或選付費方案時會產生費用

## Q6. 這次建置你最擔心什麼，所以要早點處理？

A. 未完成第二因子仍能拿到完整登入，或舊帳號過渡把人鎖在門外
B. 真實寄信、Google 回呼或 Supabase 設定在 staging 才爆
C. 登入頁與舊的自動化測試對不上，合併時才發現
X. Other (please specify)

[Answer]: A. 未完成第二因子仍能拿到完整登入，或舊帳號過渡把人鎖在門外
