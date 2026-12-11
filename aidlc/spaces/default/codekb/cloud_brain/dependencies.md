# 依賴

## 外部依賴

後端宣告在 `backend/requirements.txt`。

精確釘選：`fastapi==0.111.0`、`pydantic==2.13.4`、`openpyxl==3.1.5`、`checkov==3.4.3`、`mcp==2.3.0`。檔案後段還把 mcp 的傳遞依賴 `sse-starlette` 與 `mcp-types` 釘在掃描當下的註解裡，理由是 bridge 的 SSE 行為由 `sse-starlette` 提供。

未釘版本、由每次安裝解析：`uvicorn`、`httpx`、`python-dotenv`、`sqlalchemy`、`psycopg[binary]`、`passlib[bcrypt]`、`bcrypt`、`pyjwt`、`langgraph`、`langchain-core`、`langchain-anthropic`、`langchain-openai`、`hypothesis`、`PyYAML`、`boto3`、`redis`、`websockets`。

前端執行依賴：`react`、`react-dom`、`react-router-dom`、`html2canvas`、`jspdf`。開發依賴含 Vite、TypeScript、ESLint、Tailwind 4、Playwright、openapi-typescript 7.13.0。鎖檔是 `frontend/package-lock.json`。

部署映像：`pgvector/pgvector:pg18`、`python:3.12-slim`、frontend nginx 映像、cloudflared、ollama、redis。本機輔助 compose 另有 `adminer:latest`。

## 內部依賴

呼叫方向以組合根 `main.py` 為準。

- `main.py` 掛上 architecture、auth、collab、cost、hierarchy、membership、memory、requirements、iac、brain。它是唯一 import `membership_facade` 再交給大腦的地方。
- `hierarchy_facade` 不 import membership。router 把 `project_visibility` 與 `project_admin` 閉包傳進去。
- `membership_facade` 在建立專案時呼叫 `HierarchyFacade.create_project_nocommit`，然後自己寫成員列。
- `brain_gateway` 呼叫 `intent_routing` 與 `HierarchyFacade`。工作編排再經 `CapabilityClient` 用 bearer 回打架構、評核與估價 HTTP。
- `rbac` 被各 router 的 `require_story_action` 與 facade 裡的 `user_can` 共用。seed 資料只在 `role_permissions` 是空表或缺少 (role, story) 時插入，不覆寫已存在的列。`Security_Reviewer`／J3a 的 view 另有 `_apply_security_reviewer_j3a_view` 做目標更新。
- 前端 `AuthContext` 依賴 `GET /api/auth/me`。`projectsApi` 依賴 hierarchy。`membershipApi` 依賴 membership。大腦元件依賴 WebSocket 契約型別 `frontend/src/types/ws-contract.d.ts`，由 `ws-contract.json` 產生。REST 型別 `frontend/src/types/api.d.ts` 由 `openapi.json` 產生。CI 會比對這兩份產生結果是否與提交檔一致。
- `mcp_bridge` 依賴 backend 的 HTTP，反向不成立。靜態測試鎖住 backend 行程不 import bridge。

沒有跨套件的循環 import 在這次讀到的 facade 邊界上被依賴成設計：hierarchy 與 membership、brain 與 membership 都用注入切開。
