# 技術堆疊

## 語言與執行環境

| 層 | 語言 | 執行 |
|---|---|---|
| Backend | Python | 3.12（Dockerfile `python:3.12-slim`；CI 3.12） |
| Frontend | TypeScript | Node 22（CI） |
| Schema | SQL | PostgreSQL 18＋pgvector |
| 部署 | YAML／shell | Docker Compose |

## 後端框架與函式庫（requirements.txt）

| 名稱 | 版本約束 | 用途 |
|---|---|---|
| fastapi | ==0.111.0 | HTTP API、OpenAPI |
| pydantic | ==2.13.4 | 模型 |
| uvicorn | 未釘選 | ASGI |
| sqlalchemy | 未釘選 | ORM |
| psycopg[binary] | 未釘選 | PostgreSQL 驅動 v3 |
| passlib[bcrypt]、bcrypt | 未釘選 | 密碼雜湊 |
| pyjwt | 未釘選 | JWT |
| python-dotenv | 未釘選 | 本機 .env |
| httpx | 未釘選 | HTTP 客戶端 |
| langgraph、langchain-core、langchain-anthropic、langchain-openai | 未釘選 | LLM |
| redis | 未釘選 | session |
| websockets | 未釘選 | WS |
| mcp | ==2.3.0 | MCP SDK |
| sse-starlette | ==3.0.3 | MCP SSE |
| mcp-types | ==2.3.0 | MCP 型別 |
| hypothesis | 未釘選 | 屬性測試 |
| openpyxl | ==3.1.5 | 估價表 |
| PyYAML | >=6.0 | YAML |
| boto3 | 未釘選 | AWS 目錄價 |
| checkov | ==3.4.3 | IaC 掃描 CLI |

沒有郵件函式庫（smtplib 以外的第三方如 sendgrid、aiosmtplib 都不在清單）。沒有 TOTP／WebAuthn 套件。

## 前端（package.json；lock 實際值）

| 名稱 | 版本 | 用途 |
|---|---|---|
| react／react-dom | 19.2.6 | UI |
| react-router-dom | 7.18.2 | 路由 |
| vite | 8.2.2 | 建置 |
| typescript | ~6.0.2 | 型別 |
| tailwindcss | ^4.3.0 | 樣式 |
| html2canvas、jspdf | 見 package.json | 匯出 |
| @playwright/test | ^1.56.0 | e2e |
| @axe-core/playwright | 4.13.0 | a11y |
| openapi-typescript | 7.13.0 | 由契約產 d.ts |
| eslint | ^10.3.0 | lint |

## 資料與基礎設施

- PostgreSQL 18＋pgvector（`pgvector/pgvector:pg18`）
- Redis（大腦 session；部署 compose 有 ACL 使用者）
- Ollama（本機 embedding 可選）
- nginx 在 frontend 映像內反向代理 `/api/`
- Cloudflare Tunnel（staging 對外）

## 身分相關設定變數

- `JWT_SECRET`、`APP_ENV`、`CLOUD360_BOOTSTRAP_ADMIN_PASSWORD`、`ALLOW_INSECURE_DEFAULT_USERS`、`ALLOW_INSECURE_DEFAULT_PERSONAS`、`CORS_ORIGINS`
- 沒有 `SMTP_*`、`MAIL_*`、`MFA_*`

## CI 工具鏈

GitHub Actions：Python 3.12、Node 22、Docker Buildx、真實 PostgreSQL service。自架 runner 跑 deploy.yml。
