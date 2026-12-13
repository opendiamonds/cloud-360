## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-product-lead-agent
**Date:** 2026-12-11T12:17:00Z
**Iteration:** 1

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | aidlc/spaces/default/intents/261211-project-owner-access/inception/requirements-analysis/requirements.md > FR1 專案擁有者 | `Project_Owner` 的 `role_permissions` 矩陣完全未定義。需求只說明 Project_Owner 可以建立與編輯專案，但沒有定義這個角色在所有 story（K1 view、K3 view/edit、A1 view/edit、A3 view、C1 view/edit、D1/D2/D3 view/edit、J3a/J3b view 等）的旗標。開發者無法據此寫入種子列（`rbac_seed_data.py`），FR5 也無法實作，因為大腦對話的功能按鈕集合由側欄可見功能決定，而側欄可見性取決於每個 story 的 view 旗標。若 Project_Owner 沒有 K1 view，他連大腦入口都進不去。若無完整矩陣，開發者只能猜測，必然要在後續階段再次確認，造成返工。 | 在 FR1 下新增一個明確的 role_permissions 矩陣，列出 Project_Owner 在每個現有 story 的 view、edit、review 旗標值；至少確認 K1（入口/大腦）、K2（已由 FR1 定義，可標示參照）、K3（成員管理）、A1、A3、C1、D1-D3、J3a/J3b。每個未明確的旗標補上「與哪個現有角色相同」或「false」的決定，不要留空白。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261211-project-owner-access/inception/requirements-analysis/requirements.md > FR3.1、FR3.2、FR3.3 | Platform_Admin 看到「他人建立且已分享給自己」的專案時，兩個清單規則互相衝突，無法判定應放哪一份。FR3.1 說 Platform_Admin 的「我的專案」顯示所有人的專案；FR3.2 說 Platform_Admin 的「共享專案」列出分享給他、且非他建立的專案；FR3.3 說同一專案只能出現在其中一個清單。若 User A 建立專案 Y 並分享給 Platform_Admin，依 FR3.1 Project Y 在「我的專案」，依 FR3.2 Project Y 也符合「共享專案」條件（已分享且非 Admin 建立），FR3.3 要求只出現一次但沒有說哪個優先。開發者遇到這個情況會有兩種實作，行為無法預期。現有驗收條件沒有覆蓋這個路徑（現有案例只測不曾被分享的他人專案）。 | 在 FR3 中新增一條明確的規則：當 Platform_Admin 是某專案的被分享對象（非建立者）時，該專案放入「我的專案」或「共享專案」哪一份，並說明理由（例如「Platform_Admin 因 FR3.1 的全專案可見，分享對其可見性無意義，故共享專案永遠為空」或「分享給 Admin 的專案仍放共享專案，不重複放我的專案」）。同步補上對應驗收案例。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261211-project-owner-access/inception/requirements-analysis/requirements.md > NFR4 Audit logging | 稽核紀錄只列出建立專案、拒絕 Platform_Admin 建立或編輯、分享、收回分享，沒有涵蓋一般授權拒絕事件（例如：使用者直接請求其無權存取的專案被拒）。安全基線 ADR-0006 要求 audit logging，但這種拒絕讀取的失敗嘗試在現有清單裡沒有對應項目，可能使稽核軌跡不完整。 | 決定是否把「對無可見性專案的讀取/寫入被拒」納入稽核紀錄；若不納入，在 NFR4 以一句話說明為何排除（例如「讀取拒絕由現有閘門統一紀錄，不另加條目」）以防後續階段再次詢問。 | New |
| R-04 | Minor | aidlc/spaces/default/intents/261211-project-owner-access/inception/requirements-analysis/requirements.md > FR4.3 與 FR4.9 | FR4.3（循序重複分享）說「再分享不新增第二筆，並告知已分享過」，明確定義了回應。FR4.9（並行雙重分享）只說「結果仍是一筆分享」，沒有說第二個並行請求收到什麼回應——靜默 2xx、409、還是 FR4.3 相同的「已分享」訊息。開發者可能做出兩種不一致的行為。 | 在 FR4.9 中補充「並行的後到請求回應行為應與 FR4.3 一致（已分享，1 筆）」，或說明它可靜默成功（200），使前後端實作有一致依據。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261211-project-owner-access/inception/requirements-analysis/requirements.md > FR5.3 與 FR6.2 | FR5.3 說「對話內容不能新增按鈕，也不能提高使用者的權限」，但 FR6.2 說「角色或分享變更在下一次請求生效」。若使用者在大腦對話連線期間其角色被變更（例如新增或移除一個功能的 view 權限），按鈕集合應何時更新（下一次頁面載入？對話開始時快照？WebSocket 重連時？）沒有定義。開發者需要做出架構決定。 | 在 FR5 下補充一句：按鈕集合何時刷新（例如「每次對話連線建立時依當下 /me 權限決定」），使前端實作有明確依據，不需自行推斷。 | New |

### 摘要

需求整體架構清晰，Q&A 追溯完整，現有角色矩陣的決策已有文件依據。主要阻擋項是兩個：新角色 `Project_Owner` 缺少完整的 story 權限矩陣（影響種子資料與 FR5 可見功能按鈕，無法實作），以及 Platform_Admin 在「我的專案」與「共享專案」之間的分類規則出現互相矛盾的情況（同一專案可能同時符合兩份清單條件），FR3.3 的唯一性規則沒有給出優先判定。這兩個問題補上後即可送往實作。
