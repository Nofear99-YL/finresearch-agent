"""自然语言解析结果 Schema（LLM 输出的唯一合法形态）。

大模型只负责生成该结构化 JSON，禁止直接计算财务指标或决定筛选结果。
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.screen import FilterCondition, Market, ScreenRequest

IntentType = Literal["screen", "stock_detail", "compare", "announcement", "unsupported"]


class ParsedQuery(BaseModel):
    """intent_parser 节点输出的统一结构化意图。"""

    intent: IntentType = "screen"
    query: str = Field(..., max_length=500)
    markets: list[Market] = Field(default_factory=lambda: ["SH", "SZ", "BJ"])
    industry: str | None = Field(default=None, max_length=64)
    period_years: int = Field(default=3, ge=1, le=5)
    codes: list[str] = Field(default_factory=list, max_length=5, description="目标股票代码（统一格式）")
    names: list[str] = Field(default_factory=list, max_length=5, description="目标公司名称")
    filters: list[FilterCondition] = Field(default_factory=list, max_length=20)
    sort_by: str = Field(default="fundamental_score")
    descending: bool = True
    announcement_keyword: str | None = Field(default=None, max_length=64)
    announcement_event_type: str | None = None
    unsupported_reason: str | None = Field(default=None, description="intent=unsupported 时说明原因")

    def to_screen_request(self, limit: int = 50) -> ScreenRequest:
        return ScreenRequest(
            markets=self.markets,
            industry=self.industry,
            period_years=self.period_years,
            filters=self.filters,
            sort_by=self.sort_by,
            descending=self.descending,
            limit=limit,
        )

    def describe(self) -> str:
        parts = [f"意图: {self.intent}"]
        if self.codes:
            parts.append(f"代码: {','.join(self.codes)}")
        if self.names:
            parts.append(f"公司: {','.join(self.names)}")
        if self.industry:
            parts.append(f"行业: {self.industry}")
        for f in self.filters:
            parts.append(f.describe())
        if self.announcement_keyword:
            parts.append(f"公告关键词: {self.announcement_keyword}")
        if self.unsupported_reason:
            parts.append(f"不支持: {self.unsupported_reason}")
        return "；".join(parts)
