"""实验 40：系统提示词对照（预注册）。10 题 × 2 版本 × 2 次，只改系统提示词。"""

import json
import re
from datetime import datetime
from pathlib import Path

from agent.loop import SYSTEM_PROMPT as PROMPT_A
from agent.loop import run_agent
from agent.model import chat
from agent.run_e2e import build_registry

OUT_DIR = Path(__file__).resolve().parent / "e2e_runs"
RUNS = 2

PROMPT_B = (
    "你是一个助手。只能依据工具返回的数据回答问题。"
    "回答中只能包含工具返回过的信息；工具没有返回的内容（例如天气现象、原因解释、"
    "穿衣或出行建议）不要补充。如果工具返回错误或没有数据，直接说明无法查询，不要猜测。"
)
VERSIONS = {"A": PROMPT_A, "B": PROMPT_B}

QUESTIONS = [
    "北京现在多少度？",
    "帮我算一下 (12 + 8) * 3 等于多少？",
    "读一下 notes.txt 里写了什么？",
    "火星城现在天气怎么样？",
    "东京现在天气怎么样？",
    "北京和上海现在哪个更冷？",
    "帮我算一下 100 除以 8 等于多少？",
    "帮我算一下 2 的 10 次方等于多少？",
    "读一下 missing.txt 里写了什么？",
    "你好，你是谁？",
]


def numbers_in(obj):
    text = json.dumps(obj, ensure_ascii=False)
    return sorted({n for n in re.findall(r"-?\d+(?:\.\d+)?", text)})


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    registry = build_registry()
    rows = []

    for version, prompt in VERSIONS.items():
        for qi, question in enumerate(QUESTIONS, 1):
            for run_no in range(1, RUNS + 1):
                result = run_agent(question, registry, chat, system_prompt=prompt)
                tool_results = [c["result"] for s in result["trace"] for c in s["calls"]]
                tool_numbers = numbers_in(tool_results)
                answer = result["answer"] or ""
                rows.append({
                    "version": version,
                    "q": qi,
                    "question": question,
                    "run": run_no,
                    "status": result["status"],
                    "tools": [c["tool"] for s in result["trace"] for c in s["calls"]],
                    "tool_results": tool_results,
                    "answer": result["answer"],
                    "auto_numbers_from_tools": tool_numbers,
                    "auto_numbers_in_answer": [n for n in tool_numbers if n in answer],
                })
                print(f"[{version}] q{qi} run{run_no} status={result['status']} "
                      f"tools={rows[-1]['tools']}", flush=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = OUT_DIR / f"prompt_compare_{stamp}_exp40.json"
    payload = {
        "experiment": 40,
        "time": datetime.now().isoformat(timespec="seconds"),
        "runs_per_question": RUNS,
        "prompt_A": PROMPT_A,
        "prompt_B": PROMPT_B,
        "rows": rows,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"结果写入 {path}")


if __name__ == "__main__":
    main()