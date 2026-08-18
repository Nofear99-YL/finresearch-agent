"""筛选相关 Schema。

模型（LLM）只允许生成符合本 Schema 的结构化条件；
所有指标计算与筛选结果由确定性程序完成。
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Operator = Literal["gt", "gte", "lt", "lte", "eq", "neq", "between"]
Market = Literal["SH", "SZ", "BJ"]

VALID_FIELDS = {
    "pe", "pb", "total_market_cap", "revenue", "revenue_growth", "net_profit",
    "net_profit_growth", "roe", "gross_margin", "net_margin", "debt_ratio",
    "operating_cash_flow", "free_cash_flow", "fundamental_score",
}


class FilterCondition(BaseModel):
    field: str
    operator: Operator = "gte"
    value: float | list[float] | None = Field(default=None, description="between 时为 [min, max]")

    @field_validator("field")
    @classmethod
    def _check_field(cls, v: str) -> str:
        v = v.strip()
        if v not in VALID_FIELDS:
            raise ValueError(f"不支持的指标字段: {v}，可用: {sorted(VALID_FIELDS)}")
        return v

    @field_validator("operator")
    @classmethod
    def _check_op(cls, v: str) -> str:
        allowed = {"gt", "gte", "lt", "lte", "eq", "neq", "between"}
        if v not in allowed:
            raise ValueError(f"不支持的运算符: {v}")
        return v

    @model_validator(mode="after")
    def _check_value(self):
        if self.operator == "between":
            if not isinstance(self.value, list) or len(self.value) != 2:
                raise ValueError("between 运算符需要 [min, max] 两个数值")
            lo, hi = self.value
            if lo is None or hi is None or lo > hi:
                raise ValueError("between 区间非法")
        else:
            if not isinstance(self.value, (int, float)) or isinstance(self.value, bool):
                raise ValueError("非 between 运算符需要单个数值")
            if self.value is None:
                raise ValueError("value 不能为空")
            if self.field != "fundamental_score" and abs(float(self.value)) > 1e9:
                raise ValueError("数值超出合理范围")
        return self

    def describe(self) -> str:
        label = {
            "pe": "PE(TTM)", "pb": "PB", "total_market_cap": "总市值(亿元)",
            "revenue": "营收(亿元)", "revenue_growth": "营收增长率(%)",
            "net_profit": "净利润(亿元)", "net_profit_growth": "净利润增长率(%)",
            "roe": "ROE(%)", "gross_margin": "毛利率(%)", "net_margin": "净利率(%)",
            "debt_ratio": "资产负债率(%)", "operating_cash_flow": "经营现金流(亿元)",
            "free_cash_flow": "自由现金流(亿元)", "fundamental_score": "综合评分",
        }.get(self.field, self.field)
        op_map = {"gt": ">", "gte": "≥", "lt": "<", "lte": "≤", "eq": "=", "neq": "≠", "between": "∈"}
        if self.operator == "between":
            return f"{label} ∈ [{self.value[0]}, {self.value[1]}]"
        return f"{label} {op_map[self.operator]} {self.value}"


class ScreenRequest(BaseModel):
    markets: list[Market] = Field(default_factory=lambda: ["SH", "SZ", "BJ"])
    industry: str | None = Field(default=None, max_length=64)
    period_years: int = Field(default=3, ge=1, le=5, description="用于成长性判断的年度数")
    filters: list[FilterCondition] = Field(default_factory=list, max_length=20)
    sort_by: str = Field(default="fundamental_score", description="排序字段")
    descending: bool = True
    limit: int = Field(default=50, ge=1, le=100)

    @field_validator("markets")
    @classmethod
    def _check_markets(cls, v: list[str]) -> list[str]:
        allowed = {"SH", "SZ", "BJ"}
        for m in v:
            if m not in allowed:
                raise ValueError(f"非法市场: {m}")
        if not v:
            raise ValueError("markets 不能为空")
        return v

    @field_validator("sort_by")
    @classmethod
    def _check_sort(cls, v: str) -> str:
        if v not in VALID_FIELDS:
            raise ValueError(f"非法排序字段: {v}")
        return v

    def describe(self) -> str:
        parts = [f"市场: {','.join(self.markets)}"]
        if self.industry:
            parts.append(f"行业: {self.industry}")
        parts.append(f"周期: 近{self.period_years}年")
        for f in self.filters:
            parts.append(f.describe())
        return "；".join(parts)


class ScreenResultItem(BaseModel):
    code: str
    name: str
    industry: str = ""
    market: str = "SH"
    latest_period: str = ""
    pe: float | None = None
    pb: float | None = None
    total_market_cap: float | None = None
    revenue: float | None = None
    revenue_growth: float | None = None
    net_profit: float | None = None
    net_profit_growth: float | None = None
    roe: float | None = None
    gross_margin: float | None = None
    net_margin: float | None = None
    debt_ratio: float | None = None
    operating_cash_flow: float | None = None
    free_cash_flow: float | None = None
    fundamental_score: float | None = None
    source: str = "mock"
    data_date: str = ""


class ScreenResponse(BaseModel):
    query: ScreenRequest
    total: int
    items: list[ScreenResultItem]
    data_mode: str = "mock"
    computed_at: str = ""
    notes: list[str] = Field(default_factory=list, description="口径说明/警告")
