# 單元依賴

上游：`components.md`、`decisions.md`、`requirements.md`、`stories.md`。
只有一個單元，沒有指向其他單元的依賴。

```yaml
units:
  - name: email-mfa-auth
    depends_on: []
```

## 整合點

沒有單元之間的介面。登入卡、業務 HTTP、大腦與協作連線都在 `email-mfa-auth` 裡，對外仍走現行 HTTP 與 WebSocket。完整登入仍認 Cloud-360 JWT。瀏覽器不直連 Supabase。

## 可平行的單元

沒有。圖上只有一個節點，所以沒有第二種拓撲順序。沒有依賴的單元本來可以並行；這次沒有第二個單元可標。
