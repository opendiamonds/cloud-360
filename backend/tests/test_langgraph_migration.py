import unittest
from unittest.mock import patch, MagicMock

from langchain_core.messages import HumanMessage, AIMessage

from services.design_agent import build_graph

class TestLangGraphMigration(unittest.IsolatedAsyncioTestCase):
    @patch("services.design_agent.ChatAnthropic")
    @patch("services.design_agent.get_design_model_name")
    @patch("services.design_agent.configure_provider_env")
    async def test_graph_runs_do_not_share_messages(self, mock_env, mock_model, mock_chat):
        """
        @purpose 同一個流程圖執行兩次，第二次看不到第一次的訊息（BR2.1）
        @given 設計代理的流程圖，AI 以替身取代
        @step 以第一句話執行，再以第二句話執行 | 兩次都正常結束
        @step 檢視第二次送給 AI 的訊息 | 只有第二句話
        @pass 流程圖不保留跨次執行的訊息
        @story US3.6 AC3.6.1、AC3.6.2
        """
        mock_model.return_value = "claude-3-5-sonnet-20240620"

        sent = []
        mock_llm_instance = MagicMock()
        async def mock_ainvoke(messages, *args, **kwargs):
            sent.append([m.content for m in messages])
            return AIMessage(content="I understand. I will help you.")
        mock_llm_instance.ainvoke = mock_ainvoke

        mock_llm_instance.bind_tools.return_value = mock_llm_instance
        mock_chat.return_value = mock_llm_instance

        graph = build_graph().compile()
        for text in ("Hello!", "Follow up"):
            state = await graph.ainvoke({"messages": [HumanMessage(content=text)]})
            self.assertEqual(len(state["messages"]), 2)

        self.assertEqual(sent, [["Hello!"], ["Follow up"]])

if __name__ == "__main__":
    unittest.main()
