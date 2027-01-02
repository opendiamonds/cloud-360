# 日誌查詢（ELK）

開發人員在 Kibana 查 staging 的應用程式日誌，不必登入主機。

```text
staging 主機                                 日誌主機（既有 ELK）
容器 stdout／stderr → Filebeat ──HTTPS──▶ Elasticsearch ◀── Kibana ◀── 開發人員
                      （先遮蔽權杖）         （保留 14 天）
```

- 收集程式由 `deploy.yml` 的 `ship-logs` 在網站部署成功後安裝與更新，不需要登入主機。日誌主機故障不影響網站，也不會觸發回滾，只會在該次部署留下警告。
- 收集 `backend`、`frontend`、`mcp-bridge`、`cloudflared`、`redis`、`ollama`。**不收 `db`**：PostgreSQL 的錯誤日誌會帶出 SQL 內容。
- 網址裡的權杖、Bearer、JWT、`sk-` 金鑰在離開 staging 前遮蔽。遮蔽靠樣式比對，不保證抓到所有機密，程式仍不得把機密寫進日誌。
- 本機開發不送日誌，直接看終端機。

## 憑證如何保護

| 風險 | 做法 |
|---|---|
| 有人在自己的分支改 workflow 讀出憑證 | 憑證放在 `staging-logs` 環境，只有 `ut` 分支能使用 |
| 部署紀錄公開可見 | 網址、指紋與密碼都是 secret，主機位址另外遮蔽 |
| 憑證外洩 | 收集帳號只能新增日誌，不能讀、改、刪；ELK 防火牆只允許 staging 連入 |
| 傳輸被竊聽或冒充 | 只接受 HTTPS，並以 CA 指紋驗證伺服器 |
| 第三方 action 被竄改 | `deploy.yml` 的 action 全部固定到 commit |

環境的限制以「誰能把程式合併進 `ut`」為前提，所以 `ut` 應要求至少一人審查。
同一台主機上的其他 workflow 若被竄改，仍可能從執行中的容器取得憑證，因此外部 PR 的 workflow 一律要先經人核准。

## 第一次設定

需求：Elasticsearch 8.14 以上，已開啟 HTTPS 與登入；日誌主機的 9200 只允許 staging 連入。

1. 在 GitHub 的 Settings → Environments 建立 `staging-logs`，Deployment branches 選 **Selected branches**，只加 `ut`。
   **必須先做這一步**：環境不存在時 GitHub 會自動建立一個沒有限制的。
2. 把 `setup-elk.sh` 複製到日誌主機執行，輸入 `elastic` 密碼：

   ```bash
   ./setup-elk.sh https://<日誌主機>:9200 http://<日誌主機>:5601
   ```

   它只新增或更新 `cloud360` 開頭的項目，不動其他系統的資料。可重跑；要改保留天數就在最後加上天數。
3. 把腳本印出的值填進 `staging-logs` 環境。不要填在 repo 層級。

   | 放在 | 名稱 |
   |---|---|
   | Environment secrets | `LOG_ES_URL`、`LOG_ES_CA_FINGERPRINT`、`LOG_SHIPPER_PASSWORD` |
   | Environment variables | `LOG_STACK_VERSION` |
4. 在 repo 層級的 Variables 新增 `LOG_SHIPPING_ENABLED`，值為 `true`。沒有這個值就不會送日誌。
5. 執行一次部署（合併 PR，或手動執行 Deploy workflow）。第一次部署會重建全部容器（含資料庫），網站會短暫中斷。

## 查詢

用 `cloud360_reader` 登入 Kibana，開 `/s/cloud360/app/discover`。這個帳號唯讀，只看得到 Cloud-360 的日誌。
要改用個人帳號時，由 ELK 管理員建立帳號並給 `cloud360_reader` 角色。

| 想查什麼 | 查詢 |
|---|---|
| 註冊與登入紀錄 | `auth.action: *` |
| 送出註冊／完成信箱驗證 | `auth.action: ("signup_requested" or "email_verified")` |
| 後端錯誤 | `service.name: "backend" and log.level: "ERROR"` |
| API 失敗 | `http.status >= 500` |
| 某支 API | `url.path: "/api/auth/register"` |

## 維護

- **升級 ELK**：先升日誌主機，再改 `LOG_STACK_VERSION` 並重新部署。收集程式不得比 Elasticsearch 新。
- **更換收集程式密碼**（建議每 90 天，或有維護者離開時）：在 Kibana 改 `cloud360_shipper` 的密碼，更新 `LOG_SHIPPER_PASSWORD`，再重新部署。
- **日誌主機斷線**：恢復後會自動補送；斷太久、Docker 已輪替掉的日誌補不回來。
- **停用**：移除 `LOG_SHIPPING_ENABLED` 只會停止更新，已在執行的收集程式會繼續送。要立刻停止，在 Kibana 停用 `cloud360_shipper` 帳號。
