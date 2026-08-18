"""多股对比 Schema。"""
from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from app.schemas.stock import normalize_code


class CompareRequest(BaseModel):
    codes: list[str] = Field(..., min_length=2, max_length=5, description="2-5 只股票代码")
    period_years: int = Field(default=3, ge=1, le=5)

    @field_validator("codes")
    @classmethod
    def _normalize(cls, v: list[str]) -> list[str]:
        out: list[str] = []
        for c in v:
            out.append(normalize_code(c))
        if len(set(out)) != len(out):
            raise ValueError("对比股票不能重复")
        return out


class CompareDimension(BaseModel):
    """统一周期、统一单位下的单维对比。"""

    dimension: str          # valuation/growth/profitability/solvency/cash_flow
    label: str
    unit: str = ""
    metrics: dict[str, float | str | None] = Field(default_factory=dict)  # code -> 数值


class CompareRow(BaseModel):
    code: str
    name: str
    industry: str = ""
    market: str = "SH"
    pe: float | None = None
    pb: float | None = None
    total_market_cap: float | None = None
    revenue_growth: float | None = None      # 近3年营收复合/平均增速
    net_profit_growth: float | None = None
    roe: float | None = None
    gross_margin: float | None = None
    net_margin: float | None = None
    debt_ratio: float | None = None
    operating_cash_flow: float | None = None
    ocf_to_net_profit: float | None = None   # 经营现金流/净利润（现金流质量）
    source: str = "mock"
    data_date: str = ""


class CompareResponse(BaseModel):
    request: CompareRequest
    rows: list[CompareRow] = Field(default_factory=list)
    dimensions: list[CompareDimension] = Field(default_factory=list)
    trends: dict[str, list] = Field(default_factory=dict)  # code -> [{period,label,revenue,net_profit,roe,...}]
    data_mode: str = "mock"
    notes: list[str] = Field(default_factory=list)
