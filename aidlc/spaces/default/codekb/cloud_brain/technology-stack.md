# 技術堆疊

版本取自已讀的 manifest、Dockerfile 與 CI。未釘版本的套件不臆測解析結果。

## 語言與執行環境

| 項目 | 版本 | 出處 |
|---|---|---|
| Python | 3.12 | `backend/Dockerfile`；ci.yml |
| Node.js | 22 | ci.yml frontend job |
| TypeScript | ~6.0.2 | frontend/package.json |
| SQL | PostgreSQL 18 | `pgvector/pgvector:pg18` |

## 框架

| 項目 | 版本 | 用途 |
|---|---|---|
| FastAPI | 0.111.0 | HTTP 與 WebSocket |
| Pydantic | 2.13.4 | 請求與契約模型 |
| SQLAlchemy | 未釘 | ORM |
| React | ^19.2.6 | UI |
| react-router-dom | ^7.18.2 | 路由 |
| Vite | ^8.0.12 | 開發與建置 |
| Tailwind CSS | ^4.3.0 | 樣式 |
| LangGraph／LangChain 系 | 未釘 | 架構、評核、成本建議 |

## 資料與執行基礎設施

| 項目 | 版本或映像 | 用途 |
|---|---|---|
| PostgreSQL + pgvector | pg18 | 交易資料、`project_shares`、記憶向量 |
| Redis | compose 服務 | session store |
| Checkov | 3.4.3 | IaC 掃描 |
| MCP SDK | 2.3.0 | 僅 mcp_bridge |
| Playwright | ^1.56.0 | 前端 e2e |
| hypothesis | 未釘 | 意圖路由／編排 PBT |
| ESLint | ^10.3.0 | 前端 lint |

JWT：PyJWT HS256。密碼：passlib bcrypt。
