from __future__ import annotations
import logging
import json
from collections.abc import AsyncIterator, Sequence
from contextlib import aclosing
from pathlib import Path
from typing import Any, Annotated, TypedDict

from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from langchain_anthropic import ChatAnthropic

from services.design_conversation import DesignContext, RunOutcome, design_conversations
from services.diagram_builder import build_compound_diagram_xml, build_mxgraph_xml
from services.error_labels import current_error_label
from services.langgraph_runtime import chat_model
from services.progress_channel import ProgressChannel, ProgressEvent, RequestKey
from services.llm_limits import truncate_text_for_llm, agent_sdk_env
from services.llm_provider import (
    auth_error_message,
    configure_provider_env,
    get_design_model_name,
    llm_auth_ready,
)

logger = logging.getLogger(__name__)
#: 設計對話的事件；只記編號、數字、狀態與錯誤類別。
conversation_logger = logging.getLogger("cloud360.design_conversation")

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "cloud_architecture_system_prompt.md"

# U22：這裡原本有兩個模組層全域，兩者皆已退場，**不得以任何形式復活**。
#   1. 一個進度事件佇列：一個格子、所有併發請求共用。後到的請求覆寫它之後，
#      先到的請求讀到的是後到者的佇列——使用者 A 因此收到使用者 B 產生的架構
#      圖 XML。取代者是 services/progress_channel.py 的 per-request 通道。
#   2. 一個「最後一次產圖的 XML」：死狀態，寫入後從未被讀取。一併刪除，避免
#      下一個人沿用同一個形狀；XML 現在只經 ProgressChannel 的 `xml` 事件流向
#      讀取端。
# 進度事件的鍵由**入口端**鑄造並以 `request_key` 顯式傳遞（BR1.1）。
# 兩個舊名刻意不寫在本檔內（連註解也不寫）：契約測試以純 grep 斷言它們零命中，
# 寫出來會讓那道閘門永遠紅。退場的完整說明見本單元 record 的 code-summary.md。


def load_system_prompt() -> str:
    if not PROMPT_PATH.exists():
        raise FileNotFoundError(f"找不到 system prompt：{PROMPT_PATH}")
    return PROMPT_PATH.read_text(encoding="utf-8").strip()

def build_system_prompt(
    current_xml: str | None = None, earlier_utterances: Sequence[str] = ()
) -> str:
    """組成系統指示：先前的要求、目前的圖；這次的要求另放在使用者訊息（BR3.3）。"""
    prompt = load_system_prompt()
    if earlier_utterances:
        lines = "\n".join(f"{n}. {text}" for n, text in enumerate(earlier_utterances, 1))
        prompt += (
            "\n\n【使用者先前對這張圖的要求】\n"
            "以下由舊到新，都已經處理過，僅供了解前因後果，不要重做；"
            "與這次的要求或目前的圖衝突時，以這次的要求與目前的圖為準。\n"
            f"{lines}\n"
        )
    if current_xml:
        xml_block = truncate_text_for_llm(current_xml, label="架構 XML")
        prompt += (
            "\n\n【目前的架構草稿】\n"
            "使用者目前畫布上的 XML 內容如下，請在呼叫工具時，基於此內容進行「修改」或「擴充」：\n"
            f"```xml\n{xml_block}\n```\n"
        )
    return prompt

def format_user_prompt(messages: list[dict[str, str]]) -> str:
    lines: list[str] = ["以下是與使用者的對話歷史，請依 system 指示回應：\n"]
    for msg in messages:
        role = msg.get("role", "user")
        label = "使用者" if role == "user" else "助理"
        lines.append(f"{label}：{msg.get('content', '')}")
    lines.append(
        "\n若需求已足夠明確，請呼叫 draw_architecture_diagram 工具產圖；"
        "否則先用文字釐清需求。"
        "回覆使用者時請用一般口語對答，不要使用 Markdown（不要 #、**、- 清單、程式碼區塊等）。"
    )
    return "\n".join(lines)


