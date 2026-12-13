"""
collab_router.py — 架構圖 CRUD、分享、WebSocket 共編，以及 A4 聊天持久化 API

A4 端點：
  GET  /workspace/bootstrap     — 還原 last_opened + 該圖聊天
  GET  /diagrams/{id}/chat      — 讀取聊天
  PUT  /diagrams/{id}/chat      — 儲存聊天
  DELETE /diagrams/{id}/chat     — 清空該圖聊天（不刪圖）
  PUT  /workspace/last-opened   — 更新上次開啟圖
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import SessionLocal, get_db
from models import (
    DIAGRAM_STATUS_DRAFT,
    DIAGRAM_STATUS_READY,
    DRAFT_REJECTED_DETAIL,
    DRAFT_REJECTED_RESPONSE,
    User,
    UserDiagram,
    UserDiagramChat,
    diagram_shares,
)
from services.auth import get_current_user, get_user_from_token
from services.hierarchy_facade import (
    HierarchyFacade,
    HierarchyForbidden,
    HierarchyNotFound,
    mint_principal,
)
# 以模組形式匯入，理由同 `hierarchy_router.py`：`membership_facade` 匯入
# `hierarchy_facade`，模組形式讓名稱在呼叫時才解析。
import services.membership_facade as membership_facade
from services.rbac import require_arch_action, user_can_arch

logger = logging.getLogger(__name__)

router = APIRouter()

# 限制持久化輪數，避免 messages_json 過大
MAX_CHAT_MESSAGES = 100
MAX_DIAGRAM_XML_CHARS = 2 * 1024 * 1024
MAX_DIAGRAM_TITLE_CHARS = 200
MAX_CHAT_CONTENT_CHARS = 8000
MAX_WS_MESSAGE_CHARS = MAX_DIAGRAM_XML_CHARS

DEFAULT_WELCOME = (
    "嗨！我是您的 AI 雲端架構助理 👋\n"
    "請描述您想建立的雲端架構，例如：\n"
    "✨ 我要做一個電商網站\n"
    "✨ 我要一個包含 WAF 與 Aurora 的高可用架構"
)

VIEW_ONLY_WELCOME = (
    "您目前為「僅檢視」權限。\n"
    "可開啟他人分享給您的架構圖，但無法編輯畫布或與 AI 對話。"
)

REVIEW_ONLY_WELCOME = (
    "您目前為「審核」權限（可檢視＋審核，不可編輯）。\n"
    "可開啟他人分享的架構圖進行審核，但無法修改畫布或與 AI 對話。"
)


class ConnectionManager:
    def __init__(self):
        # workspace_id -> list of WebSockets
        self.active_connections: Dict[str, List[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, workspace_id: str):
        await websocket.accept()
        if workspace_id not in self.active_connections:
            self.active_connections[workspace_id] = []
        self.active_connections[workspace_id].append(websocket)
        logger.info(
            "WebSocket connected to workspace %s. Total: %s",
            workspace_id,
            len(self.active_connections[workspace_id]),
        )

    def disconnect(self, websocket: WebSocket, workspace_id: str):
        if workspace_id in self.active_connections:
            if websocket in self.active_connections[workspace_id]:
                self.active_connections[workspace_id].remove(websocket)
            if not self.active_connections[workspace_id]:
                del self.active_connections[workspace_id]
        logger.info("WebSocket disconnected from workspace %s.", workspace_id)

    async def broadcast(
        self, message: str, workspace_id: str, exclude: WebSocket = None
    ):
        if workspace_id in self.active_connections:
            for connection in self.active_connections[workspace_id]:
                if connection != exclude:
                    try:
                        await connection.send_text(message)
                    except Exception as e:
                        logger.error(
                            "Error broadcasting to a client in %s: %s", workspace_id, e
                        )


manager = ConnectionManager()


def _user_can_access_diagram(user: User, diagram: UserDiagram) -> bool:
    """擁有者或被分享者可存取（尚需搭配架構圖 RBAC 語意）。"""
    if diagram.user_id == user.id:
        return True
    return diagram in (user.shared_diagrams or [])


def _arch_can_edit(db: Session, user: User) -> bool:
    return user_can_arch(
        db,
        user.role,
        "edit",
        authorization_status=getattr(user, "authorization_status", "approved"),
    )


def _arch_can_view(db: Session, user: User) -> bool:
    return user_can_arch(
        db,
        user.role,
        "view",
        authorization_status=getattr(user, "authorization_status", "approved"),
    )


def _arch_can_review(db: Session, user: User) -> bool:
    return user_can_arch(
        db,
        user.role,
        "review",
        authorization_status=getattr(user, "authorization_status", "approved"),
    )

def _project_diagrams(user: User, db: Session) -> List[UserDiagram]:
    """掛在看得到的專案底下的圖。專案一分享，這些產物跟著分享。"""
    from services.hierarchy_facade import mint_principal
    from services.project_access import diagrams_on_visible_projects

    return diagrams_on_visible_projects(db, mint_principal(user))


def _on_visible_project(user: User, diagram: UserDiagram, db: Session) -> bool:
    from services.hierarchy_facade import mint_principal
    from services.project_access import diagram_visible_via_project

    return diagram_visible_via_project(db, mint_principal(user), diagram)


def _visible_diagrams(user: User, db: Session) -> List[UserDiagram]:
    """
    架構圖可見範圍：
    - 有編輯：自己的圖 + 被分享的圖 + 看得到的專案底下的圖
    - 僅檢視／僅審核（無編輯）：別人分享的圖，以及看得到的專案底下的圖
    """
    if not _arch_can_view(db, user):
        return []
    shared = list(user.shared_diagrams or [])
    via_project = _project_diagrams(user, db)
    if _arch_can_edit(db, user):
        owned = db.query(UserDiagram).filter(UserDiagram.user_id == user.id).all()
        all_diagrams = list({d.id: d for d in (owned + shared + via_project)}.values())
    else:
        all_diagrams = list({d.id: d for d in (shared + via_project)}.values())
    all_diagrams.sort(key=lambda x: x.updated_at, reverse=True)
    return all_diagrams


def _get_accessible_diagram(
    diagram_id: int, user: User, db: Session
) -> UserDiagram:
    if not _arch_can_view(db, user):
        raise HTTPException(status_code=403, detail="權限不足：無法檢視架構圖")
    diagram = db.query(UserDiagram).filter(UserDiagram.id == diagram_id).first()
    if not diagram:
        raise HTTPException(status_code=404, detail="Diagram not found")
    # 無編輯時：僅允許被分享的圖，或掛在看得到的專案底下的圖（不可開自己擁有、且未被分享的圖）
    via_project = _on_visible_project(user, diagram, db)
    if not _arch_can_edit(db, user):
        shared_ids = {d.id for d in (user.shared_diagrams or [])}
        if diagram.id not in shared_ids and not via_project:
            raise HTTPException(
                status_code=403,
                detail="僅檢視／審核權限只能開啟他人分享的架構圖",
            )
        return diagram
    if not _user_can_access_diagram(user, diagram) and not via_project:
        raise HTTPException(status_code=403, detail="Access denied")
    return diagram


def _welcome_for_user(db: Session, user: User) -> str:
    if _arch_can_edit(db, user):
        return DEFAULT_WELCOME
    if _arch_can_review(db, user):
        return REVIEW_ONLY_WELCOME
    return VIEW_ONLY_WELCOME


def _parse_messages(raw: str) -> List[dict[str, str]]:
    try:
        data = json.loads(raw or "[]")
        if isinstance(data, list):
            return data
    except json.JSONDecodeError:
        logger.warning("messages_json 解析失敗，回傳空陣列")
    return []


def _serialize_messages(messages: List[Any]) -> str:
    cleaned: List[dict[str, str]] = []
    for m in messages[-MAX_CHAT_MESSAGES:]:
        if isinstance(m, dict):
            role = m.get("role", "user")
            content = m.get("content", "")
        else:
            continue
        if role not in ("user", "assistant"):
            continue
        cleaned.append({"role": role, "content": str(content)})
    return json.dumps(cleaned, ensure_ascii=False)


def _get_or_create_chat(
    user_id: int, diagram_id: int, db: Session
) -> UserDiagramChat:
    chat = (
        db.query(UserDiagramChat)
        .filter(
            UserDiagramChat.user_id == user_id,
            UserDiagramChat.diagram_id == diagram_id,
        )
        .first()
    )
    if not chat:
        chat = UserDiagramChat(
            user_id=user_id,
            diagram_id=diagram_id,
            messages_json="[]",
        )
        db.add(chat)
        db.commit()
        db.refresh(chat)
    return chat


def _looks_like_diagram_xml(xml: str) -> bool:
    lowered = (xml or "").lower()
    return "<mxgraphmodel" in lowered or "<mxfile" in lowered


def _validate_diagram_payload(xml: str) -> None:
    if not xml or not xml.strip():
        raise HTTPException(status_code=400, detail="xml_data 不可為空")
    if len(xml) > MAX_DIAGRAM_XML_CHARS:
        raise HTTPException(status_code=400, detail="架構圖檔過大（上限約 2MB）")
    if not _looks_like_diagram_xml(xml):
        raise HTTPException(status_code=400, detail="xml_data 不是有效的 draw.io 架構圖 XML")


def _validate_chat_messages(messages: List[dict[str, str]]) -> None:
    if len(messages) > MAX_CHAT_MESSAGES:
        raise HTTPException(status_code=400, detail=f"聊天紀錄最多保留 {MAX_CHAT_MESSAGES} 則")
    for m in messages:
        content = str(m.get("content", ""))
        if len(content) > MAX_CHAT_CONTENT_CHARS:
            raise HTTPException(status_code=400, detail="單則聊天內容過長")


def _workspace_id_to_diagram_id(workspace_id: str) -> int:
    try:
        return int(workspace_id)
    except (TypeError, ValueError) as e:
        raise HTTPException(status_code=400, detail="workspace_id 必須是 diagram id") from e


def _authorize_ws_user(workspace_id: str, token: Optional[str], db: Session) -> User:
    if not token:
        raise HTTPException(status_code=401, detail="WebSocket 需要 token")
    user = get_user_from_token(token, db, record=False)
    diagram_id = _workspace_id_to_diagram_id(workspace_id)
    _get_accessible_diagram(diagram_id, user, db)
    if not _arch_can_edit(db, user):
        raise HTTPException(status_code=403, detail="WebSocket 共編需要架構圖編輯權限")
    return user


@router.websocket("/ws/{workspace_id}")
async def websocket_endpoint(websocket: WebSocket, workspace_id: str):
    db = SessionLocal()
    try:
        _authorize_ws_user(workspace_id, websocket.query_params.get("token"), db)
    except HTTPException as e:
        code = 1008 if e.status_code in (401, 403) else 1003
        await websocket.close(code=code, reason=str(e.detail)[:120])
        return
    finally:
        db.close()

    await manager.connect(websocket, workspace_id)
    try:
        while True:
            data = await websocket.receive_text()
            if len(data) > MAX_WS_MESSAGE_CHARS:
                await websocket.close(code=1009, reason="架構圖訊息過大")
                break
            if not _looks_like_diagram_xml(data):
                await websocket.close(code=1003, reason="WebSocket 只接受 draw.io XML")
                break
            try:
                await manager.broadcast(data, workspace_id, exclude=websocket)
            except Exception as e:
                logger.error("Error processing message: %s", e)
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(websocket, workspace_id)


@router.get("/users")
def get_users(
    current_user: User = Depends(require_arch_action("edit")),
    db: Session = Depends(get_db),
):
    """分享對象列表：需架構圖編輯權。"""
    users = db.query(User).filter(User.id != current_user.id).all()
    return [{"id": u.id, "username": u.username, "role": u.role} for u in users]


class SaveDiagramRequest(BaseModel):
    xml_data: str = Field(..., min_length=1, max_length=MAX_DIAGRAM_XML_CHARS)
    title: str = Field("未命名架構圖", min_length=1, max_length=MAX_DIAGRAM_TITLE_CHARS)


class UpdateDiagramRequest(SaveDiagramRequest):
    """`PUT /diagrams/{id}`。`finalize`（261116-brain-create-diagram 契約 C2）：

    `true` 把草稿轉為正式；`false`（預設）只寫內容、不改狀態；對已是正式的圖無作用。
    只有工作區「儲存架構圖」按鈕與大腦產圖存回會送 `true`（FR6.2）——自動存檔與
    評核前寫回不送，打開草稿不會使它轉正式。"""

    finalize: bool = False


class CreateDiagramRequest(SaveDiagramRequest):
    """建立架構圖。`system_id` 選填：帶了就掛到該系統（build-and-test F1，2026-11-12；
    **本階段新增、已核可 scope／requirements 尚未涵蓋**）。

    刻意不放進 `SaveDiagramRequest`：`PUT /diagrams/{id}` 共用那一個，而更新圖不應
    順手改歸屬——改歸屬走 `PUT /api/hierarchy/diagrams/{id}/system`。

    `as_draft`（261116-brain-create-diagram 契約 C1）：`true` 建為草稿；既有呼叫端
    不送，行為不變（建為正式）。"""

    system_id: Optional[int] = None
    as_draft: bool = False


# 261116-brain-create-diagram 契約 C1～C3：四支端點的 response_model。
# FastAPI 宣告 response_model 後會**靜默丟掉模型沒列的鍵**，所以下列欄位必須涵蓋
# 端點目前回傳的全部鍵（契約表逐一列出；`tests/test_diagram_drafts_api.py` 以鍵集合鎖住）。
DiagramStatus = Literal["draft", "ready"]


class DiagramCreated(BaseModel):
    id: int
    system_id: Optional[int]
    status: Literal["success"]
    message: str
    diagram_status: DiagramStatus


class DiagramSaved(BaseModel):
    status: Literal["success"]
    message: str
    diagram_status: DiagramStatus


class MyDiagramItem(BaseModel):
    id: int
    title: str
    updated_at: Optional[datetime]
    is_owner: bool
    system_id: Optional[int]
    diagram_status: DiagramStatus


class DiagramDetail(BaseModel):
    id: int
    title: str
    xml_data: str
    updated_at: Optional[datetime]
    is_owner: bool
    shared_user_ids: List[int]
    can_edit: bool
    can_review: bool
    diagram_status: DiagramStatus


def _diagram_status_of(diagram: UserDiagram) -> str:
    """對外一律以 `diagram_status` 呈現（契約 C3）；資料庫值缺漏時視為正式（FR6.5）。"""
    return diagram.status or DIAGRAM_STATUS_READY


def reject_if_draft(diagram: UserDiagram) -> None:
    """契約 C4：草稿不得被拿來用或對外呈現。四個入口共用這一份判定與訊息。"""
    if diagram.status == DIAGRAM_STATUS_DRAFT:
        raise HTTPException(status_code=409, detail=DRAFT_REJECTED_DETAIL)


class ShareDiagramRequest(BaseModel):
    user_ids: List[int]


class SaveChatRequest(BaseModel):
    messages: List[dict[str, str]] = Field(default_factory=list, max_length=MAX_CHAT_MESSAGES)


class LastOpenedRequest(BaseModel):
    diagram_id: Optional[int] = None


@router.get("/diagrams", response_model=List[MyDiagramItem])
def list_my_diagrams(
    current_user: User = Depends(require_arch_action("view")),
    db: Session = Depends(get_db),
):
    all_diagrams = _visible_diagrams(current_user, db)
    return [
        {
            "id": d.id,
            "title": d.title,
            "updated_at": d.updated_at,
            "is_owner": d.user_id == current_user.id,
            # 自己的圖，以及掛在看得到的專案上的圖，都帶系統歸屬。
            # 只被單張圖分享、又沒掛在看得到的專案上的圖，不外露別人的專案結構。
            "system_id": (
                d.system_id
                if d.user_id == current_user.id or _on_visible_project(current_user, d, db)
                else None
            ),
            # 261116-brain-create-diagram 契約 C3：前端依此標示草稿、專案頁計數排除草稿。
            "diagram_status": _diagram_status_of(d),
        }
        for d in all_diagrams
    ]


@router.get("/workspace/bootstrap")
def workspace_bootstrap(
    current_user: User = Depends(require_arch_action("view")),
    db: Session = Depends(get_db),
):
    """
    A4：進入工作區時一次取得上次開啟圖 + XML + 聊天。
    僅檢視／審核時只還原「被分享」且仍可見的圖。
    """
    welcome = _welcome_for_user(db, current_user)
    last_id = current_user.last_opened_diagram_id
    diagram_payload = None
    messages: List[dict[str, str]] = [
        {"role": "assistant", "content": welcome}
    ]

    visible_ids = {d.id for d in _visible_diagrams(current_user, db)}
    if last_id and last_id in visible_ids:
        try:
            diagram = _get_accessible_diagram(last_id, current_user, db)
            diagram_payload = {
                "id": diagram.id,
                "title": diagram.title,
                "xml_data": diagram.xml_data,
                "updated_at": diagram.updated_at,
                "is_owner": diagram.user_id == current_user.id,
                "shared_user_ids": (
                    [u.id for u in diagram.shared_users]
                    if diagram.user_id == current_user.id
                    else []
                ),
            }
            # 僅編輯者還原個人聊天；檢視／審核用說明訊息
            if _arch_can_edit(db, current_user):
                chat = (
                    db.query(UserDiagramChat)
                    .filter(
                        UserDiagramChat.user_id == current_user.id,
                        UserDiagramChat.diagram_id == last_id,
                    )
                    .first()
                )
                parsed = _parse_messages(chat.messages_json) if chat else []
                if parsed:
                    messages = parsed
        except HTTPException:
            diagram_payload = None

    return {
        "diagram": diagram_payload,
        "messages": messages,
        "can_edit": _arch_can_edit(db, current_user),
        "can_review": _arch_can_review(db, current_user),
    }


@router.put("/workspace/last-opened")
def set_last_opened(
    request: LastOpenedRequest,
    current_user: User = Depends(require_arch_action("view")),
    db: Session = Depends(get_db),
):
    """更新使用者上次開啟的架構圖。"""
    if request.diagram_id is None:
        current_user.last_opened_diagram_id = None
        db.commit()
        return {"status": "success", "last_opened_diagram_id": None}

    _get_accessible_diagram(request.diagram_id, current_user, db)
    current_user.last_opened_diagram_id = request.diagram_id
    db.commit()
    return {"status": "success", "last_opened_diagram_id": request.diagram_id}


@router.get("/diagrams/{diagram_id}/chat")
def get_diagram_chat(
    diagram_id: int,
    current_user: User = Depends(require_arch_action("view")),
    db: Session = Depends(get_db),
):
    _get_accessible_diagram(diagram_id, current_user, db)
    # 無編輯權：不回傳可繼續對話的歷史，改回權限說明
    if not _arch_can_edit(db, current_user):
        return {
            "diagram_id": diagram_id,
            "messages": [
                {"role": "assistant", "content": _welcome_for_user(db, current_user)}
            ],
        }
    chat = (
        db.query(UserDiagramChat)
        .filter(
            UserDiagramChat.user_id == current_user.id,
            UserDiagramChat.diagram_id == diagram_id,
        )
        .first()
    )
    messages = _parse_messages(chat.messages_json) if chat else []
    if not messages:
        messages = [{"role": "assistant", "content": DEFAULT_WELCOME}]
    return {"diagram_id": diagram_id, "messages": messages}


@router.put("/diagrams/{diagram_id}/chat")
def save_diagram_chat(
    diagram_id: int,
    request: SaveChatRequest,
    current_user: User = Depends(require_arch_action("edit")),
    db: Session = Depends(get_db),
):
    _get_accessible_diagram(diagram_id, current_user, db)
    _validate_chat_messages(request.messages)
    chat = _get_or_create_chat(current_user.id, diagram_id, db)
    chat.messages_json = _serialize_messages(request.messages)
    current_user.last_opened_diagram_id = diagram_id
    db.commit()
    return {"status": "success", "message": "Chat saved"}


@router.delete("/diagrams/{diagram_id}/chat")
def clear_diagram_chat(
    diagram_id: int,
    current_user: User = Depends(require_arch_action("edit")),
    db: Session = Depends(get_db),
):
    """清空該使用者在此架構圖的對話；不刪除圖表 XML。"""
    _get_accessible_diagram(diagram_id, current_user, db)
    chat = (
        db.query(UserDiagramChat)
        .filter(
            UserDiagramChat.user_id == current_user.id,
            UserDiagramChat.diagram_id == diagram_id,
        )
        .first()
    )
    if chat:
        db.delete(chat)
        db.commit()
    return {
        "status": "success",
        "message": "Chat cleared",
        "messages": [{"role": "assistant", "content": DEFAULT_WELCOME}],
    }


@router.get("/diagrams/{diagram_id}", response_model=DiagramDetail)
def get_diagram(
    diagram_id: int,
    current_user: User = Depends(require_arch_action("view")),
    db: Session = Depends(get_db),
):
    diagram = _get_accessible_diagram(diagram_id, current_user, db)
    return {
        "id": diagram.id,
        "title": diagram.title,
        "xml_data": diagram.xml_data,
        "updated_at": diagram.updated_at,
        "is_owner": diagram.user_id == current_user.id,
        "shared_user_ids": (
            [u.id for u in diagram.shared_users]
            if diagram.user_id == current_user.id
            else []
        ),
        "can_edit": _arch_can_edit(db, current_user),
        "can_review": _arch_can_review(db, current_user),
        "diagram_status": _diagram_status_of(diagram),
    }


def _attachable_system_or_raise(db: Session, user: User, system_id: int) -> None:
    """存檔時掛載的資格判定，**先於建立圖**：不合格就整個請求失敗，不存成未掛載的圖。

    判定只有一份，在 `HierarchyFacade.assert_system_attachable`（`K2 edit` → 系統所屬專案
    的可見性 → 擁有者）；本函式只轉譯例外，與 `hierarchy_router._translate` 同一套對應。
    """
    try:
        principal = mint_principal(user)
        HierarchyFacade(db).assert_system_attachable(
            principal,
            system_id=system_id,
            project_visible=membership_facade.MembershipFacade(db).project_visibility(
                principal
            ),
        )
    except HierarchyForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except HierarchyNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/diagrams", response_model=DiagramCreated)
def create_diagram(
    request: CreateDiagramRequest,
    current_user: User = Depends(require_arch_action("edit")),
    db: Session = Depends(get_db),
):
    _validate_diagram_payload(request.xml_data)
    if request.system_id is not None:
        _attachable_system_or_raise(db, current_user, request.system_id)
    diagram = UserDiagram(
        user_id=current_user.id,
        title=request.title,
        xml_data=request.xml_data,
        system_id=request.system_id,
        status=DIAGRAM_STATUS_DRAFT if request.as_draft else DIAGRAM_STATUS_READY,
    )
    db.add(diagram)
    db.commit()
    db.refresh(diagram)
    current_user.last_opened_diagram_id = diagram.id
    db.commit()
    return {
        "id": diagram.id,
        "system_id": diagram.system_id,
        "status": "success",
        "message": "Diagram created successfully",
        "diagram_status": _diagram_status_of(diagram),
    }


@router.put("/diagrams/{diagram_id}", response_model=DiagramSaved)
def update_diagram(
    diagram_id: int,
    request: UpdateDiagramRequest,
    current_user: User = Depends(require_arch_action("edit")),
    db: Session = Depends(get_db),
):
    diagram = _get_accessible_diagram(diagram_id, current_user, db)
    _validate_diagram_payload(request.xml_data)
    # 僅擁有者可改 XML（被分享者若有 edit 仍可協作寫入）
    diagram.xml_data = request.xml_data
    diagram.title = request.title
    # 契約 C2：只把草稿轉正式；不送或 false 時不改狀態，對正式圖無作用。
    if request.finalize and diagram.status == DIAGRAM_STATUS_DRAFT:
        diagram.status = DIAGRAM_STATUS_READY
    current_user.last_opened_diagram_id = diagram_id
    db.commit()
    return {
        "status": "success",
        "message": "Diagram updated successfully",
        "diagram_status": _diagram_status_of(diagram),
    }


@router.delete("/diagrams/{diagram_id}")
def delete_diagram(
    diagram_id: int,
    current_user: User = Depends(require_arch_action("edit")),
    db: Session = Depends(get_db),
):
    """刪除架構圖（僅擁有者）。評核／聊天經 CASCADE 一併清除；分享關聯先手動移除。"""
    diagram = db.query(UserDiagram).filter(UserDiagram.id == diagram_id).first()
    if not diagram:
        raise HTTPException(status_code=404, detail="Diagram not found")
    if diagram.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the owner can delete this diagram")

    db.query(User).filter(User.last_opened_diagram_id == diagram_id).update(
        {User.last_opened_diagram_id: None},
        synchronize_session=False,
    )
    db.execute(
        diagram_shares.delete().where(diagram_shares.c.diagram_id == diagram_id)
    )
    db.query(UserDiagramChat).filter(UserDiagramChat.diagram_id == diagram_id).delete(
        synchronize_session=False
    )
    db.delete(diagram)
    db.commit()
    return {"status": "success", "diagram_id": diagram_id, "message": "Diagram deleted"}


@router.post("/diagrams/{diagram_id}/share", responses=DRAFT_REJECTED_RESPONSE)
def share_diagram(
    diagram_id: int,
    request: ShareDiagramRequest,
    current_user: User = Depends(require_arch_action("edit")),
    db: Session = Depends(get_db),
):
    diagram = db.query(UserDiagram).filter(UserDiagram.id == diagram_id).first()
    if not diagram:
        raise HTTPException(status_code=404, detail="Diagram not found")
    if diagram.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the owner can share this diagram")
    # 261116-brain-create-diagram FR6.4a／契約 C4：草稿不得分享。排在擁有者檢查之後，
    # 不讓非擁有者以 409 探測他人圖的狀態。
    reject_if_draft(diagram)

    users = db.query(User).filter(User.id.in_(request.user_ids)).all()
    diagram.shared_users = users
    db.commit()
    return {"status": "success", "message": "Share settings updated"}
