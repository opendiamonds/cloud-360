# 依賴

## 外部服務

| 依賴 | 消費者 | 失敗時 |
|---|---|---|
| PostgreSQL | backend、schema 初始化 | 啟動或請求失敗 |
| Redis | brain gateway、session store | 啟動缺 REDIS_* 會失敗；暫時不可達在握手以 1011 呈現 |
| OpenRouter | design／review／lens／cost advice／intent routing | LLM 路徑失敗；不影響登入 |
| n8n webhook | 架構圖 icons | 退回灰底佔位圖 |
| Ollama 或 fastembed | embedding_port | 記憶語意檢索受影響 |
| AWS／GCP／Azure 目錄價端點 | cost pricing_* | 建議價失敗，不回寫明細 |
| checkov CLI | IaC D2 | 僅掃描失敗 |
| claude CLI | 僅 APP_ENV=local 且 LLM_PROVIDER=claude-code | 本機可選 |
| Cloudflare | staging 對外 | 部署探測 |
| Kiwi TCMS | 人工／同步腳本 | 不在執行期請求路徑 |
| GitHub Actions | CI／deploy | 合併與部署 |

**沒有**郵件供應商、簡訊閘道、IdP、OAuth 提供者。登入不依賴外部 IdP。

## 內部套件邊

```
frontend SPA
  → HTTP /api/* 與 WS /api/brain/ws、/api/collab/ws
backend main.py
  → 各 router
user_router → auth、rbac、activity、membership_facade、memory_facade
brain_gateway → intent_routing、session_store、HierarchyFacade、注入的 MembershipFacade
hierarchy／membership／memory／requirement_field router → 各自 facade
cost／iac router → 各自 service
mcp_bridge → HTTP 回打 backend（獨立行程）
```

`main.py` 是對 `membership_facade` 的唯一靜態組裝點（大腦可見性注入）。

## 建置依賴

- frontend `npm run gen:types` 讀根目錄 `openapi.json`
- frontend `gen:ws-types` 讀 `ws-contract.json`
- `backend/scripts/gen_mcp_tools.py` 讀 openapi＋allowlist
- Docker backend 映像 `pip install -r requirements.txt`
- CI frontend `npm ci`

## 資料依賴（登入路徑）

`users.username` 唯一索引被登入、JWT sub、活動紀錄、分享搜尋、成員邀請、管理清單共用。改識別字會扇出到這些讀取點。

## 環境分離

本機 `backend/.env`／`frontend/.env`、CI `deploy/docker-compose.test.yml`、部署 `deploy/.env`（`render-env.sh`）三套不得混用。新增登入相關環境變數時，三套與 `validate_env_contract.py` 都要接上。
