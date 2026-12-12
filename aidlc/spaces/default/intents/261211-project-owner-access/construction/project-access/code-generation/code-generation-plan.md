# 程式產生計畫

## Summary

- Builds: 專案擁有者、我的專案與共享專案、分享與收回、刪除，以及對話裡的功能按鈕
- Touches: 授權種子、專案清單與刪除、分享與稽核的資料、專案畫面與對話入口
- Tests: 授權矩陣、HTTP 介面、畫面行為各 5 到 8 則，既有測試保持可通過

## Testing Contract

```json
{
  "version": 1,
  "methodology": "custom",
  "source": "team",
  "ordering": "先於 `backend/tests/test_diagram_builder_compound.py` 實作單元測試驗證 Hub-and-Spoke 幾何與 n8n 通訊，再進行前端 Toolbar 選單與對話串接。",
  "scope": "classic",
  "test_strategy": "standard",
  "project_type": "brownfield",
  "applicable_notes": [
    {
      "layer": "org",
      "text": "We treat tests as a first-class deliverable in every Bolt. Specific\nmethodology — TDD, BDD, ATDD, or classic test-after — is captured by the\ntesting-strategy stage when it ships.\n\nUntil then, our default per scope is:\n- `mvp`, `enterprise`, `feature`, `infra` → tests written alongside\n  code; minimum 80% line coverage; tests run in CI before merge.\n- `bugfix`, `security-patch` → regression test for the specific\n  bug/vulnerability; existing test suite must remain green.\n- `poc`, `refactor`, `workshop` → existing test suite remains green;\n  no new test floor required.\n\nAffirm a stricter posture in `team.md` if the team commits to one."
    },
    {
      "layer": "team",
      "text": "- **Methodology**: custom\n- **Ordering**: 先於 `backend/tests/test_diagram_builder_compound.py` 實作單元測試驗證 Hub-and-Spoke 幾何與 n8n 通訊，再進行前端 Toolbar 選單與對話串接。\n- **Coverage Target**: 維持 `org.md` 最低 80% line coverage 目標宣稱。\n- **變更護欄義務**:\n  - **A — 授權矩陣變更需 allow/deny 雙向測試**：任何 role_permissions seed 變更需雙向驗證。\n  - **B — HTTP 端點變更需 TestClient 測試**：斷言 status code 與 response_model。\n  - **C — 前端資料形狀變更需 e2e 斷言**：涉及前端展示之結構變更需 Playwright 驗證。\n  - **D — 混合雲專屬測試集**：新增 `backend/tests/test_diagram_builder_compound.py`，完整斷言三雲 XML 群組、Hub-and-Spoke 空間佈局、跨雲直角折線與協議標籤、以及 n8n compound 上行與 fallback 降級。"
    },
    {
      "layer": "project",
      "text": "**Property-based testing 為 hard constraint**（ADR-0006）。下列核心模組的測試必須包含 property-based 測試，不得只有 example-based：IaC generator、cost calculator、agent routing。其餘模組沿用 `org.md` 的預設門檻。"
    }
  ],
  "obligations": {
    "strategy": "standard",
    "strategy_volume": [
      "Five to eight tests per component.",
      "Unit tests plus integration tests for key boundaries.",
      "Add E2E, performance, or security tests when requirements demand them."
    ],
    "scope_floor": [
      "Keep the existing test suite green.",
      "This scope adds no extra new-test floor beyond the selected test strategy."
    ],
    "combination_rule": "Apply every selected-strategy obligation and every scope-floor obligation; neither replaces the other, and a targeted scope regression may add the narrowest necessary test type beyond the strategy default."
  },
  "plan_profile": {
    "methodology": "custom",
    "runner_step": "Verify the existing test runner/configuration and record the exact unit-scoped command.",
    "runner_ready_before_first_test": true,
    "testable_layers": [
      "Data model / database behavior",
      "Repository / data access",
      "Business logic",
      "API / endpoint",
      "Frontend behavior"
    ],
    "steps": [
      "Project structure and production configuration skeleton.",
      "Verify the existing test runner/configuration and record the exact unit-scoped command.",
      "Custom ordering - 先於 `backend/tests/test_diagram_builder_compound.py` 實作單元測試驗證 Hub-and-Spoke 幾何與 n8n 通訊，再進行前端 Toolbar 選單與對話串接。",
      "Implementation and tests - preserve that exact ordering; do not convert it to layer-local TDD.",
      "Environment/build configuration.",
      "Documentation and traceability."
    ]
  },
  "input_sha256": "sha256:4ae716c33d9f826d906070af5ba2d9a01dbcda09cee3b6ad640e58391eb258fc",
  "contract_sha256": "sha256:4b456e19fa13660c317d20c5d14d60b7ea6775956e39000e4a18cacfb8b554a6"
}
```

