"""评测中心路由。"""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from app.schemas.evaluation import EvaluationCaseList, EvaluationCaseView, EvaluationSummaryResponse
from app.services.evaluation import run_evaluations, seed_evaluation_cases, summarize
from app.core.database import SessionLocal
from app.models import EvaluationCase, EvaluationResult

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/evaluations", tags=["evaluations"])


@router.get("/summary", response_model=EvaluationSummaryResponse, summary="评测汇总指标")
def evaluation_summary():
    return summarize()


@router.get("/cases", response_model=EvaluationCaseList, summary="评测用例列表（含最近结果）")
def evaluation_cases():
    db = SessionLocal()
    try:
        cases = db.query(EvaluationCase).order_by(EvaluationCase.id).all()
        items: list[EvaluationCaseView] = []
        for c in cases:
            last = (
                db.query(EvaluationResult)
                .filter(EvaluationResult.case_id == c.id)
                .order_by(EvaluationResult.id.desc())
                .first()
            )
            items.append(
                EvaluationCaseView(
                    id=c.id, query=c.query, category=c.category,
                    expected_intent=c.expected_intent, notes=c.notes,
                    last_result={
                        "actual_intent": last.actual_intent if last else None,
                        "intent_correct": last.intent_correct if last else None,
                        "condition_parse_correct": last.condition_parse_correct if last else None,
                        "tool_success": last.tool_success if last else None,
                        "calculation_correct": last.calculation_correct if last else None,
                        "full_success": last.full_success if last else None,
                        "duration_ms": last.duration_ms if last else None,
                        "failure_reason": last.failure_reason if last else None,
                    } if last else None,
                )
            )
        return EvaluationCaseList(items=items, total=len(items))
    finally:
        db.close()


@router.post("/run", response_model=EvaluationSummaryResponse, summary="运行全部评测用例")
def run_all():
    try:
        return run_evaluations()
    except Exception as exc:
        logger.exception("评测执行失败")
        raise HTTPException(status_code=500, detail=f"评测执行失败: {exc}") from exc


@router.post("/seed", response_model=dict, summary="写入示例评测用例（幂等）")
def seed_cases():
    n = seed_evaluation_cases()
    return {"seeded": n, "message": f"新增 {n} 条用例（已有用例保持不变）"}
