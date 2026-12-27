# 效能測試指示

NFR 效能目標存在，本階段要量。量測點是應用收到請求到送出回應，不含瀏覽器到主機的網路。外部身分等待另計。計畫沒有後續 `performance-validation`，不得把本機可量的目標標成延後成功。

上游：`construction/email-mfa-auth/nfr-requirements/performance-requirements.md`、`nfr-design/performance-design.md`。

## 目標

| 編號 | 目標 | 條件 |
|---|---|---|
| NFR8.3 | 本機核對挑戰拒絕、`/me`、未完成第二因子拒絕的伺服器處理時間 p95 ≤ 300 ms | 20 個同時進行的探測 |
| NFR8.4 | 需轉送外部身分或寄信的路徑 p95 ≤ 3 s，或外部逾時後明確失敗 | 本機 stub 路徑；外部呼叫上界 5 s |
| NFR8.6 | 同時進行的登入或探測不超過 20 個時仍守住 NFR8.3 | 本機 20 併發 |
| NFR8.14 | 外部呼叫 5 秒未回即失敗 | `EXTERNAL_TIMEOUT_SEC == 5.0` |

## 本機量測指令

對已啟動的後端 `http://127.0.0.1:8020`：

1. 以 bootstrap `admin`／`admin123` 取得完整 JWT（本機豁免）。
2. 20 併發打 `GET /api/auth/me`（帶 Bearer）。
3. 20 併發打 `GET /api/auth/me`（帶無效挑戰識別當 Bearer），預期拒絕。
4. 計算各組 p95。通過：兩組 p95 皆 ≤ 300 ms，且拒絕組沒有 200。

登入路徑（本機 stub，不連真實 Supabase）：

```bash
# 對本機後端連續送出登入，記錄伺服器處理時間；stub 下應遠低於 3 s
```

5 秒逾時上界由 `backend/tests/test_email_mfa_identity.py` 的 `test_external_timeout_is_five_seconds` 判定。

## 畫面狀態

NFR3.2／NFR3.3／NFR3.4 以登入頁文字、錯誤文案與鍵盤可操作性判定；登入 e2e 與 `LoginPage.tsx` 為證據。失敗不得顯示成已寄出或已登入。

## 不做

不加 k6 叢集、不加新快取層。超過 20 併發或 2000 使用者列不在這次範圍。