@tool
async def draw_architecture_diagram(
    provider: str,
    groups: list[dict[str, Any]],
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    config: RunnableConfig,
    clouds: list[dict[str, Any]] | None = None,
    connections: list[dict[str, Any]] | None = None,
    can_edit: bool = True,
) -> str:
    """當架構需求釐清後，呼叫此工具來產生雲端架構圖。
    
    Args:
        provider: 雲端供應商平台 ("AWS", "GCP", "Azure", "compound")
        groups: 架構圖上的框架/區域陣列。每個物件包含：
            - id: 框架唯一識別碼 (如 "g_cloud", "g_vpc", "g_az1", "g_pub1", "g_priv1")
            - name: 框架顯示名稱 (如 "AWS Cloud", "VPC", "Availability Zone 1", "Public Subnet 1", "Private Subnet 1", "DB Subnet 1")
            - type: 框架類型（必須對齊模板樣式，AWS: "aws_cloud", "vpc", "az", "public_subnet", "private_subnet"; GCP: "gcp_cloud", "gcp_region", "gcp_zone", "gcp_vpc", "gcp_subnet"; Azure: "azure_cloud", "azure_vnet", "azure_az", "azure_subnet", "azure_resource_group"）
            - x, y, width, height: 絕對座標與尺寸
        nodes: 要畫在圖表上的雲端元件節點陣列。每個物件包含 id, name (官方全名), x, y
        edges: 節點間的連線陣列。每個物件包含 source (起點 node id), target (終點 node id)
        clouds: 混合雲專用：三雲容器規格清單 (provider 為 compound 時使用)
        connections: 混合雲專用：跨雲連線規格清單 (provider 為 compound 時使用)
        can_edit: 權限檢查旗標 (RBAC A1.edit 防護)
    """
    # `config` 由 LangGraph 注入，**不在 LLM 看到的工具 schema 內**（實測
    # `draw_architecture_diagram.args` 只含四個業務參數）。進度事件的鍵走這條
    # 路而不是模組層全域：鍵隨 invocation 傳遞，所以兩個併發請求的工具各自寫
    # 進自己的通道（BR1.3）。
    request_key = _request_key_from_config(config)

    if not can_edit:
        return "權限不足：您目前僅具備唯讀權限，無法執行架構圖變更 (需要 A1.edit 權限)。"

    async def on_progress(msg: str) -> None:
        await ProgressChannel.publish(request_key, ProgressEvent("progress", msg))

    await ProgressChannel.publish(
        request_key, ProgressEvent("progress", "🧠 正在規劃進階架構拓樸...")
    )

    try:
        prov_norm = (provider or "").strip().lower()
        if prov_norm == "compound":
            # 若為混合雲模式，優先使用 clouds/connections，或由 groups/nodes/edges 適配轉換
            if clouds:
                xml_data = await build_compound_diagram_xml(
                    clouds=clouds,
                    connections=connections or edges,
                    on_progress=on_progress,
                )
            else:
                # 依照群組結構分拆為三雲容器結構
                azure_nodes = [n for n in (nodes or []) if "azure" in (n.get("name", "") + n.get("id", "")).lower()]
                gcp_nodes = [n for n in (nodes or []) if "gcp" in (n.get("name", "") + n.get("id", "")).lower() or any(k in n.get("name", "").lower() for k in ("bigquery", "gke", "spanner"))]
                aws_nodes = [n for n in (nodes or []) if n not in azure_nodes and n not in gcp_nodes]

                synthetic_clouds = [
                    {"id": "azure_c", "provider": "azure", "title": "Azure Cloud", "nodes": azure_nodes},
                    {"id": "aws_c", "provider": "aws", "title": "AWS Cloud", "nodes": aws_nodes},
                    {"id": "gcp_c", "provider": "gcp", "title": "GCP Cloud", "nodes": gcp_nodes},
                ]
                xml_data = await build_compound_diagram_xml(
                    clouds=synthetic_clouds,
                    connections=connections or edges,
                    on_progress=on_progress,
                )
        else:
            xml_data = await build_mxgraph_xml(
                groups=groups or [],
                nodes=nodes or [],
                edges=edges or [],
                on_progress=on_progress,
                provider=provider,
            )
        await ProgressChannel.publish(request_key, ProgressEvent("xml", xml_data))
        return "架構圖已成功產生並送往畫布。請用簡短繁中告知使用者參考右側畫面。"
    except Exception:
        # 例外原文不寫進日誌，只記錯誤類別：它可能含有圖的內容。回傳值會進入
        # LLM 的 context，而 LLM 的輸出直送使用者——那不是一道邊界，是「使用者
        # 可能看到，取決於模型當下的判斷」。故回傳固定字串（BR3.1／SEC-2／
        # AC13.1.3）。
        logger.error("draw_architecture_diagram 失敗 error=%s", current_error_label())
        await ProgressChannel.publish(
            request_key, ProgressEvent("error", "產圖發生錯誤")
        )
        return "產圖失敗，請稍後再試或調整需求描述。"


# 只有本機 LLM_PROVIDER=claude-code 會用到；openrouter 路徑的 ChatAnthropic 不設
# 逾時，行為不變。產圖一輪的輸出遠長於其他 LLM 路徑的 60 秒預設。
_CLAUDE_CODE_DESIGN_TIMEOUT_SECONDS = 300.0


class GraphState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]

