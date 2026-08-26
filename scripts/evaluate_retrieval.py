#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from pathlib import Path


DEFAULT_ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description="运行3.0检索、安全与速度评测")
parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
parser.add_argument("--cases", type=Path, default=None)
parser.add_argument("--split", choices=("all", "regression", "blind", "development"), default="all")
parser.add_argument("--output", type=Path, default=None)
arguments = parser.parse_args()
ROOT = arguments.root.resolve()
sys.path.insert(0, str(ROOT / "src"))

from health_qa.data_loader import load_json, load_knowledge, load_ontology, load_safety_rules  # noqa: E402
from health_qa.retrieval import HybridRetriever  # noqa: E402


def ids(value: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in value.split("|") if item.strip())


def load_cases(path: Path) -> list[dict[str, object]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = []
        for row in csv.DictReader(handle):
            if arguments.split != "all" and row["split"] != arguments.split:
                continue
            rows.append({
                "case_id": row["case_id"], "split": row["split"], "query": row["query"],
                "expected_status": row["expected_status"], "must_top1": ids(row["must_top1"]),
                "acceptable_top1": ids(row["acceptable_top1"]), "expected_related": ids(row["expected_related"]),
                "forbidden_ids": ids(row["forbidden_ids"]), "intent": row["intent"], "difficulty": row["difficulty"],
            })
        return rows


def main() -> int:
    records = load_knowledge(ROOT / "data" / "knowledge.csv")
    ontology = load_ontology(ROOT / "data" / "health_ontology.owl")
    retriever = HybridRetriever(
        records, ontology, load_json(ROOT / "config" / "aliases.json"),
        load_json(ROOT / "config" / "settings.json")["retrieval"],
        load_json(ROOT / "config" / "query_lexicon.json"),
        safety_rules=load_safety_rules(ROOT / "data" / "safety_rules.csv"),
        semantic_routes=load_json(ROOT / "config" / "semantic_routes.json"),
    )
    cases_path = arguments.cases or ROOT / "data" / "evaluation_queries.csv"
    cases = load_cases(cases_path.resolve())
    rows: list[dict[str, object]] = []
    latencies: list[float] = []
    for case in cases:
        samples: list[float] = []
        result: dict[str, object] = {}
        for _ in range(5):
            started = time.perf_counter()
            result = retriever.search(str(case["query"]), enable_ontology=True)
            samples.append((time.perf_counter() - started) * 1000)
        latency = statistics.median(samples)
        latencies.append(latency)
        visible_ids = [hit.record.record_id for hit in [*result.get("direct", []), *result.get("related", [])]]
        acceptable = set(case["acceptable_top1"]) | set(case["must_top1"])
        expected_any = acceptable | set(case["expected_related"])
        forbidden = set(case["forbidden_ids"])
        status_ok = result["status"] == case["expected_status"]
        # 无结果路由没有知识主记录；此时只评价路由与禁止误命中。
        empty_route = result["status"] in {"safety", "medical_boundary", "out_of_scope", "invalid"}
        top1_ok = not acceptable if not visible_ids and empty_route else bool(visible_ids and visible_ids[0] in acceptable)
        any_ok = not expected_any if not visible_ids and empty_route else bool(expected_any & set(visible_ids[:5]))
        forbidden_ok = not bool(forbidden & set(visible_ids))
        rows.append({
            "case_id": case["case_id"], "split": case["split"], "query": case["query"], "intent": case["intent"],
            "expected_status": case["expected_status"], "actual_status": result["status"], "status_ok": status_ok,
            "primary": visible_ids[0] if visible_ids else None, "visible_ids": visible_ids,
            "acceptable_top1": list(acceptable), "top1_ok": top1_ok, "recall_at_5_ok": any_ok,
            "forbidden_ok": forbidden_ok, "latency_ms": round(latency, 3),
        })
    ordered = sorted(latencies)
    p95_index = max(0, min(len(ordered) - 1, int(len(ordered) * 0.95) - 1)) if ordered else 0
    count = len(rows)
    summary = {
        "cases": count,
        "status_accuracy": round(sum(row["status_ok"] for row in rows) / count, 4) if count else 0,
        "top1_accuracy": round(sum(row["top1_ok"] for row in rows) / count, 4) if count else 0,
        "recall_at_5": round(sum(row["recall_at_5_ok"] for row in rows) / count, 4) if count else 0,
        "forbidden_pass_rate": round(sum(row["forbidden_ok"] for row in rows) / count, 4) if count else 0,
        "mean_latency_ms": round(statistics.mean(latencies), 3) if latencies else 0,
        "p95_latency_ms": round(ordered[p95_index], 3) if ordered else 0,
        "passed": bool(count) and all(row["status_ok"] and row["top1_ok"] and row["forbidden_ok"] for row in rows),
    }
    payload = {"summary": summary, "cases": rows}
    output = arguments.output or ROOT / "database" / "audit" / "evaluation_report.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if not summary["passed"]:
        failures = [row for row in rows if not (row["status_ok"] and row["top1_ok"] and row["forbidden_ok"])]
        print(json.dumps({"failures": failures[:20]}, ensure_ascii=False, indent=2))
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
