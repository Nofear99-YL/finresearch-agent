"""评测系统测试：用例数量、自动评测执行、汇总指标。"""
from __future__ import annotations

from app.services.evaluation import run_evaluations, seed_evaluation_cases, summarize


def test_seed_cases_count():
    from app.core.database import SessionLocal
    from app.models import EvaluationCase

    seed_evaluation_cases()
    db = SessionLocal()
    try:
        n = db.query(EvaluationCase).count()
    finally:
        db.close()
    assert n >= 20


def test_run_evaluations_and_summary(service):
    summary = run_evaluations(service)
    assert summary["executed_cases"] >= 20
    assert 0 <= summary["intent_accuracy"] <= 100
    assert 0 <= summary["condition_parse_accuracy"] <= 100
    assert 0 <= summary["tool_success_rate"] <= 100
    assert 0 <= summary["calculation_pass_rate"] <= 100
    assert 0 <= summary["full_task_success_rate"] <= 100
    assert summary["avg_duration_ms"] >= 0
    assert summary["total_cases"] >= 20
    # 失败原因分布不应包含未知异常导致的整体崩溃
    assert "执行异常" not in summary["failure_distribution"]


def test_summary_without_run():
    s = summarize()
    assert s["total_cases"] >= 20
