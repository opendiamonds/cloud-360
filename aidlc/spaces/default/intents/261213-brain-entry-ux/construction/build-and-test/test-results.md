# Test Results — 261213-brain-entry-ux

## Build

| Check | Result | Evidence |
|---|---|---|
| `npx tsc -b` | success（exit 0） | Build and Test 本輪重跑 |
| `npm run lint` | success（0 errors, 3 pre-existing warnings） | 同上 |
| `npm run check:ws-types` | success | 同上 |
| `npm run check:types` | success | 同上 |
| `npx vite build` | success（`frontend/dist/index.html`） | 品質代理／本輪 |
| `validate_repo_contract.py` | success | 本輪 |
| `validate_env_contract.py` | success | 本輪 |

## Tests

| Suite | Total | Passed | Failed | Skipped | Evidence |
|---|---|---|---|---|---|
| Backend unit-scoped（recommend／hierarchy／gateway／ws） | 91 | 91 | 0 | 0 | `/tmp/bt_unit.log`：Ran 91 in 6.468s OK |
| Backend `unittest discover` | 1771 | 1771 | 0 | 0 | `/tmp/bt_discover.log`：Ran 1771 in 113.627s OK |
| Playwright `brain-entry-ux.spec.ts` | 8 | 8 | 0 | 0 | `/tmp/bt_pw1.log` |
| Playwright related（entry-page／object-picker／project-access／a11y 等） | 140 | 140 | 0 | 0 | `/tmp/bt_pw2.log`（含上列 8） |

## Failure details

無。

## Coverage

本 repo 無 coverage.py 閘門；Minimal + bugfix 以二元通過／失敗為準（team Testing Posture）。Hypothesis PBT 含於 `test_brain_entry_recommend`。

## Target Verification Matrix（定稿）

| Target ID | Source | Expected | Actual | Evidence | Owning Stage | Verdict |
|---|---|---|---|---|---|---|
| BT-NFR-MEAS-01 | Testing Contract／無獨立 NFR 數值門檻 | 無適用可量測數值目標 | 盤點後無適用列 | `code-generation-plan.md` Testing Contract；nfr-* stages 未產出 | build-and-test | N/A |
| BT-FR-REG-01 | requirements FR1–FR4 + unit-test-instructions | 單元範圍後端＋Playwright 回歸綠燈 | 91 + 8（含於 140）全過 | `/tmp/bt_unit.log`、`/tmp/bt_pw1.log` | build-and-test | Met |
| BT-SUITE-01 | org／team bugfix floor | 既有 suite 維持綠燈 | discover 1771 OK | `/tmp/bt_discover.log` | build-and-test | Met |
| BT-PBT-01 | ADR-0006／NFR3 | routing／推薦純函式含 PBT | `RecommendPropertyTest` 通過 | `tests.test_brain_entry_recommend` | build-and-test | Met |
| BT-CONTRACT-01 | repo／env contract | 兩支驗證腳本通過 | passed | scripts 輸出 | build-and-test | Met |

## Loop-Back Log

（無）
