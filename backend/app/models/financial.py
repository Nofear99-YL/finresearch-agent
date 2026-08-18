"""财务指标表。

统一口径约定（全项目一致）：
- 金额类字段单位为「亿元」（人民币）
- 比率类字段单位为「百分数」，如 roe=15.5 表示 15.5%
- report_period 为报告期末日期 YYYY-MM-DD；report_type 为 annual / quarterly
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FinancialMetric(Base):
    __tablename__ = "financial_metrics"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(16), nullable=False)
    report_period: Mapped[str] = mapped_column(String(10), nullable=False)   # 报告期末 YYYY-MM-DD
    report_type: Mapped[str] = mapped_column(String(16), default="annual", nullable=False)
    period_label: Mapped[str] = mapped_column(String(32), default="", nullable=False)  # 如 2024年报 / 2024Q3

    # 利润表（亿元）
    revenue: Mapped[float | None] = mapped_column(Float, nullable=True)
    revenue_yoy: Mapped[float | None] = mapped_column(Float, nullable=True)      # %
    net_profit: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_profit_yoy: Mapped[float | None] = mapped_column(Float, nullable=True)   # %
    eps: Mapped[float | None] = mapped_column(Float, nullable=True)              # 元

    # 盈利能力（%）
    roe: Mapped[float | None] = mapped_column(Float, nullable=True)
    gross_margin: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_margin: Mapped[float | None] = mapped_column(Float, nullable=True)

    # 偿债能力（%）
    debt_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)

    # 现金流（亿元）
    operating_cash_flow: Mapped[float | None] = mapped_column(Float, nullable=True)
    free_cash_flow: Mapped[float | None] = mapped_column(Float, nullable=True)

    # 估值
    pe_ttm: Mapped[float | None] = mapped_column(Float, nullable=True)
    pb: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_market_cap: Mapped[float | None] = mapped_column(Float, nullable=True)  # 亿元
    dividend_yield: Mapped[float | None] = mapped_column(Float, nullable=True)    # %

    # 数据治理
    publish_date: Mapped[str | None] = mapped_column(String(10), nullable=True)   # 财报发布日期
    source: Mapped[str] = mapped_column(String(32), default="mock", nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index("ix_fin_code_period", "code", "report_period", "report_type", unique=True),
        Index("ix_fin_code", "code"),
        Index("ix_fin_period", "report_period"),
    )
