# 契約摘要

上游：`unit-of-work.md`、`unit-of-work-dependency.md`、`components.md`、`requirements.md`。
作答：Contract Design Q1–Q5＝A，Q6＝B。只有一個單元 `email-mfa-auth`。沒有單元之間的契約。下面是這個單元給瀏覽器的登入與連線門檻。

| # | Provider Unit | Consumer | Mechanism | Owner |
|---|---|---|---|---|
| 1 | email-mfa-auth | External: 未登入或進行中的瀏覽器 | REST/HTTP | email-mfa-auth |
| 2 | email-mfa-auth | External: 已完整登入的瀏覽器 | REST/HTTP | email-mfa-auth |
| 3 | email-mfa-auth | External: 大腦連線 | WebSocket 子協定 | email-mfa-auth |
| 4 | email-mfa-auth | External: 協作連線 | WebSocket 查詢字串 | email-mfa-auth |

瀏覽器不直連 Supabase。挑戰識別不得當成業務 Bearer。完整登入仍認 Cloud-360 JWT，`sub` 為 `username`。

## 契約 1：未完成登入的 HTTP

保留 `POST /api/auth/login` 與 `POST /api/auth/register`。成功時不再保證有 `access_token`。回應必有 `next`：`verify_email`、`challenge`、`enroll`、`bind_legacy`、`complete_username`、或 `session`。只有 `next=session` 才帶完整 `access_token`、`token_type`、`username`、`role`、`authorization_status`。

信箱登入送 `email` 與 `password`。尚無已驗證信箱的舊帳號仍可送 `username` 與 `password`；該帳號完成綁定後，再用 `username` 登入被拒絕。密碼註冊送 `username`、`email`、`password`、`requested_role`。信箱比對前正規化。同一正規化信箱衝突時拒絕，錯誤指出信箱已被使用。帳號不存在或密碼錯誤時，對外維持現行「帳號或密碼錯誤」等級。

註冊成功後 `next=verify_email`，此時沒有完整登入。驗證信完成後才建立 pending 帳號。Google 開始與回呼經本系統轉送。取消 Google 時明示未完成 Google 登入。Google 新帳號先 `next=complete_username`。Google 新帳號的申請角色仍是已接受的缺口，本契約不補產品選擇。

挑戰路徑：`POST /api/auth/mfa/challenge` 送 `challenge_id` 與六位數或一枚未使用恢復碼。錯誤或過期可在同一挑戰重試。逾時回須重新登入。綁定：`POST /api/auth/mfa/enroll` 開始，`POST /api/auth/mfa/enroll/confirm` 完成一次成功驗證後才算啟用，並只在該次回傳一次性恢復碼。舊帳號綁定走 `POST /api/auth/legacy/bind`。忘記密碼 `POST /api/auth/password/forgot` 的對外回應不揭露信箱是否已註冊。`POST /api/auth/password/reset` 只換密碼，不解除第二因子。驗證信落點 `GET /api/auth/verify-email`。

這些操作不自動重試。客戶端逾時後重新開始該步，不把挑戰識別拿去打業務 API。

未知欄位由呼叫端忽略。既有欄位的意義若要改，另開路徑，不在原路徑悄悄改。這次 `login`／`register` 成功形狀的改變已在本契約寫明，呼叫端必須看 `next`。

