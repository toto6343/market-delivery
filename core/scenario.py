"""시나리오 실행 → 비교용 핵심 값(순위·점수·판정·리포트 해시) 추출."""
from __future__ import annotations

import hashlib

from .tools import create_report


def run_scenario(inp: dict) -> dict:
    r = create_report(inp["gu"], inp["industry"], inp["budget_manwon"], inp.get("experience"),
                      inp.get("area_codes"), use_llm=False)
    if not r["ok"]:
        return {"ok": False, "error_code": r["error"]["code"]}
    cands = []
    for c in r["comparison"]["candidates"]:
        cands.append({
            "compare_rank": c["compare_rank"], "code": c["area"]["code"], "name": c["area"]["name"],
            "total": c["total"], "verdict": c["verdict"]["label"],
            "scores": {it["key"]: it["score"] for it in c["items"]},
            "statuses": {it["key"]: it["status"] for it in c["items"]},
            "budget_status": c["budget_check"]["status"] if c["budget_check"] else None,
            "risk_count": len(r["risks"][str(c["area"]["code"])]["notes"]),
        })
    return {"ok": True, "candidates": cands,
            "report_sha256": hashlib.sha256(r["report_markdown"].encode("utf-8")).hexdigest()}