## 步驟

順序依 Testing Contract：先確認既有測試能跑，再實作並補測試。不改成先寫失敗測試。團隊順序裡的架構圖幾何測試不適用本單元，因為這次不改架構圖幾何。

- [x] Step 1. 確認不新增執行依賴、不新增對外入口、不新增登入方式。沿用現有應用。對應 US1.1。
- [x] Step 2. 確認既有測試命令可執行，並把本單元的命令寫進 `unit-test-instructions.md`。命令見該檔。
- [x] Step 3. 在既有結構描述補上分享與稽核。刪除專案時一併移除系統、成員與分享，架構圖只解除掛載。對應 US3.2。
- [x] Step 4. 新增 Project_Owner。可編輯角色維持可建立、可編輯。平台管理員改為不能建立、不能編輯，仍可看全部並可刪除。每個改到的權限儲存格都有允許與拒絕。對應 US1.1、US1.2、US1.3。
- [x] Step 5. 可見範圍：非平台管理員的我的專案是自己建立的，共享專案是分享給自己且非自己建立的。平台管理員的我的專案是全部，共享專案是分享給他且非他建立的，兩邊可同時出現。直接讀取看不到的專案不含內容。對應 US1.1、US1.3、US1.4、US1.5。
- [x] Step 6. 分享與收回：可編輯且看得到的人可分享；平台管理員不可。同一人只一筆。不能分享給自己或不存在的帳號。收回後下一筆請求生效。對應 US2.1、US2.2、US2.3、US2.4。
- [x] Step 7. 建立專案時寫入建立者，並在同一筆操作寫入 project_admin 成員。連續建立只留一個專案。對應 US1.1、US2.5。
- [x] Step 8. 刪除只限建立者與平台管理員。確認後才刪。失敗則全部留下。再次刪除表示已不存在。對應 US3.1、US3.2、US3.3。
- [x] Step 9. 稽核寫入建立、拒絕平台管理員的建立或編輯、新的分享、收回、刪除。不含密碼或雲端憑證。對應 US2.4、US3.3。
- [x] Step 10. HTTP：我的專案、共享專案、分享、收回、刪除。未登入拒絕。沒有檢視權不是空清單。狀態與契約一致。對應 US1.4、US1.5、US2.1、US3.1。
- [x] Step 11. 畫面：共享專案清單、空狀態與失敗狀態分開、分享、收回確認、刪除確認、鍵盤可操作。名稱照實顯示。對應 US1.4、US3.3。
- [x] Step 12. 對話按鈕等於側欄目前看得到的功能，一顆一個。對話不能加按鈕。沒有可見專案時說明，且不載入他人專案。對應 US4.1、US4.2。
- [x] Step 13. 部署須知若資料結構有變，同步既有部署說明。不新增部署檔。
- [x] Step 14. 對照故事與規則，寫本階段的追溯。不在這一步寫 TCMS 案例。

## 故事對照

| 故事 | 步驟 |
|---|---|
| US1.1 | Step 4, Step 5, Step 7 |
| US1.2 | Step 4, Step 5 |
| US1.3 | Step 4, Step 5 |
| US1.4 | Step 5, Step 10, Step 11 |
| US1.5 | Step 5, Step 10 |
| US2.1 | Step 6, Step 10 |
| US2.2 | Step 6 |
| US2.3 | Step 6 |
| US2.4 | Step 6, Step 9 |
| US2.5 | Step 7 |
| US3.1 | Step 8, Step 10 |
| US3.2 | Step 3, Step 8 |
| US3.3 | Step 8, Step 9, Step 11 |
| US4.1 | Step 12 |
| US4.2 | Step 12 |
