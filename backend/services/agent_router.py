"""
agent_router.py — A1 架構對話／產圖 API（SSE 適配層）

職責：
  - 驗證 JWT 與請求 body
  - 將 design_agent 事件轉成 SSE（message / progress / xml / error）
  - A1↔A3 Multi-Agent：generate-wa-collab（雙 agent＋lens ≥80）
  - 不直接呼叫 OpenRouter；LLM 迴圈由 design_agent（Agent SDK）負責

契約（前端依賴，請勿變更）：
  POST /api/architecture/generate
  body: { messages: [{role, content}], current_xml?: string,
          diagram_id | work_id, origin?: dialog|brain }
  response: text/event-stream，data 為 JSON {type, content}

  POST /api/architecture/generate-wa-collab
  body: { messages, current_xml?, provider?, diagram_id | work_id }
  response: SSE {type: message|progress|xml_preview|score|complete|error, ...}

  兩個端點都要指明對象：已存檔的圖用 diagram_id，尚未存檔的畫布用 work_id，恰好一個。
  缺少、重複或格式不符回 422（code: page_outdated）；圖不存在或沒有讀取權都回相同的 404。
"""

from __future__ import annotations

import json
import logging
import re
import secrets
from typing import Any, List, Optional, Union

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import get_db
from models import DRAFT_REJECTED_RESPONSE, User, UserDiagram
from services.design_agent import run_design_agent
from services.design_conversation import DesignContext, DesignEntry, DesignTarget
from services.error_labels import current_error_label
from services.progress_channel import DuplicateChannelKey, ProgressChannel
from services.llm_provider import (
    auth_error_message,
    configure_provider_env,
    llm_auth_ready,
)
from services.prompt_guard import (
    REFUSAL_MESSAGE,
    is_platform_self_modification,
    latest_user_text,
)
from services.collab_router import reject_if_draft
from services.rbac import require_arch_action, user_can
from services.review_orchestrator import get_accessible_diagram
from services.wa_collab_orchestrator import run_wa_collab

logger = logging.getLogger(__name__)
design_logger = logging.getLogger("cloud360.design_conversation")

router = APIRouter()

PAGE_OUTDATED = {"detail": "頁面已更新，請重新整理後再試", "code": "page_outdated"}
DIAGRAM_NOT_FOUND_DETAIL = "找不到架構圖或無權限"
_WORK_ID = re.compile(r"[A-Za-z0-9-]{8,64}")


class PageOutdatedResponse(BaseModel):
    detail: str
    code: str


TARGET_RESPONSES: dict[Union[int, str], dict[str, Any]] = {
    404: {"description": DIAGRAM_NOT_FOUND_DETAIL},
    422: {"model": PageOutdatedResponse, "description": "沒有恰好一個格式正確的對象"},
}


