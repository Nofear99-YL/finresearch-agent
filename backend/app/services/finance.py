"""财务计算引擎：全部为确定性纯函数（Pandas/Numpy），大模型不参与任何计算。

统一口径：
- 金额：亿元
- 比率：百分数（如 roe=15.5 表示 15.5%）
- 年度指标以年报为准；估值以最新一期（年报或季报）为准
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from app.schemas.stock import FinancialMetricView


def _to_float(v: Any) -> float | None:
    try:
        if v is None or pd.isna(v):
            return None
        f = float(v)
        if np.isnan(f) or np.isinf(f):
            return None
        return f
    except (TypeError, ValueError):
        return None


def cagr(values: list[float | None]) -> float | None:
    """复合年均增长率（%）。首尾值需有效且首值>0，否则返回 None。"""
    vals = [_to_float(v) for v in values if _to_float(v) is not None]
    if len(vals) < 2:
        return None
    first, last = vals[0], vals[-1]
    if first <= 0:
        return None
    n = len(vals) - 1
    try:
        return round((last / first) ** (1 / n) * 100 - 100, 2)
    except (ValueError, ZeroDivisionError):
        return None


def average_yoy(values: list[float | None]) -> float | None:
    """多年同比增速的简单平均（%）。"""
    vals = [_to_float(v) for v in values if _to_float(v) is not None]
    if not vals:
        return None
    return round(float(np.mean(vals)), 2)


def annual_rows(metrics: list[FinancialMetricView]) -> list[FinancialMetricView]:
    """仅保留年报，按报告期倒序。"""
    rows = [m for m in metrics if m.report_type == "annual"]
    rows.sort(key=lambda m: m.report_period, reverse=True)
    return rows


def latest_annual(metrics: list[FinancialMetricView]) -> FinancialMetricView | None:
    rows = annual_rows(metrics)
    return rows[0] if rows else None


def latest_quarter(metrics: list[FinancialMetricView]) -> FinancialMetricView | None:
    q = [m for m in metrics if m.report_type == "quarterly"]
    q.sort(key=lambda m: m.report_period, reverse=True)
    return q[0] if q else None


def latest_row(metrics: list[FinancialMetricView]) -> FinancialMetricView | None:
    """最新一期（年报或季报），用于估值等快照字段。"""
    if not metrics:
        return None
    return max(metrics, key=lambda m: m.report_period)


def yearly_yoy(metrics: list[FinancialMetricView], field: str, years: int) -> list[float | None]:
    """近 N 个年度的 YoY 序列（新 -> 旧）。field: revenue_yoy / net_profit_yoy。"""
    rows = annual_rows(metrics)[:years]
    return [_to_float(getattr(m, field)) for m in rows]


def build_screen_row(metrics: list[FinancialMetricView], period_years: int) -> dict:
    """把一只股票的全部指标压缩为筛选行。

    - 财务比率/金额取最新年报
    - revenue_growth / net_profit_growth 取近 N 年 CAGR
    - 估值取最新一期
    """
    annual = latest_annual(metrics)
    latest = latest_row(metrics)
    if annual is None:
        return {}
    # 按时间正序（最早 -> 最新）取近 N 年年报，用于 CAGR
    annuals_recent = annual_rows(metrics)[: max(period_years, 2)]
    rev_series = [_to_float(m.revenue) for m in reversed(annuals_recent)]
    np_series = [_to_float(m.net_profit) for m in reversed(annuals_recent)]
    rev_growth = cagr(rev_series)
    np_growth = cagr(np_series)
    ocf = _to_float(annual.operating_cash_flow)
    np_ = _to_float(annual.net_profit)
    return {
        "code": annual.code,
        "latest_period": annual.report_period,
        "pe": _to_float(latest.pe_ttm if latest else annual.pe_ttm),
        "pb": _to_float(latest.pb if latest else annual.pb),
        "total_market_cap": _to_float(latest.total_market_cap if latest else annual.total_market_cap),
        "revenue": _to_float(annual.revenue),
        "revenue_growth": rev_growth,
        "revenue_yoy_list": yearly_yoy(metrics, "revenue_yoy", period_years),
        "net_profit": _to_float(annual.net_profit),
        "net_profit_growth": np_growth,
        "net_profit_yoy_list": yearly_yoy(metrics, "net_profit_yoy", period_years),
        "roe": _to_float(annual.roe),
        "gross_margin": _to_float(annual.gross_margin),
        "net_margin": _to_float(annual.net_margin),
        "debt_ratio": _to_float(annual.debt_ratio),
        "operating_cash_flow": ocf,
        "free_cash_flow": _to_float(annual.free_cash_flow),
        "eps": _to_float(annual.eps),
        "source": annual.source,
        "data_date": annual.report_period,
        "ocf_to_net_profit": round(ocf / np_, 2) if ocf is not None and np_ not in (None, 0) else None,
    }


def apply_condition(row: dict, field: str, operator: str, value) -> bool:
    """对单行执行单条件判断。缺失值一律视为不满足（并在 notes 中说明）。"""
    v = row.get(field)
    if v is None:
        return False
    try:
        if operator == "gt":
            return v > value
        if operator == "gte":
            return v >= value
        if operator == "lt":
            return v < value
        if operator == "lte":
            return v <= value
        if operator == "eq":
            return abs(v - value) < 1e-9
        if operator == "neq":
            return abs(v - value) >= 1e-9
        if operator == "between":
            lo, hi = value[0], value[1]
            return lo <= v <= hi
    except TypeError:
        return False
    return False


def sustained_growth_ok(row: dict, field: str, operator: str, value) -> bool:
    """「持续增长」语义：近 N 年每一年的 YoY 都满足同一条件。"""
    list_field = "revenue_yoy_list" if field == "revenue_growth" else "net_profit_yoy_list"
    yoy_list = row.get(list_field) or []
    if not yoy_list:
        return False
    for yoy in yoy_list:
        if yoy is None:
            return False
        if operator == "gt" and not (yoy > value):
            return False
        if operator == "gte" and not (yoy >= value):
            return False
        if operator == "lt" and not (yoy < value):
            return False
        if operator == "lte" and not (yoy <= value):
            return False
    return True


def fundamental_score(row: dict, zstats: dict[str, tuple[float, float]]) -> float | None:
    """综合基本面评分（0-100），基于候选集内标准化 z 值加权。

    zstats: field -> (mean, std)
    """
    weights = {
        "roe": 0.28,
        "revenue_growth": 0.18,
        "net_profit_growth": 0.10,
        "gross_margin": 0.10,
        "net_margin": 0.08,
        "operating_cash_flow": 0.06,
        "ocf_to_net_profit": 0.10,
        "debt_ratio": -0.10,
    }
    total = 0.0
    used_w = 0.0
    for field, w in weights.items():
        v = row.get(field)
        if v is None or field not in zstats:
            continue
        mean, std = zstats[field]
        z = (v - mean) / std if std and std > 1e-9 else 0.0
        total += w * z
        used_w += abs(w)
    if used_w == 0:
        return None
    # 映射到 0-100
    score = 50 + total / used_w * 25
    return round(float(np.clip(score, 0, 100)), 2)


def to_dataframe(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows)
