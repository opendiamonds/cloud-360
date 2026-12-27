# 設計系統對照 — 信箱註冊與雙因子登入

上游：`mockups.md`、`interaction-spec.md`、`stories.md`、`team-practices.md`。
對照現行 `frontend/src/pages/LoginPage.tsx`。

## 原則

不新開登入品牌。沿用現行登入頁的深色底、玻璃卡片、圓角與藍紫主按鈕。這次只加欄位、步驟與狀態，不換殼。

## Token／class 對照

| 用途 | 採用（現行登入頁已有） | 不採用 |
|---|---|---|
| 頁面底 | `bg-slate-900`、模糊色塊 | 改成淺色後台殼 |
| 卡片 | `bg-white/5 backdrop-blur-2xl border-white/10 rounded-[2.5rem]` | 新卡片元件庫 |
| 標籤 | `text-xs font-bold text-slate-300 tracking-wider uppercase` | 只靠 placeholder |
| 輸入 | `bg-slate-800/50 border-slate-700 text-white rounded-2xl` | 新 input 套件 |
| 主按鈕 | `from-blue-600 to-indigo-600 rounded-2xl` | 新主色 |
| Google 按鈕 | 同卡片內全寬次要按鈕，文字「使用 Google 登入」 | 另開品牌落地頁 |
| 錯誤 | `bg-red-500/10 border-red-500/20 text-red-300` 加文字 | 只改框線顏色 |
| 載入 | 主按鈕內轉圈、`disabled:opacity-50` | 全頁遮罩 |
| 連結列 | 卡片底部 `text-xs text-slate-400` | 新頁尾導覽 |

## 元件映射

| 畫面元件 | 現行對應 | 這次增量 |
|---|---|---|
| 登入欄 | 原「帳號」輸入 | 改標「信箱」；另以文字入口展開舊 username 欄 |
| 註冊欄 | username、密碼、確認密碼、申請角色 | 新增信箱欄 |
| 第二因子 | 無 | 同卡片六位數欄 |
| 恢復碼 | 無 | 同卡片列表＋勾選 |
| 等待核准 | `WaitingApprovalPage` | 沿用，不重畫 |
| 側欄顯示名 | `Sidebar` 用 username | 維持 username |

## 響應式

窄螢幕維持單欄卡片、`max-h-[95vh] overflow-y-auto`、輸入與按鈕維持現行高度（Q6＝A）。不改滿版、不加底部固定列。
