"""股票基础信息表。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Stock(Base):
    __tablename__ = "stocks"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(16), nullable=False)          # 统一格式：600519.SH
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    industry: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    market: Mapped[str] = mapped_column(String(8), default="SH", nullable=False)  # SH/SZ/BJ
    list_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="listed", nullable=False)  # listed/suspended/delisted
    is_st: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_stocks_code", "code", unique=True),
        Index("ix_stocks_name", "name"),
        Index("ix_stocks_industry", "industry"),
        Index("ix_stocks_market", "market"),
    )
