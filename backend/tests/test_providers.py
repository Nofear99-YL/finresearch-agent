"""Provider 与数据服务测试：确定性、代码格式、缓存优先、主备切换、不编造数据。"""
from __future__ import annotations

import pytest

from app.providers.base import DataSourceError, ProviderUnavailableError
from app.providers.mock import MockProvider
from app.schemas.stock import normalize_code


def test_normalize_code_formats():
    assert normalize_code("600519") == "600519.SH"
    assert normalize_code("000001") == "000001.SZ"
    assert normalize_code("830799") == "830799.BJ"
    assert normalize_code("600519.sh") == "600519.SH"
    assert normalize_code("000858.SZ") == "000858.SZ"
    with pytest.raises(ValueError):
        normalize_code("abcdef")


def test_mock_provider_deterministic():
    a = MockProvider().get_financial_metrics("600519.SH", years=3)
    b = MockProvider().get_financial_metrics("600519.SH", years=3)
    assert [m.revenue for m in a] == [m.revenue for m in b]


def test_mock_provider_data_completeness():
    metrics = MockProvider().get_financial_metrics("600519.SH", years=5)
    annuals = [m for m in metrics if m.report_type == "annual"]
    assert len(annuals) == 5
    for m in annuals:
        assert m.revenue and m.net_profit and m.roe and m.debt_ratio is not None
        assert m.source == "mock"


def test_mock_provider_search():
    hits = MockProvider().search_stocks(keyword="茅台")
    assert any(h.code == "600519.SH" for h in hits)
    sh = MockProvider().search_stocks(market="SH")
    assert all(h.market == "SH" for h in sh)
    semis = MockProvider().search_stocks(industry="半导体")
    assert all("半导体" in h.industry for h in semis)


def test_mock_prices_and_announcements():
    prices = MockProvider().get_daily_prices("600519.SH")
    assert len(prices) > 200
    assert all(p.source == "mock" for p in prices)
    anns = MockProvider().get_company_announcements("600519.SH", limit=10)
    assert 0 < len(anns) <= 10
    assert all(a.source == "mock" for a in anns)


def test_service_cache_second_call_no_provider_hit(service):
    """第二次读取应命中 SQLite 缓存（不重复访问数据源）。"""
    calls = {"n": 0}

    class CountingProvider(MockProvider):
        name = "counting"

        def get_financial_metrics(self, code, years=3):
            calls["n"] += 1
            return super().get_financial_metrics(code, years)

    from app.services.stock_data import StockDataService

    svc = StockDataService(settings=service.settings, providers=[CountingProvider()],
                           session_factory=service.session_factory)
    svc.get_financial_metrics("000858.SZ", years=3)
    n1 = calls["n"]
    svc.get_financial_metrics("000858.SZ", years=3)
    assert calls["n"] == n1  # 命中缓存，未再调用数据源


def test_provider_fallback_on_failure(service):
    """主数据源失败时自动切换备用源。"""

    class BrokenProvider(MockProvider):
        name = "broken"

        def get_financial_metrics(self, code, years=3):
            raise ProviderUnavailableError("模拟主源故障")

    from app.services.stock_data import StockDataService

    svc = StockDataService(settings=service.settings, providers=[BrokenProvider(), MockProvider()],
                           session_factory=service.session_factory)
    metrics = svc.get_financial_metrics("600519.SH", years=3)
    assert len(metrics) >= 3


def test_all_providers_fail_no_fabrication(service):
    """全部数据源失败时必须抛错，绝不编造数据。"""

    class BrokenProvider(MockProvider):
        name = "broken"

        def get_financial_metrics(self, code, years=3):
            raise ProviderUnavailableError("全部故障")

    from app.services.stock_data import StockDataService

    svc = StockDataService(settings=service.settings, providers=[BrokenProvider()],
                           session_factory=service.session_factory)
    # 使用缓存中不存在的股票，确保走到数据源层
    with pytest.raises(DataSourceError):
        svc.get_financial_metrics("999999.SH", years=3)


def test_service_profile_and_price(service):
    profile = service.get_stock_profile("600519.SH")
    assert profile is not None and profile.name == "贵州茅台"
    price = service.get_latest_price("600519.SH")
    assert price is not None and price.close > 0