def build_graph() -> StateGraph:
    tools = [draw_architecture_diagram]
    tool_node = ToolNode(tools)

    import os
    configure_provider_env()
    model_name = get_design_model_name()
    
    # LangChain Anthropic requires api_key. Use ANTHROPIC_AUTH_TOKEN set by llm_provider
    api_key = os.environ.get("ANTHROPIC_AUTH_TOKEN") or os.environ.get("OPENROUTER_API_KEY") or ""
    base_url = os.environ.get("ANTHROPIC_BASE_URL")
    
    llm = chat_model(
        model=model_name,
        timeout_seconds=_CLAUDE_CODE_DESIGN_TIMEOUT_SECONDS,
        openrouter_builder=lambda: ChatAnthropic(
            model=model_name,
            temperature=0.2,
            api_key=api_key,
            base_url=base_url,
        ),
    ).bind_tools(tools)

    async def call_model(state: GraphState):
        msgs = state["messages"]
        system_msgs = [m for m in msgs if isinstance(m, SystemMessage)]
        non_system_msgs = [m for m in msgs if not isinstance(m, SystemMessage)]
        
        # Anthropic API requires at most one system message at the top of the conversation.
        if system_msgs:
            formatted_msgs = [system_msgs[-1]] + non_system_msgs
        else:
            formatted_msgs = non_system_msgs

        response = await llm.ainvoke(formatted_msgs)
        return {"messages": [response]}

    def should_continue(state: GraphState):
        last_msg = state["messages"][-1]
        if last_msg.tool_calls:
            return "tools"
        return END

    workflow = StateGraph(GraphState)
    workflow.add_node("agent", call_model)
    workflow.add_node("tools", tool_node)

    workflow.add_edge(START, "agent")
    workflow.add_conditional_edges("agent", should_continue, ["tools", END])
    workflow.add_edge("tools", "agent")

    return workflow


#: 進度鍵在 LangGraph `config["configurable"]` 裡的欄位名。工具與入口端共用
#: 這個常數，使「誰寫、誰讀」是同一個識別字而不是兩處各寫一次字面值。
REQUEST_KEY_CONFIG_FIELD = "request_key"


def _request_key_from_config(config: RunnableConfig | None) -> RequestKey:
    """自 LangGraph 的 config 取出本次請求的進度鍵。

    取不到時回空字串而非拋例外：拋例外會從工具內部冒上去、被下方的
    `except Exception` 接住並讓整個請求失敗，而缺鍵是**呼叫端**的程式錯誤。
    空鍵不在 registry 裡，所以事件會走 BR3.2 的「記 ERROR 並丟棄」——
    留得下痕跡且不弄壞請求。這是刻意在這一層選擇降級而非快速失敗：
    `run_design_agent` 的 `request_key` 是必填關鍵字參數，缺鍵在入口端就會是
    TypeError，到不了這裡。
    """
    return ((config or {}).get("configurable") or {}).get(
        REQUEST_KEY_CONFIG_FIELD, ""
    )


async def _drain_progress(request_key: RequestKey) -> AsyncIterator[dict[str, str]]:
    """取出該請求已緩衝的進度事件，轉成 SSE 的 wire 形狀。

    U22：原本的簽章收一個 `asyncio.Queue`，而呼叫端傳的是模組層全域——**引數
    在呼叫當下才取值**，於是後到的請求覆寫全域之後，先到的請求讀到的是後到者
    的佇列。另外當全域已被設回 `None` 時，`None.get_nowait()` 拋 AttributeError
    讓另一個還在跑的請求崩潰。現在改收 `request_key`，由 ProgressChannel 以鍵
    界定可取到的集合；鍵不存在或已關閉時它回空迭代器而不是崩潰（BR2.4）。
    """
    async for event in ProgressChannel.drain(request_key):
        yield event.as_dict()


def _read_earlier_utterances(context: DesignContext) -> list[str]:
    """取出本人對大腦說過、關於這個對象的話；讀取失敗時視為沒有（NFR7.6）。"""
    if not context.include_utterances:
        return []
    try:
        return design_conversations.read(context.user_id, context.target)
    except Exception:
        conversation_logger.warning(
            "design_conversation_error action=read error=%s", current_error_label()
        )
        return []


def _save_utterance(context: DesignContext, messages: list[dict[str, str]]) -> bool:
    """保存這次的使用者原話；失敗時略過，不影響已經產出的圖（NFR7.6）。"""
    try:
        return design_conversations.append(
            context.user_id, context.target, messages[-1].get("content", "")
        )
    except Exception:
        conversation_logger.warning(
            "design_conversation_error action=write error=%s", current_error_label()
        )
        return False


