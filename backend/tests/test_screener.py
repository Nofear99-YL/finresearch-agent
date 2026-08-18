"""确定性计算核心测试：筛选逻辑、空值/除零、单位、评分、排序。"""
from __future__ import annotations

import pytest

from app.schemas.screen import FilterCondition, ScreenRequest
from app.services import finance as fin
from app.services.screener import ScreenerService


def test_apply_condition_operators():
    row = {"roe": 15.5, "debt_ratio": 49.9, "pe": 12.0}
    assert fin.apply_condition(row, "roe", "gt", 15) is True
    assert fin.apply_condition(row, "roe", "gte", 15.5) is True
    assert fin.apply_condition(row, "debt_ratio", "lt", 50) is True
    assert fin.apply_condition(row, "pe", "lte", 12) is True
    assert fin.apply_condition(row, "pe", "eq", 12) is True
    assert fin.apply_condition(row, "pe", "neq", 10) is True
    assert fin.apply_condition(row, "roe", "between", [10, 16]) is True
    assert fin.apply_condition(row, "roe", "between", [16, 20]) is False


def test_apply_condition_null_excluded():
    """空值视为不满足条件（不参与筛选），绝不当作 0 处理。"""
    row = {"roe": None, "debt_ratio": 30.0}
    assert fin.apply_condition(row, "roe", "gte", 0) is False
    assert fin.apply_condition(row, "debt_ratio", "lt", 50) is True


def test_cagr_and_zero_guard():
    assert fin.cagr([100, 110, 121]) == pytest.approx(10.0)
    # 中间值为 0 视为数据点异常，CAGR 只依赖首尾有效值
    assert fin.cagr([100, 0, 121]) == pytest.approx(10.0)
    assert fin.cagr([0, 100, 200]) is None
    assert fin.cagr([]) is None
    assert fin.cagr([None, None]) is None
    assert fin.cagr([-100, -121]) is None  # 负值防御


def test_average_yoy_empty():
    assert fin.average_yoy([]) is None
    assert fin.average_yoy([None, 5.0]) == pytest.approx(5.0)


def test_build_screen_row_units_and_growth(service):
    metrics = service.get_financial_metrics("600519.SH", years=3)
    row = fin.build_screen_row(metrics, 3)
    # 金额单位为亿元：茅台营收约千亿级
    assert row["revenue"] and 100 < row["revenue"] < 5000
    # 比率单位为百分数
    assert 0 < row["roe"] < 60
    assert 0 < row["debt_ratio"] < 100
    assert row["revenue_growth"] is not None
    # 逐年增长列表长度 = 近 3 年
    assert len(row["revenue_yoy_list"]) == 3


def test_screen_end_to_end(service):
    screener = ScreenerService(service)
    request = ScreenRequest(
        markets=["SH", "SZ", "BJ"],
        period_years=3,
        filters=[
            FilterCondition(field="revenue_growth", operator="gt", value=0),
            FilterCondition(field="roe", operator="gte", value=15),
            FilterCondition(field="debt_ratio", operator="lt", value=50),
        ],
        sort_by="fundamental_score",
        descending=True,
        limit=30,
    )
    resp = screener.screen(request)
    assert resp.total >= 1
    for item in resp.items:
        # 结果必须逐条件满足
        assert item.roe >= 15
        assert item.debt_ratio < 50
        assert item.revenue_growth > 0
        assert item.source == "mock"
    # 排序：评分降序
    scores = [i.fundamental_score for i in resp.items]
    assert scores == sorted(scores, reverse=True)


def test_screen_industry_filter(service):
    screener = ScreenerService(service)
    resp = screener.screen(
        ScreenRequest(industry="半导体", markets=["SH", "SZ"], filters=[], limit=20)
    )
    assert resp.total >= 1
    for item in resp.items:
        assert "半导体" in item.industry


def test_screen_between_and_limit(service):
    screener = ScreenerService(service)
    resp = screener.screen(
        ScreenRequest(
            filters=[FilterCondition(field="roe", operator="between", value=[10, 25])],
            limit=5,
        )
    )
    assert len(resp.items) <= 5
    for item in resp.items:
        assert 10 <= item.roe <= 25


def test_screen_null_not_included(service):
    """缺少指标的股票不应出现在结果中（如京东方 ROE 很低，但必须真实计算）。"""
    screener = ScreenerService(service)
    resp = screener.screen(
        ScreenRequest(filters=[FilterCondition(field="roe", operator="gt", value=50)], limit=10)
    )
    for item in resp.items:
        assert item.roe > 50


def test_fundamental_score_range():
    zstats = {"roe": (10, 5), "debt_ratio": (50, 10), "revenue_growth": (10, 5)}
    row = {"roe": 10, "debt_ratio": 50, "revenue_growth": 10}
    score = fin.fundamental_score(row, zstats)
    assert 0 <= score <= 100
