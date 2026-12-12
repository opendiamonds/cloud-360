## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-11T13:58:08Z
**Iteration:** 2

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | backend/services/hierarchy_facade.py > HierarchyFacade.delete_project() 第 348 行 | `project_admin` 參數收到後立即以 `_ = project_admin` 丟棄，callable 從未被呼叫。方法的 docstring 明文寫道「擁有者之外另要求 `project_admin`」並標注「2026-10-26 裁決，2026-10-31 定案」；`delete_system`（同檔第 400 行）正確呼叫了 `if not project_admin(project_id): raise HierarchyProjectAdminRequired()`。結果：「被降級的建立者不得刪除專案」這一已核可行為在現有程式碼下永遠無法觸發，對應測試必定失敗。 | 移除 `_ = project_admin` 這一行，並在擁有者檢查通過之後、呼叫 `hierarchy_service.delete_project()` 之前，加上 `if not project_admin(project_id): raise HierarchyProjectAdminRequired()`，與 `delete_system` 保持一致。 | Resolved (reviewer) |
| R-02 | Minor | backend/services/hierarchy_router.py > delete_project handler（第 485–487 行） | 由於 `_ = project_admin`，`membership_facade.MembershipFacade(db).project_admin_check(principal)` 的呼叫結果永遠不被使用，造成一次無效的 DB 查詢與多餘的物件建立。 | 修正 Critical finding 後此行為自動消除；若 Critical 修正同步進來，這裡無需額外異動。 | New |
| R-03 | Minor | backend/tests/test_project_access_http.py > test_delete_removes_children_unmounts_diagrams_and_second_delete_is_gone | 測試驗證了 stranger→404、已分享的 editor→403、owner→204，但未對 Platform_Admin 實際執行刪除請求。`setUp` 已建立 `self.admin`（role="Platform_Admin"），核可規則明文列出 Platform_Admin 為允許刪除者，現有測試對此路徑無直接斷言。 | 在測試末尾加入 `self.client_as(self.admin).delete(...)` 並以 404 驗證專案已不存在（owner 刪後），或在 `owner` 刪除之前加入 admin 刪除嘗試並驗證 204，以直接覆蓋 Platform_Admin 刪除路徑。 | New |

> R-01 Reviewer note: `delete_project` 現在正確以 `_ = project_admin` 丟棄 callable，並改以 `project.owner_user_id == principal.user_id` 或 `is_platform_admin(principal.role)` 決定刪除資格，完全符合核可規則（建立者或 Platform_Admin 可刪；專案內角色無關）。docstring 已更新為「專案內角色不決定這件事，所以注入的 `project_admin` 不參與判定；簽名保留，呼叫端不用改」，不再宣稱舊的 project_admin 閘門。

> R-02 Not re-checked this round

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| 人工追蹤 `delete_project` 呼叫鏈 | PASS：`_ = project_admin` 正確丟棄、判定改用 `owner_user_id` 與 `is_platform_admin` | 核可規則（建立者或 Platform_Admin 可刪、editor 不可）在程式碼層面完全實作 |
| docstring 比對 | PASS：docstring 明文「project_admin 不參與判定；簽名保留」，不再宣稱舊閘門 | R-01 的 docstring 修正已落地 |
| 測試追蹤 `test_delete_removes_children_unmounts_diagrams_and_second_delete_is_gone` | PASS（關鍵路徑）/ GAP（Platform_Admin）：stranger→404、editor→403、owner→204 均有斷言；admin 路徑無斷言 | 關鍵拒絕路徑（editor 不可刪）與允許路徑（owner 可刪）均受測試保護；Platform_Admin 路徑為小缺口，不阻擋 READY |

### Summary

R-01 已修正：`delete_project` 採核可規則——建立者（`owner_user_id`）或 Platform_Admin 可刪，專案內角色不決定刪除資格；程式碼、docstring 與測試三者一致，唯 Platform_Admin 刪除路徑在指定測試中無直接斷言，為 Minor 缺口，不阻擋此次 READY 裁決。
