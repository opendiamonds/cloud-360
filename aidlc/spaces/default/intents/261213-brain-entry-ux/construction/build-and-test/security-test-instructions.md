# Security Test Instructions — 261213-brain-entry-ux

## 本階段執行的安全相關驗證

沿用既有 RBAC／分享可見性測試，不另開 SAST／DAST：

```bash
cd backend && .venv/bin/python -m unittest tests.test_hierarchy_shared_project -v
```

並確認：

- 推薦／入口目錄不含專案管理／系統管理（`test_brain_entry_recommend`）
- 無 C1 等權限時不得推薦對應服務（deny）
- `validate_repo_contract.py`（禁 secrets／prod 路徑）

## 非本階段

- 完整 SAST／DAST／滲透：**N/A**（無新對外連出；ADR-0006 Encryption N/A）
- 真實登入回歸套件：留待本機／CI 既有閘門

上游：`requirements.md` ADR-0006 四面向、`code-summary.md`。
