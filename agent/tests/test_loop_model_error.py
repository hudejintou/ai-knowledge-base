"""模型调用失败时，循环应返回 model_error 而不是抛出异常。"""

import unittest
from types import SimpleNamespace as NS

from agent.loop import run_agent
from agent.registry import Tool, ToolRegistry


class ModelErrorTests(unittest.TestCase):
    def test_model_failure_returns_model_error_with_partial_trace(self):
        registry = ToolRegistry()
        registry.register(Tool(
            "echo",
            {"name": "echo", "description": "回显", "parameters": {"type": "object", "properties": {}}},
            lambda: {"ok": True},
        ))

        # 第 1 次模型调用请求一次工具，第 2 次模拟上游故障
        call = NS(id="c1", function=NS(name="echo", arguments="{}"))
        responses = [NS(content=None, tool_calls=[call]), RuntimeError("upstream down")]

        def fake_chat(messages, tools=None):
            item = responses.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        result = run_agent("任意问题", registry, fake_chat)

        self.assertEqual(result["status"], "model_error")
        self.assertIsNone(result["answer"])
        # 第 1 步已经完成，应保留在 trace 中
        self.assertEqual(len(result["trace"]), 1)
        self.assertEqual(result["trace"][0]["calls"][0]["tool"], "echo")