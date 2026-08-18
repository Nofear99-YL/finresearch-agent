"""评测用例与评测结果表。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class EvaluationCase(Base):
    __tablename__ = "evaluation_cases"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    # stock_code_identification / company_name_identification / industry_identification /
    # condition_parsing / comparison_task / financial_calculation / no_data / ambiguous / unsupported_request
    expected_intent: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    expected_conditions_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_codes: Mapped[str | None] = mapped_column(Text, nullable=True)  # 逗号分隔
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    case_id: Mapped[int] = mapped_column(Integer, nullable=False)
    task_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    actual_intent: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    intent_correct: Mapped[bool] = mapped_column(default=False, nullable=False)
    condition_parse_correct: Mapped[bool] = mapped_column(default=False, nullable=False)
    tool_success: Mapped[bool] = mapped_column(default=False, nullable=False)
    calculation_correct: Mapped[bool] = mapped_column(default=False, nullable=False)
    full_success: Mapped[bool] = mapped_column(default=False, nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_eval_result_case", "case_id"),
        Index("ix_eval_result_task", "task_id"),
    )
