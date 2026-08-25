#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from health_qa.application import HealthQAApplication  # noqa: E402


app = HealthQAApplication(ROOT)
cases = [
    "久坐腰疼直不起来",
    "脖子酸肩膀硬",
    "鼠标手怎么缓解",
    "便秘吃什么药",
    "高血压怎么控制",
    "胸痛呼吸困难",
]
results = []
for query in cases:
    payload = app.answer_service.answer(query)
    results.append(
        {
            "query": query,
            "status": payload["status"],
            "primary": (payload.get("primary") or {}).get("record_id"),
            "related": [item["record_id"] for item in payload.get("related", [])],
        }
    )
print(json.dumps(results, ensure_ascii=False, indent=2))
