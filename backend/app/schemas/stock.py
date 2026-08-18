"""股票相关 Schema。"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

MARKETS = ("SH", "SZ", "BJ")

# 支持筛选的指标字段 -> 中文名
FILTER_FIELD_LABELS: dict[str, str] = {
    "pe": "PE(TTM)",
    "pb": "PB",
    "total_market_cap": "总市值(亿元)",
    "revenue": "营业收入(亿元)",
    "revenue_growth": "营收增长率(%)",
    "net_profit": "净利润(亿元)",
    "net_profit_growth": "净利润增长率(%)",
    "roe": "ROE(%)",
    "gross_margin": "毛利率(%)",
    "net_margin": "净利率(%)",
    "debt_ratio": "资产负债率(%)",
    "operating_cash_flow": "经营现金流(亿元)",
    "free_cash_flow": "自由现金流(亿元)",
    "fundamental_score": "综合评分",
}


def normalize_code(raw: str) -> str:
    """统一股票代码格式为 600519.SH / 000001.SZ / 830799.BJ。"""
    raw = raw.strip().upper().replace(" ", "")
    if "." in raw:
        parts = raw.split(".")
        code_part, suffix = parts[0], parts[1]
        if not code_part.isdigit():
            raise ValueError(f"非法股票代码: {raw}")
        return f"{code_part.zfill(6)}.{suffix}"
    if not raw.isdigit():
        raise ValueError(f"非法股票代码: {raw}")
    code_part = raw.zfill(6)
    if code_part.startswith(("60", "68", "9")):
        return f"{code_part}.SH"
    if code_part.startswith(("00", "30", "20")):
        return f"{code_part}.SZ"
    if code_part.startswith(("8", "4", "92")):
        return f"{code_part}.BJ"
    raise ValueError(f"无法识别市场后缀的股票代码: {raw}")


class StockInfo(BaseModel):
    code: str = Field(..., description="统一格式代码，如 600519.SH")
    name: str
    industry: str = ""
    market: Literal["SH", "SZ", "BJ"] = "SH"
    list_date: str | None = None
    status: str = "listed"
    is_st: bool = False

    @field_validator("code")
    @classmethod
    def _check_code(cls, v: str) -> str:
        return normalize_code(v)


class StockSearchParams(BaseModel):
    keyword: str | None = Field(default=None, max_length=64)
    industry: str | None = Field(default=None, max_length=64)
    market: Literal["SH", "SZ", "BJ"] | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class PricePoint(BaseModel):
    code: str = ""
    trade_date: str
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    pre_close: float | None = None
    change_pct: float | None = None
    volume: float | None = None
    amount: float | None = None
    source: str = "mock"
    fetched_at: str | None = None


class StockProfile(BaseModel):
    stock: StockInfo
    latest_price: PricePoint | None = None
    latest_metric: "FinancialMetricView | None" = None
    data_mode: str = "mock"
    disclaimer: str = "本系统仅用于研究与演示，不构成任何投资建议。"


class TrendPoint(BaseModel):
    """单一年度财务数据点（统一年度口径）。"""

    period: str  # 2024-12-31
    label: str   # 2024年报
    revenue: float | None = None
    revenue_yoy: float | None = None
    net_profit: float | None = None
    net_profit_yoy: float | None = None
    roe: float | None = None
    gross_margin: float | None = None
    net_margin: float | None = None
    debt_ratio: float | None = None
    operating_cash_flow: float | None = None
    free_cash_flow: float | None = None
    eps: float | None = None
    source: str = "mock"


class FinancialSummary(BaseModel):
    code: str
    name: str = ""
    trends: list[TrendPoint] = Field(default_factory=list)  # 按年度倒序
    latest_quarter: TrendPoint | None = None
    latest_valuation: dict = Field(default_factory=dict)  # pe_ttm/pb/total_market_cap/dividend_yield
    data_mode: str = "mock"
    data_date: str = ""
    warning: str | None = None


class FinancialMetricView(BaseModel):
    """财务指标视图（与 FinancialMetric 模型对应，供个股页/对比页使用）。"""

    code: str
    report_period: str
    report_type: str = "annual"
    period_label: str = ""
    revenue: float | None = None
    revenue_yoy: float | None = None
    net_profit: float | None = None
    net_profit_yoy: float | None = None
    roe: float | None = None
    gross_margin: float | None = None
    net_margin: float | None = None
    debt_ratio: float | None = None
    operating_cash_flow: float | None = None
    free_cash_flow: float | None = None
    pe_ttm: float | None = None
    pb: float | None = None
    total_market_cap: float | None = None
    eps: float | None = None
    source: str = "mock"


class AnnouncementItem(BaseModel):
    id: int | None = None
    code: str
    title: str
    announce_date: str
    event_type: str = "other"
    source: str = "mock"
    url: str | None = None
    content_summary: str | None = None


class AnnouncementQuery(BaseModel):
    code: str | None = None
    keyword: str | None = Field(default=None, max_length=64)
    event_type: str | None = None
    limit: int = Field(default=20, ge=1, le=50)


class PaginatedStockInfo(BaseModel):
    items: list[StockInfo]
    total: int
    page: int = 1
    page_size: int = 20
