"""实验 35：max_steps 路径的真实模型验证。只跑一条，写入 agent/e2e_runs/。"""

import json
from datetime import datetime
from pathlib import Path

from agent.loop import run_agent
from agent.model import chat
from agent.run_e2e import build_registry

OUT_DIR = Path(__file__).resolve().parent / "e2e_runs"
QUESTION = "北京现在多少度？"


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    final_request_tools = []  # 记录每次模型调用时是否带了 tools 参数

    def recording_chat(messages, tools=None):
        final_request_tools.append(tools is not None)
        return chat(messages, tools)

    result = run_agent(QUESTION, build_registry(), recording_chat, max_steps=1)

    checks = {
        "status_is_max_steps": result["status"] == "max_steps",
        "trace_length_is_1": len(result["trace"]) == 1,
        "final_call_without_tools": final_request_tools[-1] is False,
        "answer_non_empty": bool(result["answer"]),
    }
    record = {
        "experiment": 35,
        "time": datetime.now().isoformat(timespec="seconds"),
        "question": QUESTION,
        "checks": checks,
        "passed": all(checks.values()),
        **result,
    }
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = OUT_DIR / f"e2e_{stamp}_exp35.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(checks, ensure_ascii=False, indent=2))
    print(f"passed={record['passed']}，结果写入 {path}")


if __name__ == "__main__":
    main()