"""实验 39：注入式失败下的 trace 保留验证（预注册）。只跑一条，写入 agent/e2e_runs/。"""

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
    calls = {"n": 0}

    def fail_on_second_call(messages, tools=None):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("injected failure (exp 39)")
        return chat(messages, tools)

    result = run_agent(QUESTION, build_registry(), fail_on_second_call)

    tool_result = None
    if result["trace"] and result["trace"][0]["calls"]:
        tool_result = result["trace"][0]["calls"][0]["result"]

    checks = {
        "status_is_model_error": result["status"] == "model_error",
        "answer_is_none": result["answer"] is None,
        "trace_length_is_1": len(result["trace"]) == 1,
        "step1_tool_ok": bool(tool_result) and "error" not in tool_result,
        "second_call_made": calls["n"] == 2,
    }
    record = {
        "experiment": 39,
        "time": datetime.now().isoformat(timespec="seconds"),
        "question": QUESTION,
        "checks": checks,
        "passed": all(checks.values()),
        **result,
    }
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = OUT_DIR / f"e2e_{stamp}_exp39.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    print(f"passed={record['passed']}，结果写入 {path}")


if __name__ == "__main__":
    main()