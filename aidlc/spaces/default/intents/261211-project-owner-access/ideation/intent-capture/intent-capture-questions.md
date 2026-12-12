# Intent Capture Questions

## Sources

- [desc] Initial description: "我要用aidlc更改角色權限功能，以下是我的需求說明\n要新增一個project owner的角色，以及專案管理的功能\n專案管理有創建編輯跟檢視三個權限，檢視只可以用背分享的專案去使用其他功能\n每個project owner只能看到自己建的或是被分享的專案，專案檢視者也只能看到被分享的專案，系統admin看得到所有人間的專案，但是不能編輯，然後你幫我依照目前有的角色特性推薦我哪些角色可以編輯專案，哪些只可以檢視，然後也要多一個專案分享的功能，以及大腦在對話時，要出現目前該使用者可以使用的所有功能的按鈕"
- [scope] Workflow-selected scope: `classic`.
- [memory:M1] `aidlc/spaces/default/memory/project.md#Decided`: "DECIDED: `extensions/security/baseline/` 預設啟用，為 hard constraint（IAM、encryption、network exposure、audit logging）。requirements analysis 階段不需再詢問。(ADR-0006)"
- [memory:M2] `aidlc/spaces/default/memory/project.md#Mandated`: "**ALWAYS 對每一項變更檢查 ADR-0006 security baseline 的四個面向（IAM、encryption、network exposure、audit logging）**；此為 hard constraint（`CLAUDE.md` 第 3 章「Standing Constraints」逐字列為 `Hard constraint（IAM、encryption、network exposure、audit logging）`）。原承載該約束的 v1 路徑 `extensions/security/baseline/` 已隨 v2 遷移（ADR-0011）從 repo 移除（全樹搜尋僅 `project.md` 的 `## Decided` 一行與兩份 ideation 文件引用它，無任何實體檔案），使這條 hard constraint 一度失去可執行形式。本條為其在 v2 規則層的重新落點（訪談 Q5 定案 A：補進本檔）。實務上：涉及 IAM／權限矩陣／網路暴露／稽核記錄的變更，須在該 stage 產出（feasibility、scope、user-stories 等）中明列 security 影響與處置，不得僅以「已有 ADR-0006」帶過。 (affirmed 2026-08-09)"
- [memory:M3] `aidlc/spaces/default/memory/project.md#Scope Overrides`: "✅ **In scope**：SRS、architecture diagrams、user stories、ADRs、IaC generator design、agent routing design、MCP/skill management spec、validation scripts、baseline CI、自有 staging 的部署與維運。"
- [memory:M4] `aidlc/spaces/default/memory/project.md#Scope Overrides`: "❌ **Out of scope（除非經新 ADR 核可）**：雲端供應商 production 環境、production credentials、environment-specific secrets、direct production IaC、destructive cloud operations、native iOS/Android app。"
- [memory:M5] `aidlc/spaces/default/memory/team.md#Testing Posture`: "**A — 授權矩陣變更需 allow/deny 雙向測試**：任何 role_permissions seed 變更需雙向驗證。"

---

## Q1. 這次要解決的問題是什麼？

你已經寫了誰能看、誰能改專案。這題要確認背後要解開的問題，後面的意圖說明會以你選的為準。

A. 專案現在看得太寬或改得太寬，人會碰到不該碰的專案
B. 缺少 project owner，無法把專案的建立與編輯交給專案擁有者
C. 缺少分享，只能檢視的人無法只透過被分享的專案去用其他功能
D. 以上都是，而且大腦對話裡也要依這個人目前能用的功能出現按鈕
E. Not yet defined
X. Other (please specify)

[Answer]: B

---

## Q2. 誰在用、痛在哪裡？

這題決定意圖說明裡的對象。選項沿用你寫的三種人，沒有另外發明角色。

A. 專案擁有者：只能處理自己建立的，以及被分享給自己的專案
B. 只能檢視的人：只能透過被分享的專案使用其他功能
C. 系統管理員：看得到所有人的專案，但不能編輯
D. 以上三種都是這次的對象
E. Not identified
X. Other (please specify)

[Answer]: D

---

## Q3. 怎樣算這一次做成了？

這題決定成功標準。可以稍後再補數字。

A. 三種人看到的專案範圍符合你寫的規則，而且系統管理員不能編輯
B. 專案可以分享；只能檢視的人只能從被分享的專案進入其他功能
C. 大腦對話會出現該使用者目前可以使用的全部功能按鈕
D. 以上都要在這一次裡能被檢查
E. Not yet defined
X. Other (please specify)

[Answer]: D

---

## Q4. 為什麼是現在做？

這題只問啟動原因，不改你已經寫下的規則。

A. 你這次明確要求補上 project owner、專案管理權限、分享，以及對話裡的功能按鈕
B. 現有角色還表達不出「擁有者可編輯、檢視者只看被分享的、系統管理員只看不改」
C. 要避免看到或改到別人的專案
D. 以上多項同時成立
E. Not yet defined
X. Other (please specify)

[Answer]: D

---

## Q5. 誰會在意這次變更，各自在意什麼？

這題用來畫利害關係人。沒有點名的人不會被寫進去。

A. 提出這次需求的人在意規則照你寫的落地；專案擁有者、檢視者、系統管理員在意各自看得到與改得到的範圍
B. 這輪只把提出需求的人算利害關係人
C. Not identified
D. None
X. Other (please specify)

[Answer]: A

---

## Q6. 誰決定這次做什麼、先做什麼？

你要求依現有角色特性建議誰能編輯、誰只能檢視。這題確認那個建議最後由誰拍板。

A. 由你決定範圍與優先序
B. 由你決定；現有角色特性只用來建議誰能編輯、誰只能檢視，建議仍要你同意才算數
C. Not yet defined
D. None
X. Other (please specify)

[Answer]: A

---

## Q7. 這次需要什麼回報方式？

這題問產品這次變更要怎麼跟你對齊，不是在問工作流程要不要換範圍。

A. 在這個對話裡確認即可，沒有另外的報告節奏
B. None
C. Not applicable
X. Other (please specify)

[Answer]: A

---

## Q8. 第一版明確不做什麼？

工作流程範圍已經選定為 classic（這份計畫叫 project-owner-access）。這題只問產品第一版不包含什麼。

A. 不做雲端 production 的權限、密鑰，也不做實際的雲端變更
B. 不改系統管理員「可看全部專案、不能編輯」以外的系統管理功能
C. 不在這一次重做部署、監控或 CI
D. 以上都不納入第一版
E. Not yet defined
X. Other (please specify)

[Answer]: A

---

## Assumption Confirmation

尚未確認、仍標成假設的項目：

- 誰影響範圍與優先序尚未識別。決策者已確認是提出這次需求的人。

A. Accept assumptions
B. Convert to follow-up questions

[Answer]: A. Accept assumptions
