# ADR 0027: staging 應用程式日誌送往既有 ELK

- Status: Proposed
- Date: 2027-01-02
- Supersedes: 無
- Amends: 無

### Context

應用程式日誌只存在 staging 主機（`192.168.10.10`）的 Docker 日誌檔，重建容器就消失。該主機只能經 CI/CD 更新，不開放人員登入，因此開發人員查不到日誌。內網另一台主機已有一套 ELK。

### Decision

1. 以 Filebeat 讀取 staging 容器的 stdout／stderr，經 HTTPS 送往該主機的 Elasticsearch，開發人員在 Kibana 查詢。
2. Filebeat 由 `deploy.yml` 在網站部署成功後安裝。失敗只留下警告，不讓部署失敗，也不觸發回滾。
3. ELK 上只新增 `cloud360` 專用的空間、資料流、角色與帳號，預設保留 14 天。
4. 本機開發不送日誌。
5. ELK 的連線資訊放在 GitHub 的 `staging-logs` 環境，只有 `ut` 分支能使用，且只有獨立的 `ship-logs` job 拿得到。repo 是公開的，因此位址也視為機密並在部署紀錄中遮蔽。

安全面向（ADR-0006）：

| 面向 | 處置 |
|---|---|
| IAM | 收集帳號只能新增日誌；開發人員帳號唯讀，且只限 Cloud-360 的日誌 |
| Encryption | 只接受 HTTPS，並以 CA 指紋驗證伺服器 |
| Network exposure | 只需 staging 連到日誌主機的 9200；staging 不新增對外連接埠 |
| Audit logging | 登入稽核事件可在 Kibana 查詢；資料庫的 `auth_audit_events` 仍是正式紀錄 |

### Consequences

- 開發人員不必登入 staging 主機，重新部署後仍查得到舊日誌。
- 遮蔽靠樣式比對，不保證抓到所有機密；程式仍不得把機密寫進日誌。
- 不收資料庫日誌，因為會帶出 SQL 內容；查資料庫問題仍須由主機管理者處理。
- 環境限制的強度取決於 `ut` 的審查要求，以及外部 PR 的 workflow 是否須先經核准。
- 收集程式以 root 唯讀讀取主機的容器日誌目錄，因此也讀得到其他專案的日誌檔，但只送出 `cloud360-` 服務的內容。

### Alternatives Rejected

- **連線資訊放在 repo 層級的 secrets**：任何有寫入權限的人在自己的分支改 workflow 就能讀出。
- **另建一套 Elasticsearch＋Kibana**：已有可用的 ELK，重複建置只增加維護成本。
- **應用程式直接把日誌送往 Elasticsearch**：日誌主機故障會影響應用程式，也收不到 nginx、Redis 等服務的日誌。
- **Docker 的 syslog／gelf 日誌驅動**：傳輸中斷時容易遺失日誌，也無法在離開主機前遮蔽機密。
- **開放開發人員登入 staging 主機**：違反該主機只經 CI/CD 更新的原則。