async def run_design_agent(
    messages: list[dict[str, str]],
    current_xml: str | None = None,
    *,
    request_key: RequestKey,
    design_context: DesignContext,
) -> AsyncIterator[dict[str, str]]:
    """執行 Design Agent，逐則 yield SSE 事件 `{type, content}`。

    兩個必填關鍵字參數，刻意沒有預設值，缺少時立即失敗：
      - `design_context`：這次產圖屬於誰、哪一張圖、從哪個入口來。本函式不保留
        任何跨請求的狀態；前文只有附上的對話，以及同一人、同一對象對大腦說過
        的話（BR2.1）。大腦入口只取最後一則使用者訊息作為這次的要求，成功時
        保存那一則原話（BR3.2）。
      - `request_key`：進度通道的隔離鍵，必須 per-request。通道的 `open`／
        `close` 由**入口端**的 `try/finally` 擁有，本函式只把鍵傳下去並讀取。
    """
    if not isinstance(design_context, DesignContext):
        raise TypeError("產圖必須指明使用者與對象")
    if design_context.entry == "brain":
        messages = [m for m in messages if m.get("role") == "user"][-1:]

    earlier: list[str] = []
    outcome = RunOutcome()
    saved = False
    try:
        configure_provider_env()
        if not llm_auth_ready():
            event = {"type": "error", "content": auth_error_message()}
            outcome.observe(event)
            yield event
            return
        earlier = _read_earlier_utterances(design_context)
        events = _stream_design(messages, current_xml, earlier, request_key, outcome)
        async with aclosing(events):
            async for event in events:
                outcome.observe(event)
                yield event
        outcome.finish()
        if design_context.entry == "brain" and messages and outcome.succeeded:
            saved = _save_utterance(design_context, messages)
    finally:
        # 中斷時也會到這裡，記為一次失敗（NFR5.2）。
        diagram_id = design_context.target.diagram_id
        conversation_logger.info(
            "design_run entry=%s user_id=%s diagram_id=%s success=%s included=%d saved=%s",
            design_context.entry,
            design_context.user_id,
            "-" if diagram_id is None else diagram_id,
            str(outcome.succeeded).lower(),
            len(earlier),
            str(saved).lower(),
        )


async def _stream_design(
    messages: list[dict[str, str]],
    current_xml: str | None,
    earlier_utterances: Sequence[str],
    request_key: RequestKey,
    outcome: RunOutcome,
) -> AsyncIterator[dict[str, str]]:
    """呼叫 AI 與產圖工具，把過程轉成事件；工具參數不合格時記到 `outcome`。"""
    system_prompt = build_system_prompt(current_xml, earlier_utterances)
    user_prompt = format_user_prompt(messages)

    graph = build_graph().compile()

    initial_state = {
        "messages": [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt)
        ]
    }

    # 工具以注入的 RunnableConfig 讀這個鍵（見 _request_key_from_config）。
    config = {"configurable": {REQUEST_KEY_CONFIG_FIELD: request_key}}

    seen = len(initial_state["messages"])
    try:
        async for event in graph.astream(initial_state, config=config, stream_mode="values"):
            new_messages = event["messages"][seen:]
            seen = len(event["messages"])
            if any(isinstance(m, ToolMessage) and m.status == "error" for m in new_messages):
                outcome.tool_rejected()

            # yield any queued events from the tools
            async for q_event in _drain_progress(request_key):
                yield q_event

            last_message = event["messages"][-1]
            if isinstance(last_message, AIMessage) and not last_message.tool_calls:
                msg_content = last_message.content
                if isinstance(msg_content, list):
                    text_parts = []
                    for part in msg_content:
                        if isinstance(part, str):
                            text_parts.append(part)
                        elif isinstance(part, dict) and "text" in part:
                            text_parts.append(part["text"])
                    msg_content = "".join(text_parts)
                elif not isinstance(msg_content, str):
                    msg_content = str(msg_content)
                yield {"type": "message", "content": msg_content}

        # drain one last time
        async for q_event in _drain_progress(request_key):
            yield q_event

    except Exception:
        # 例外原文不寫進日誌也不送往畫面：日誌只記錯誤類別，這一則 yield 直送
        # SSE 給使用者，必須是固定字串（BR3.1／SEC-2／AC13.1.3）。
        logger.error("Design Agent 執行失敗 error=%s", current_error_label())
        yield {"type": "error", "content": "發生未預期錯誤，請稍後再試。"}
    # 注意：通道的清除由入口端的 try/finally 擁有（BR2.1），本檔不得代為 close——原本這裡把那個模組層全域設回 None，
    # 既非清除也非隔離（它沒有 per-key 可刪），而且正是它讓另一個還在跑的
    # 請求的 drain 崩潰（對 None 呼叫 get_nowait 拋 AttributeError）。
