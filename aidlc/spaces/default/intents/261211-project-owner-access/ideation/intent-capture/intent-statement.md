# Intent Statement

## Problem Statement

這次要解決的問題是：缺少 project owner，無法把專案的建立與編輯交給專案擁有者。[Q1]

提出需求時一併寫明的能力是：新增 project owner 與專案管理；專案管理有創建、編輯、檢視三個權限；檢視只能用被分享的專案去使用其他功能；每個 project owner 只能看到自己建的或被分享的專案；專案檢視者只能看到被分享的專案；系統 admin 看得到所有人的專案，但是不能編輯；依目前角色特性建議哪些角色可以編輯專案、哪些只可以檢視；新增專案分享；大腦對話時出現該使用者可以使用的所有功能按鈕。[desc]

## Target Customer

這次的對象是下面三種人。[Q2]

- 專案擁有者：只能處理自己建立的，以及被分享給自己的專案。[Q2]
- 只能檢視的人：只能透過被分享的專案使用其他功能。[Q2]
- 系統管理員：看得到所有人的專案，但不能編輯。[Q2]

## Success Metrics

這一次裡，下面三件事都要能被檢查。[Q3]

- 三種人看到的專案範圍符合提出需求時寫的規則，而且系統管理員不能編輯。[Q3]
- 專案可以分享；只能檢視的人只能從被分享的專案進入其他功能。[Q3]
- 大腦對話會出現該使用者目前可以使用的全部功能按鈕。[Q3]

## Initiative Trigger

下面幾項同時成立。[Q4]

- 提出需求的人這次明確要求補上 project owner、專案管理權限、分享，以及對話裡的功能按鈕。[Q4]
- 現有角色還表達不出「擁有者可編輯、檢視者只看被分享的、系統管理員只看不改」。[Q4]
- 要避免看到或改到別人的專案。[Q4]

## Initial Scope Signal

- Workflow-selected scope：`classic`。計畫名稱是 project-owner-access，只用於這一件工作。[scope]
- User-confirmed product boundary：第一版不做雲端 production 的權限、密鑰，也不做實際的雲端變更。[Q8]
- 專案既有範圍外項目包含雲端供應商 production 環境、production credentials、environment-specific secrets、direct production IaC、destructive cloud operations、native iOS/Android app，除非經新 ADR 核可。[memory:M4]
- 這次變更涉及權限矩陣。安全基線的 IAM、encryption、network exposure、audit logging 維持 hard constraint；權限矩陣變更要在後續階段產出裡明列安全影響與處置。[memory:M1][memory:M2]
- role_permissions seed 若有變更，測試要做 allow/deny 雙向驗證。[memory:M5]

## Assumptions & Open Questions

- 誰影響範圍與優先序尚未識別。決策者已確認是提出這次需求的人。[assumption]
