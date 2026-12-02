"""评估命令：对比工具版与基线版（容错版）。

相对上一版只改两处，判定逻辑（拒答正确率、检索覆盖率）完全不变：
1. 单题出错（如网络超时）只记录该题的异常类型，不中断整个评估；
2. 每题完成后立即写入结果文件，中途失败或 Ctrl+C 时已完成的部分仍然保留。

用法（容器内）：
    docker compose exec web python manage.py eval_tools --suite eval --runs 1
"""

import json
import sys
from datetime import datetime
from pathlib import Path

from django.core.management.base import BaseCommand

from qa.agent import ask_with_tools
from qa.config import TOP_K
from qa.retrieval import retrieve_from_db
from qa.service import ask_with_db, embed_query

PROJECT_ROOT = Path(__file__).resolve().parents[4]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from rag.corpus import DOCS, EVAL_SET, HOLDOUT_SET, MULTI_SET  # noqa: E402

SUITES = {"eval": EVAL_SET, "holdout": HOLDOUT_SET, "multi": MULTI_SET}


def _coverage(required, retrieved_texts):
    """所需资料中被检索到的比例。required 为空时返回 None。"""
    if not required:
        return None
    hit = sum(1 for i in required if DOCS[i] in retrieved_texts)
    return hit / len(required)


def _summarize(records):
    """只统计完成的题目；出错的题目单独计数，不计入正确率。"""
    by_suite = {}
    for r in records:
        by_suite.setdefault(r["suite"], []).append(r)

    summary = {}
    for suite, rows in by_suite.items():
        done = [r for r in rows if "error" not in r]
        n = len(done)
        tool_cov = [r["tool_coverage"] for r in done if r["tool_coverage"] is not None]
        base_cov = [r["base_coverage"] for r in done if r["base_coverage"] is not None]
        summary[suite] = {
            "completed": n,
            "errors": len(rows) - n,
            "tool_refusal_accuracy": round(
                sum(r["tool_refused"] == r["should_refuse"] for r in done) / n, 4
            ) if n else None,
            "baseline_refusal_accuracy": round(
                sum(r["base_refused"] == r["should_refuse"] for r in done) / n, 4
            ) if n else None,
            "tool_coverage": round(sum(tool_cov) / len(tool_cov), 4) if tool_cov else None,
            "baseline_coverage": round(sum(base_cov) / len(base_cov), 4) if base_cov else None,
        }
    return summary


class Command(BaseCommand):
    help = "对比工具版与基线版（容错版）：单题出错不中断，每题完成后即时保存"

    def add_arguments(self, parser):
        parser.add_argument("--runs", type=int, default=1, help="每题重复次数")
        parser.add_argument(
            "--suite", action="append", choices=list(SUITES),
            help="只跑指定套件，可重复指定；默认全部",
        )
        parser.add_argument(
            "--ids", type=str, default=None,
            help="只跑指定题号（从 0 开始，指套件内顺序），逗号分隔，如 0,3,5",
        )

    def _run_one(self, suite, idx, case, run_no):
        question = case["question"]
        required = case["relevant"]
        should_refuse = not required

        tool = ask_with_tools(question)
        base_refused, _ = ask_with_db(question)
        base_hits = [t for t, _ in retrieve_from_db(embed_query(question), top_k=TOP_K)]

        return {
            "suite": suite,
            "index": idx,
            "question": question,
            "run": run_no,
            "required": required,
            "should_refuse": should_refuse,
            "tool_refused": tool["refused"],
            "base_refused": base_refused,
            "tool_coverage": _coverage(required, tool["retrieved"]),
            "base_coverage": _coverage(required, base_hits),
            "tool_queries": tool.get("queries", []),
        }

    def handle(self, *args, **options):
        runs = options["runs"]
        suites = options["suite"] or list(SUITES)
        wanted_ids = None
        if options["ids"]:
            wanted_ids = {int(x) for x in options["ids"].split(",") if x.strip()}

        cases = []
        for suite in suites:
            for idx, case in enumerate(SUITES[suite]):
                if wanted_ids is not None and idx not in wanted_ids:
                    continue
                cases.append((suite, idx, case))

        if not cases:
            self.stdout.write("没有匹配的题目，请检查 --suite 与 --ids")
            return

        out_dir = PROJECT_ROOT / "evals" / "runs"
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"tools_vs_baseline_v3_{datetime.now():%Y%m%d_%H%M%S}.json"
        started = datetime.now().isoformat(timespec="seconds")
        records = []

        def save():
            out = {
                "time": started,
                "runs_per_question": runs,
                "top_k": TOP_K,
                "suites": suites,
                "ids": sorted(wanted_ids) if wanted_ids is not None else None,
                "by_suite": _summarize(records),
                "results": records,
            }
            path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

        save()  # 先建文件，之后每题完成都覆盖更新
        for suite, idx, case in cases:
            for run_no in range(1, runs + 1):
                try:
                    record = self._run_one(suite, idx, case, run_no)
                    self.stdout.write(
                        f"[{suite}#{idx}] {case['question']} 应拒答={record['should_refuse']} "
                        f"工具拒答={record['tool_refused']} 基线拒答={record['base_refused']} "
                        f"工具覆盖={record['tool_coverage']} 基线覆盖={record['base_coverage']}"
                    )
                except Exception as exc:
                    # 只记录异常类型名，不记录异常内容，避免 Key 或响应内容进入结果文件
                    record = {
                        "suite": suite,
                        "index": idx,
                        "question": case["question"],
                        "run": run_no,
                        "required": case["relevant"],
                        "should_refuse": not case["relevant"],
                        "error": type(exc).__name__,
                    }
                    self.stdout.write(
                        f"[{suite}#{idx}] {case['question']} 出错：{type(exc).__name__}，已跳过"
                    )
                records.append(record)
                sys.stdout.flush()
                save()

        self.stdout.write("")
        for suite, s in _summarize(records).items():
            self.stdout.write(
                f"[{suite}] 完成 {s['completed']} 题，出错 {s['errors']} 题 | "
                f"拒答正确率 工具={s['tool_refusal_accuracy']} 基线={s['baseline_refusal_accuracy']} | "
                f"覆盖率 工具={s['tool_coverage']} 基线={s['baseline_coverage']}"
            )
        self.stdout.write(f"结果已保存（容器内路径）：{path}")