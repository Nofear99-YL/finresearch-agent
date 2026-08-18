"""Agent 工具层：包装 StockDataService，带一次自动重试（失败时回退 Mock 并标记 retried）。

这些是 Agent 可调用的确定性工具；大模型不直接接触数据源。
"""
from __future__ import annotations

import logging
from typing import Any

from app.core.config import get_settings
from app.schemas.screen import ScreenRequest
from app.schemas.stock import AnnouncementItem, FinancialMetricView, PricePoint, StockInfo
from app.services.screener import ScreenerService
from app.services.stock_data import StockDataService

logger = logging.getLogger(__name__)


class ToolResult:
    def __init__(self, data: Any, retried: int = 0) -> None:
        self.data = data
        self.retried = retried


def _fallback_service() -> StockDataService:
    """Mock-only 兜底服务（真实源失败时使用）。"""
    from app.providers.mock import MockProvider

    return StockDataService(settings=get_settings(), providers=[MockProvider()])


def call_with_retry(service: StockDataService, method: str, *args, **kwargs) -> ToolResult:
    """调用数据服务；失败一次后自动切换到 Mock-only 服务重试，并标记 retried=1。"""
    try:
        fn = getattr(service, method)
        return ToolResult(fn(*args, **kwargs), retried=0)
    except Exception as exc:
        logger.warning("工具 %s 失败，回退 Mock 重试: %s", method, exc)
        try:
            fn = getattr(_fallback_service(), method)
            data = fn(*args, **kwargs)
            return ToolResult(data, retried=1)
        except Exception as exc2:  # pragma: no cover
            raise RuntimeError(f"工具 {method} 全部数据源失败: {exc2}") from exc2


class StockTools:
    """对 Agent 暴露的工具集合。"""

    def __init__(self, service: StockDataService | None = None) -> None:
        self.service = service or StockDataService()

    def search_stocks(self, keyword: str | None = None, industry: str | None = None,
                      market: str | None = None) -> ToolResult:
        return call_with_retry(self.service, "search_stocks", keyword, industry, market)

    def get_profile(self, code: str) -> ToolResult:
        return call_with_retry(self.service, "get_stock_profile", code)

    def get_financial_metrics(self, code: str, years: int = 3) -> ToolResult:
        return call_with_retry(self.service, "get_financial_metrics", code, years)

    def get_latest_price(self, code: str) -> ToolResult:
        return call_with_retry(self.service, "get_latest_price", code)

    def get_announcements(self, code: str, limit: int = 20, keyword: str | None = None,
                          event_type: str | None = None) -> ToolResult:
        return call_with_retry(self.service, "get_company_announcements", code, limit, keyword, event_type)

    def screen(self, request: ScreenRequest) -> ToolResult:
        screener = ScreenerService(self.service)
        return ToolResult(screener.screen(request), retried=0)
