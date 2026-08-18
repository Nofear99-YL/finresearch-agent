"""数据源统一接口。

所有 Provider 实现同一组方法，返回统一 Schema（app.schemas.stock），
由 StockDataService 负责缓存与主备切换。任何 Provider 都不允许编造数据：
拿不到就抛异常或返回空，由上层明确提示。
"""
from __future__ import annotations

import abc

from app.schemas.stock import AnnouncementItem, FinancialMetricView, PricePoint, StockInfo


class DataSourceError(Exception):
    """所有数据源均失败或数据非法时抛出。"""


class ProviderUnavailableError(DataSourceError):
    """数据源不可用（缺少 Token / 依赖 / 权限）。"""


class BaseProvider(abc.ABC):
    """统一数据源接口。"""

    name: str = "base"

    @abc.abstractmethod
    def available(self) -> bool:
        """数据源当前是否可用（Token/依赖/网络前置条件）。"""

    def search_stocks(
        self,
        keyword: str | None = None,
        industry: str | None = None,
        market: str | None = None,
    ) -> list[StockInfo]:
        """模糊搜索股票（名称/代码）、按行业或市场过滤。"""
        raise NotImplementedError

    def get_stock_profile(self, code: str) -> StockInfo | None:
        """获取单只股票基础信息。"""
        raise NotImplementedError

    def get_daily_prices(
        self, code: str, start_date: str | None = None, end_date: str | None = None
    ) -> list[PricePoint]:
        """获取日线行情（前复权口径由实现方保证）。"""
        raise NotImplementedError

    def get_financial_metrics(self, code: str, years: int = 3) -> list[FinancialMetricView]:
        """获取近 N 年年度财务指标 + 最新季度指标。"""
        raise NotImplementedError

    def get_financial_statements(self, code: str) -> dict:
        """获取原始三大报表（dict 结构，供明细展示；可选实现）。"""
        raise NotImplementedError

    def get_company_announcements(
        self,
        code: str,
        limit: int = 20,
        keyword: str | None = None,
        event_type: str | None = None,
    ) -> list[AnnouncementItem]:
        """获取公司公告/新闻。"""
        raise NotImplementedError
