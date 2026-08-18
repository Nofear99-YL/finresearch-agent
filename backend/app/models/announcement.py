"""公司公告表。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Announcement(Base):
    __tablename__ = "announcements"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    announce_date: Mapped[str] = mapped_column(String(10), nullable=False)  # YYYY-MM-DD
    event_type: Mapped[str] = mapped_column(String(32), default="other", nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="mock", nullable=False)
    url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    content_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index("ix_ann_code_date", "code", "announce_date"),
        Index("ix_ann_code", "code"),
        Index("ix_ann_type", "event_type"),
    )
