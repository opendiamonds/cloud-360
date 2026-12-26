# 人員配置 — Bolt 與執行者

上游：`unit-of-work.md`、`team-practices.md`、`bolt-plan.md`。
**Bolt** 是一次 Construction 建置切片，結束時要有可驗證的完成定義，並交出能跑的結果。
**mob** 是負責一個 Bolt 的執行組合。classic 範圍跳過團隊組成，所以沒有多團隊看板。

## 結論

只有一個 Bolt、一個單元。執行者是本工作階段的開發，對應 `aidlc-developer-agent` 與各 Construction 階段負責人。人工仍在每個階段核可。AI 執行不等於自動放行。

| Bolt | 包含單元 | 執行者 | 人工決策點 |
|---|---|---|---|
| B1 | U1 `email-mfa-auth` | 本工作階段開發 | 未完成第二因子是否真的拿不到完整登入；舊帳號綁定是否把人鎖在門外；真實寄信、Google、Supabase 是否要開帳號或付費 |

每個 Construction 階段仍有核可閘。挑戰秒數、TOTP 時窗、重設信前端落點在功能設計寫死。費用相關開通不由建置自行決定。

## 未採用

| 選項 | 為何不採 |
|---|---|
| 拆成多個 Bolt 分給不同人 | 本站 Q3＝A、Q4＝A：一個 Bolt、一個接一個 |
| 多團隊各自擁有單元 | 只有一個單元；classic 沒有團隊組成 |
| 固定跨職能 mob 輪值 | 團隊組成階段未跑 |
