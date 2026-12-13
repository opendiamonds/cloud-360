# 驗證關卡與 TCMS 同步報告 — 261213-brain-entry-ux

> **狀態：驗證通過，同步待核准後執行。** 關卡呈現 dry-run／套件狀態如下。

## 1. 覆蓋摘要

| 桶 | 數量 |
|---|---|
| 已自動化 | 12 |
| 本 stage 新寫腳本 | 0 |
| 只能手動 | 2 |
| Open item | 0 |

## 2. 機械檢查（`tcms_validate.py`）

| 對象 | 結果 |
|---|---|
| `manual-test-cases.md`（2 案） | ERROR 0、WARN 0 |
| `frontend/tests/e2e/brain-entry-ux.spec.ts`（8 案） | ERROR 0、WARN 0（修訂導頁 `@step` 證據後全過） |

指令：

```bash
python3 scripts/tcms_validate.py --file aidlc/spaces/default/intents/261213-brain-entry-ux/construction/tcms-test-cases/manual-test-cases.md
python3 scripts/tcms_validate.py --spec frontend/tests/e2e/brain-entry-ux.spec.ts
```

## 3. 語意審查（第 2 層）

| 檢查點 | M-1 推薦 | M-2 入口交辦 |
|---|---|---|
| 目的指向真失敗模式 | 通過（糊塗反問無引導） | 通過（點卡不交辦／先糊塗反問） |
| 回歸背景含症狀／逐字／自動化為何沒抓到 | 通過（LLM／mock 盲區） | 通過 |
| 外人可執行步驟 | 通過（staging＋費用註記） | 通過 |
| 受測介面涵蓋實際碰到的面 | 通過（login、`/`、外部 LLM） | 通過（login、`/`、工作項） |
| 通過條件二元 | 通過 | 通過 |
| 與自動化重複 | 通過（明確限真實 LLM／staging） | 通過 |

## 4. 突變

見 `automation-test-plan.md` §3：`MAX_RECOMMENDATIONS=99` → `test_limit_is_clamped_to_three` FAIL（6!=3）；還原後 OK。

## 5. 同步預覽

### 5.1 手動

```bash
python3 scripts/tcms_sync.py --file aidlc/spaces/default/intents/261213-brain-entry-ux/construction/tcms-test-cases/manual-test-cases.md --dry-run
```

解析層：2 案、plan=`Cloud-360 大腦入口 UX（手動）`、P1。

判定層：若環境缺 `tcms-api` 或 TCMS 不可達，dry-run 無法完成登入比對——**核准後**在可連 `tcms.danniel.cc` 且已 `pip install tcms-api` 的環境重跑 dry-run，再去掉 `--dry-run` 寫入。預期（依標題推斷，非工具判定）：新增 plan 1、新增案例 2、更新 0。

### 5.2 自動化

Playwright 由 CI `ui-regression` junit plugin 回寫；本 stage 不手寫 TCMS 描述。後端 unittest 仍不進 TCMS（既有工具鏈邊界）。

## 6. 核准後動作清單

1. 重跑 §5.1 dry-run，把「將新增／將更新」貼回本節。
2. `python3 scripts/tcms_sync.py --file …/manual-test-cases.md`（無 dry-run）。
3. 記錄 plan id 與案例 id。
