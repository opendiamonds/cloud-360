import asyncio
import os
import secrets
import sys

from services.design_agent import run_design_agent
from services.design_conversation import DesignContext, DesignTarget
from services.progress_channel import DuplicateChannelKey, ProgressChannel

async def main():
    print("=========================================")
    print("  LangGraph Agent CLI 測試模式")
    print("  輸入對話，輸入 'exit' 或 'quit' 離開")
    print("=========================================\n")
    
    # Check API Key
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        print("警告: 尚未設定 OPENROUTER_API_KEY，您可能需要先在 backend/.env 或終端機中設定它！")
        return

    # 前文由下面的 messages 提供；設計代理本身不保留對話。
    design_context = DesignContext(
        user_id=0,
        target=DesignTarget.for_work("cli-test-0001"),
        entry="dialog",
        include_utterances=False,
    )

    messages = []
    
    while True:
        try:
            user_input = input("\n使用者> ")
        except (KeyboardInterrupt, EOFError):
            break
            
        if user_input.lower() in ["exit", "quit"]:
            break
            
        if not user_input.strip():
            continue
            
        messages.append({"role": "user", "content": user_input})
        
        print("\nAgent> ", end="", flush=True)
        
        # U22：進度通道的鍵。per-request、來自密碼學安全隨機源（SEC-1）——
        # 這支 CLI 與另外兩個呼叫點用同一條規則，刻意不因為它是測試工具就用
        # 遞增計數器或固定字串。每一輪輸入各自鑄造一個新鍵。
        request_key = secrets.token_urlsafe(32)
        try:
            ProgressChannel.open(request_key)
        except DuplicateChannelKey:
            print("\n[錯誤] 進度通道的鍵重複，請重試。")
            continue

        replies = []
        try:
            async for event in run_design_agent(
                messages, request_key=request_key, design_context=design_context
            ):
                if event["type"] == "message":
                    replies.append(event["content"])
                    print(event["content"], end="", flush=True)
                elif event["type"] == "progress":
                    print(f"\n[進度] {event['content']}", end="", flush=True)
                elif event["type"] == "xml":
                    print(f"\n[產生 XML (長度: {len(event['content'])})]", end="", flush=True)
                elif event["type"] == "error":
                    print(f"\n[錯誤] {event['content']}", end="", flush=True)
            print()
            if replies:
                messages.append({"role": "assistant", "content": "\n".join(replies)})

        except Exception as e:
            print(f"\n[執行例外] {e}")
        finally:
            # BR2.1：含上方 except 的情形，鍵都必須被清掉。
            ProgressChannel.close(request_key)

if __name__ == "__main__":
    # Ensure working directory is backend/
    import os
    if not os.path.exists("services/design_agent.py"):
        print("請在 backend/ 目錄下執行此腳本！")
        sys.exit(1)
        
    asyncio.run(main())
