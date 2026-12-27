# 互動規格 — 信箱註冊與雙因子登入

上游：`mockups.md`、`stories.md`、`requirements.md`。
作答：Q1–Q6＝A。元件格式依 component-spec-template。

## 全域

| 原則 | 行為 |
|---|---|
| 同一卡片換步 | 登入、註冊、驗證提示、第二因子、忘記密碼、舊帳號精靈都在現行登入卡片內切換，不開新品牌頁 |
| 未完成第二因子 | 不進入業務畫面，不建立可呼叫業務的完整登入狀態 |
| 錯誤不只靠顏色 | 錯誤必有文字 |
| 送出中 | 主按鈕 busy、不可重送 |

---

## LoginCard

| Field | Value |
|---|---|
| Component | LoginCard |
| Description | 現行登入玻璃卡片，承載 S1–S9 |
| Category | layout |

### States

| State | Description | Trigger |
|---|---|---|
| login | 信箱＋密碼＋Google | 開啟 `/login` |
| register | 註冊欄位 | 點「立即註冊」 |
| verify-mail | 請至信箱驗證 | 註冊送出成功 |
| mfa | 六位數或恢復碼 | 第一因子通過 |
| enroll | 綁定驗證器 | 尚未啟用第二因子 |
| recovery-show | 展示恢復碼 | 綁定成功 |
| bind-legacy | 舊帳號三步精靈 | username 登入成功且尚未完成綁定 |
| forgot | 忘記密碼 | 點「忘記密碼」 |
| loading | 主按鈕轉圈 | 送出中 |
| error | 卡片上方錯誤文字 | 請求失敗或驗證失敗 |

### Accessibility

| Requirement | Implementation |
|---|---|
| 標題 | 每步一個 `h1`／`h2`，步驟改變時更新 |
| 鍵盤 | Tab 順序由上而下；Enter 送出 |
| 焦點 | 換步後焦點移到該步第一個欄位或標題 |
| 即時狀態 | 錯誤與「請至信箱驗證」用 `aria-live="polite"` |

---

## MfaChallenge

| Field | Value |
|---|---|
| Component | MfaChallenge |
| Description | 第二因子六位數或恢復碼 |
| Category | input |

### States

| State | Description | Trigger |
|---|---|---|
| totp | 六位數欄 | 預設 |
| recovery | 單枚恢復碼 | 點「改用恢復碼」 |
| invalid | 欄下錯誤，可重試 | 錯誤或過期碼 |
| expired | 回登入第一步 | 挑戰逾時 |

### Accessibility

| Requirement | Implementation |
|---|---|
| 標籤 | 可見「驗證碼」標籤，不只 placeholder |
| 輸入 | `inputmode="numeric"`、`autocomplete="one-time-code"` |
| 錯誤 | 文字關聯到欄位 `aria-describedby` |

---

## RecoveryCodesPanel

| Field | Value |
|---|---|
| Component | RecoveryCodesPanel |
| Description | 只展示一次的恢復碼清單 |
| Category | display |

### States

| State | Description | Trigger |
|---|---|---|
| shown | 列出全部碼 | 綁定成功 |
| unacked | 繼續按鈕不可用 | 尚未勾選已保存 |
| acked | 可繼續 | 勾選「我已保存這些恢復碼」 |

### Accessibility

| Requirement | Implementation |
|---|---|
| 清單 | 使用列表，碼用等寬字 |
| 勾選 | 可見標籤，鍵盤可勾 |
| 警告 | 「離開後無法再看到這些碼」以文字呈現 |

---

## LegacyBindWizard

| Field | Value |
|---|---|
| Component | LegacyBindWizard |
| Description | 舊帳號三步綁定 |
| Category | navigation |

### States

| State | Description | Trigger |
|---|---|---|
| step-1 | 填信箱 | username 登入成功 |
| step-2 | 等待驗證信 | 信箱送出成功 |
| step-3 | 綁定驗證器 | 信箱已驗證 |
| blocked | 不可進入產品 | 任一步未完成 |

進度文字「步驟 n／3」。窄螢幕維持單欄。
