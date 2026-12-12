## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-11T13:56:07Z
**Iteration:** 1

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | backend/services/hierarchy_facade.py > HierarchyFacade.delete_project() 第 348 行 | `project_admin` 參數收到後立即以 `_ = project_admin` 丟棄，callable 從未被呼叫。方法的 docstring 明文寫道「擁有者之外另要求 `project_admin`」並標注「2026-10-26 裁決，2026-10-31 定案」；`delete_system`（同檔第 400 行）正確呼叫了 `if not project_admin(project_id): raise HierarchyProjectAdminRequired()`。結果：「被降級的建立者不得刪除專案」這一已核可行為在現有程式碼下永遠無法觸發，對應測試必定失敗。 | 移除 `_ = project_admin` 這一行，並在擁有者檢查通過之後、呼叫 `hierarchy_service.delete_project()` 之前，加上 `if not project_admin(project_id): raise HierarchyProjectAdminRequired()`，與 `delete_system` 保持一致。 | New |
| R-02 | Minor | backend/services/hierarchy_router.py > delete_project handler（第 485–487 行） | 由於 `_ = project_admin`，`membership_facade.MembershipFacade(db).project_admin_check(principal)` 的呼叫結果永遠不被使用，造成一次無效的 DB 查詢與多餘的物件建立。 | 修正 Critical finding 後此行為自動消除；若 Critical 修正同步進來，這裡無需額外異動。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| 人工追蹤 `delete_project` 呼叫鏈 | FAIL：`project_admin` callable 未被呼叫 | 確認 Critical finding；`delete_system` 正確使用同一機制，對比可重現 |
| 設定規則逐一比對 | PASS：非管理員清單不重疊、管理員雙清單可重疊、Platform_Admin 不可建立或編輯但可刪除、刪除級聯系統成員分享且只解除掛載架構圖、分享不改變角色、不可見專案回應不含專案欄位、稽核不儲存密碼 | 八條已核可規則全部通過 |

### Summary

八條既定規則均通過，唯一缺陷是 `HierarchyFacade.delete_project()` 收到 `project_admin` callable 後以 `_ = project_admin` 靜默丟棄、從未呼叫，致使方法本身 docstring 與「合併前必修第 25 列」決議所描述的行為（被降級建立者不得刪除專案）在現有程式碼下完全無法測試驗證，而同一機制在 `delete_system` 中已正確實作，兩者不一致。