class Message(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: List[Message]
    current_xml: Optional[str] = None
    # 對象由 `_resolve_target` 檢查，不在這裡加限制：回應必須是固定的內容，不是欄位錯誤清單。
    diagram_id: Optional[int] = None
    work_id: Optional[str] = None
    origin: DesignEntry = "dialog"


class WaCollabRequest(BaseModel):
    messages: List[Message]
    current_xml: Optional[str] = None
    provider: Optional[str] = None
    diagram_id: Optional[int] = None
    work_id: Optional[str] = None
    persist_review: bool = True
    baseline_findings: Optional[List[dict[str, Any]]] = None
    baseline_overall_score: Optional[float] = None


def _requested_target(request: Union[ChatRequest, WaCollabRequest]) -> Optional[DesignTarget]:
    """恰好一個格式正確的對象才回傳，否則回 None。"""
    if (request.diagram_id is None) == (request.work_id is None):
        return None
    if request.diagram_id is not None:
        return DesignTarget.for_diagram(request.diagram_id)
    if _WORK_ID.fullmatch(request.work_id or "") is None:
        return None
    return DesignTarget.for_work(request.work_id)


def _resolve_target(
    request: Union[ChatRequest, WaCollabRequest], endpoint: str, user: User, db: Session
) -> tuple[Optional[DesignTarget], Optional[UserDiagram]]:
    """檢查對象與讀取權；對象不正確時兩者皆為 None，打不開的圖直接回 404。"""
    target = _requested_target(request)
    diagram = None
    if target is None:
        reason = "missing"
    elif target.diagram_id is None:
        return target, None
    else:
        diagram = get_accessible_diagram(db, user, target.diagram_id)
        if diagram is not None:
            return target, diagram
        reason = "not_accessible"
    design_logger.info(
        "design_target_rejected endpoint=%s reason=%s user_id=%s", endpoint, reason, user.id
    )
    if target is not None:
        raise HTTPException(status_code=404, detail=DIAGRAM_NOT_FOUND_DETAIL)
    return None, None


def _ensure_llm_keys() -> None:
    configure_provider_env()
    if not llm_auth_ready():
        raise HTTPException(status_code=500, detail=auth_error_message())


def _refusal_sse() -> StreamingResponse:
    """SSE: fixed refusal, no Design Agent / LLM call."""

    async def event_generator():
        yield (
            "data: "
            + json.dumps(
                {"type": "message", "content": REFUSAL_MESSAGE},
                ensure_ascii=False,
            )
            + "\n\n"
        )
        yield (
            "data: "
            + json.dumps({"type": "complete"}, ensure_ascii=False)
            + "\n\n"
        )

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/generate", responses=TARGET_RESPONSES)
async def chat_and_generate(
    request: ChatRequest,
    current_user: User = Depends(require_arch_action("edit")),
    db: Session = Depends(get_db),
):
    """
    A1 入口：轉發至 Design Agent，以 SSE 串流回傳。
    需具備架構圖生成編輯權（A1／A2／A4），並能讀取指定的架構圖；草稿也可以產圖。
    """
    messages = request.messages
    if not messages:
        raise HTTPException(status_code=400, detail="對話不可為空")

    target, _diagram = _resolve_target(request, "generate", current_user, db)
    if target is None:
        return JSONResponse(status_code=422, content=PAGE_OUTDATED)

    payload = [{"role": m.role, "content": m.content} for m in messages]
    if is_platform_self_modification(latest_user_text(payload)):
        logger.info(
            "prompt_guard 攔截平台自改請求 user=%s",
            current_user.username,
        )
        return _refusal_sse()

    _ensure_llm_keys()
    logger.info("收到畫圖/對話請求（Agent SDK 路徑），user=%s", current_user.username)

    design_context = DesignContext(
        user_id=current_user.id,
        target=target,
        entry=request.origin,
        include_utterances=request.origin == "brain",
    )

    # U22：進度通道的鍵。per-request、不透明、來自密碼學安全隨機源（SEC-1）。
    # **不得**由使用者或對象組成——那是跨請求共用的，兩個同一位使用者的重疊請求
    # 會撞同一個鍵。亦不得用遞增計數器或時間戳：
    # 計數器在行程重啟後從頭開始，而若有任何紀錄仍帶著舊鍵，重用會讓兩個不同
    # 請求在紀錄上無法區分。
    request_key = secrets.token_urlsafe(32)

    async def event_generator():
        # open 在 generator 內而非外：鍵的壽命必須與這個 generator 等長，
        # 這樣 finally 才真的涵蓋它（在外面 open 則 StreamingResponse 還沒開始
        # 迭代就已佔用一個鍵，而客戶端若從未連上就不會有人去 close）。
        try:
            ProgressChannel.open(request_key)
        except DuplicateChannelKey:
            # B-1：這個出口在三個設計站都沒有被設計。它必須在這裡被接住——
            # 本 generator 外層沒有任何 try/except，而它包在 StreamingResponse
            # 裡，所以未接住的例外不會變成 HTTP 錯誤，使用者得到的是一個
            # **無聲中止的 SSE 串流**，連 error 事件都沒有。
            # 固定訊息、不含例外原文也不含鍵（BR3.1／SEC-2／AC13.1.3）。
            logger.error(
                "進度通道的鍵重複，無法開始本次產圖 user_id=%s error=%s",
                design_context.user_id,
                current_error_label(),
            )
            fixed = {"type": "error", "content": "系統忙碌中，請稍後再試。"}
            yield f"data: {json.dumps(fixed, ensure_ascii=False)}\n\n"
            return
        try:
            async for event in run_design_agent(
                payload,
                request.current_xml,
                request_key=request_key,
                design_context=design_context,
            ):
                chunk = json.dumps(event, ensure_ascii=False)
                yield f"data: {chunk}\n\n"
        finally:
            # BR2.1／BR2.3：close 必須在 finally，否則被中途放棄的請求（客戶端
            # 斷線時 Starlette 會 aclose 這個 generator）會留下一個永不消失的
            # 鍵，把跨使用者錯送換成無上界的記憶體成長。
            ProgressChannel.close(request_key)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post(
    "/generate-wa-collab", responses={**TARGET_RESPONSES, **DRAFT_REJECTED_RESPONSE}
)
async def chat_and_generate_wa_collab(
    request: WaCollabRequest,
    current_user: User = Depends(require_arch_action("edit")),
    db: Session = Depends(get_db),
):
    """
    A1↔A3 Multi-Agent：Design 與 Review 對話，目標無 HIGH_RISK 且分數 ≥ 80（最多 2 輪）。
    回傳 xml_preview；Assessment 優化流程可草稿後再確認儲存。
    """
    if not request.messages:
        raise HTTPException(status_code=400, detail="對話不可為空")

    target, diagram = _resolve_target(request, "generate-wa-collab", current_user, db)
    if target is None:
        return JSONResponse(status_code=422, content=PAGE_OUTDATED)
    if diagram is not None:
        # 261116-brain-create-diagram FR6.4a／契約 C4：WA 共編不得以草稿為對象。
        reject_if_draft(diagram)

    payload = [{"role": m.role, "content": m.content} for m in request.messages]
    if is_platform_self_modification(latest_user_text(payload)):
        logger.info(
            "prompt_guard 攔截 WA collab 平台自改請求 user=%s",
            current_user.username,
        )
        return _refusal_sse()

    _ensure_llm_keys()
    logger.info(
        "收到 WA collab 請求 user=%s diagram_id=%s provider=%s",
        current_user.username,
        request.diagram_id,
        request.provider,
    )

    design_context = DesignContext(
        user_id=current_user.id,
        target=target,
        entry="dialog",
        # 與大腦連線的檢查相同；沒有檢視權不是錯誤，只是不帶入對大腦說過的話。
        include_utterances=user_can(
            db,
            current_user.role,
            "K1",
            "view",
            authorization_status=current_user.authorization_status,
        ),
    )

    current_xml = request.current_xml
    if not current_xml and diagram is not None:
        current_xml = diagram.xml_data

    async def event_generator():
        async for event in run_wa_collab(
            db,
            current_user,
            messages=payload,
            current_xml=current_xml,
            provider=request.provider,
            diagram=diagram,
            persist_review=request.persist_review,
            baseline_findings=request.baseline_findings,
            baseline_overall_score=request.baseline_overall_score,
            design_context=design_context,
        ):
            chunk = json.dumps(event, ensure_ascii=False)
            yield f"data: {chunk}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