```yaml
openapi: 3.0.3
info:
  title: email-mfa-auth incomplete session API
  version: 1.0.0
paths:
  /api/auth/login:
    post:
      summary: 信箱或過渡期 username 登入
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [password]
              properties:
                email: { type: string }
                username: { type: string }
                password: { type: string }
      responses:
        "200":
          description: 見 next。非 session 時不得出現可打業務的 access_token
        "401":
          description: 帳號或密碼錯誤，不區分哪一種
        "403":
          description: 停用，或該帳號已綁定後仍用 username
  /api/auth/register:
    post:
      summary: 信箱註冊
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [username, email, password, requested_role]
              properties:
                username: { type: string }
                email: { type: string }
                password: { type: string }
                requested_role: { type: string }
      responses:
        "200":
          description: next 為 verify_email，沒有完整登入
        "409":
          description: 正規化信箱已被使用
  /api/auth/verify-email:
    get:
      summary: 驗證信落點
      parameters:
        - name: token
          in: query
          required: true
          schema: { type: string }
      responses:
        "200":
          description: 驗證完成，帳號為 pending；其後仍須第二因子才有完整登入
        "400":
          description: 連結無效或過期
  /api/auth/google/start:
    get:
      summary: 開始 Google 登入，由後端轉送
      responses:
        "302":
          description: 導向 Google
  /api/auth/google/callback:
    get:
      summary: Google 回呼
      responses:
        "200":
          description: 見 next。取消則明示未完成 Google 登入
  /api/auth/google/complete-username:
    post:
      summary: Google 新帳號補 username
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [challenge_id, username]
              properties:
                challenge_id: { type: string }
                username: { type: string }
      responses:
        "200":
          description: 其後進入 enroll 或 challenge
        "409":
          description: username 已被使用
  /api/auth/mfa/challenge:
    post:
      summary: 提交 TOTP 或恢復碼
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [challenge_id]
              properties:
                challenge_id: { type: string }
                totp: { type: string }
                recovery_code: { type: string }
      responses:
        "200":
          description: 成功則 next=session 並給完整登入
        "401":
          description: 碼錯誤，仍停在同一挑戰
        "410":
          description: 挑戰逾時，須重新登入
  /api/auth/mfa/enroll:
    post:
      summary: 開始綁定驗證器
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [challenge_id]
              properties:
                challenge_id: { type: string }
      responses:
        "200":
          description: 回傳綁定所需資料，尚未啟用第二因子
  /api/auth/mfa/enroll/confirm:
    post:
      summary: 以一次成功 TOTP 完成綁定
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [challenge_id, totp]
              properties:
                challenge_id: { type: string }
                totp: { type: string }
      responses:
        "200":
          description: 只在該次回傳一次性恢復碼；確認已保存後才可進入 session
  /api/auth/legacy/bind:
    post:
      summary: 舊帳號綁定信箱
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [challenge_id, email]
              properties:
                challenge_id: { type: string }
                email: { type: string }
      responses:
        "200":
          description: 寄出驗證信；完成驗證與第二因子前沒有完整登入
        "409":
          description: 信箱已被使用
  /api/auth/password/forgot:
    post:
      summary: 申請重設密碼
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [email]
              properties:
                email: { type: string }
      responses:
        "200":
          description: 無論信箱是否存在，對外同一形狀
  /api/auth/password/reset:
    post:
      summary: 以重設憑證更換密碼
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [token, password]
              properties:
                token: { type: string }
                password: { type: string }
      responses:
        "200":
          description: 只換密碼，不解除第二因子
        "400":
          description: 憑證無效或過期
```

bootstrap `admin` 在任何環境走 FR3.3 豁免：`login` 可直接 `next=session`。demo 帳號僅本機豁免。一般帳號不得走這條。

## 契約 2：完整登入後的 `/me`

呼叫者必須持有完整登入 JWT。未登入、只過第一因子、或挑戰識別，回 401。停用回 403。pending 仍可讀 `/me`，業務權限不成立。

`/me` 在既有欄位之外另回傳 `email` 與 `mfa_enabled`。`username`、`role`、`authorization_status`、`permissions` 不得拿掉。`email` 在舊帳號尚未綁定時可為空。

```yaml
openapi: 3.0.3
info:
  title: email-mfa-auth me API
  version: 1.0.0
paths:
  /api/auth/me:
    get:
      summary: 登入後探測
      security:
        - HTTPBearer: []
      responses:
        "200":
          description: 必含 id、username、is_active、authorization_status、permissions、email、mfa_enabled。可另含 role、pending_request、last_opened_diagram_id
        "401":
          description: 未完整登入
        "403":
          description: 停用
```

## 契約 3：大腦連線

維持子協定帶完整 JWT。未完整登入、挑戰識別、或對不到本系統使用者，拒絕升級。不得改查詢字串。

```yaml
asyncapi: 2.6.0
info:
  title: email-mfa-auth brain websocket gate
  version: 1.0.0
channels:
  /api/brain/ws:
    subscribe:
      summary: 大腦連線升級
      description: 子協定帶完整 JWT。未完成第二因子不得升級。
```

## 契約 4：協作連線

維持查詢字串帶完整 JWT。未完整登入拒絕。查詢字串可能進存取日誌，這是現行已知限制，本站不改帶法。

```yaml
asyncapi: 2.6.0
info:
  title: email-mfa-auth collab websocket gate
  version: 1.0.0
channels:
  /api/collab/ws/{workspace_id}:
    subscribe:
      summary: 協作連線升級
      description: 查詢字串 token 必須是完整登入 JWT。未完成第二因子不得升級。
```

## 契約擁有

- 上列四份契約由單元 `email-mfa-auth` 擁有。
- 破壞性變更須先改本契約並經核准。新增可選欄位時，呼叫端忽略未知欄位。
- `login`／`register` 成功形狀已改為必看 `next`，實作時同步 `openapi.json`。大腦與協作門檻同步 `ws-contract.json` 若契約檔有對應欄。

## Open questions

| Contract | Question | Blocks |
|---|---|---|
| 契約 1 | Google 新帳號要不要收申請角色 | 不阻擋本契約的 username 補齊；產品缺口已接受 |
| 契約 1 | 挑戰有效秒數與 TOTP 時窗大小 | 不阻擋路徑形狀；功能設計寫死可測值 |
| 契約 1 | 重設信連結的前端落點畫面 | 不阻擋 forgot／reset 路徑 |
