# 技術堆疊

版本取自已讀的 manifest、Dockerfile 與 CI。未釘版本的套件不臆測解析結果。

## 語言與執行環境

| 項目 | 版本 | 出處 |
|---|---|---|
| Python | 3.12 | `backend/Dockerfile` 的 `python:3.12-slim`；ci.yml backend job `python-version: '3.12'` |
| Node.js | 22 | ci.yml frontend job |
| TypeScript | ~6.0.2 | frontend/package.json |
| SQL | PostgreSQL 18 | `pgvector/pgvector:pg18` |

`mcp==2.3.0` 的註解寫明：Python 3.14 以上會要求較新的 Starlette，與目前 FastAPI 釘選衝突。映像與 CI 仍是 3.12。

## 框架

| 項目 | 版本 | 用途 |
|---|---|---|
| FastAPI | 0.111.0 | HTTP 與 WebSocket 掛載 |
| Pydantic | 2.13.4 | 請求與契約模型 |
| Uvicorn | 未釘 | 後端與 MCP bridge 的伺服器 |
| SQLAlchemy | 未釘 | ORM。連線字串指定 `postgresql+psycopg://` |
| psycopg | 未釘 | PostgreSQL 驅動 v3 |
| React | ^19.2.6 | UI |
| react-router-dom | ^7.18.2 | 路由 |
| Vite | ^8.0.12 | 開發與建置 |
| Tailwind CSS | ^4.3.0 | 樣式 |
| LangGraph、langchain-core、langchain-anthropic、langchain-openai | 未釘 | 架構、評核、成本建議的模型呼叫 |

## 資料與執行基礎設施

| 項目 | 版本或映像 | 用途 |
|---|---|---|
| PostgreSQL + pgvector | pg18 | 交易資料與記憶向量。`schema_rbac.sql` 第一句建立 `vector` extension |
| Redis | compose 服務，客戶端套件 `redis` 未釘 | session store |
| Ollama | deploy compose 服務 | 部署堆疊裡的本地模型行程 |
| Checkov | 3.4.3 | IaC 掃描 CLI |
| MCP SDK | 2.3.0 | 只在 mcp_bridge 行程 |
| openpyxl | 3.1.5 | 估價檔 |
| Playwright | ^1.56.0 | 前端 e2e，devDependency |
| hypothesis | 未釘 | 後端 property-based 測試 |
| ESLint | ^10.3.0 | 前端 lint |
| nginx | frontend 映像 | 部署時的靜態檔與反向代理 |
| cloudflared | deploy compose | 對外 tunnel |

JWT 使用 PyJWT，演算法 HS256。密碼使用 passlib 的 bcrypt。
