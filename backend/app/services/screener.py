"""筛选服务：执行确定性筛选、个股财务摘要、多股对比。

所有计算由 finance.py 纯函数完成；本模块只做数据组装与校验。
"""
from __future__ import annotations

import logging
from datetime import datetime

from app.schemas.compare import CompareDimension, CompareRequest, CompareResponse, CompareRow
from app.schemas.screen import FilterCondition, ScreenRequest, ScreenResponse, ScreenResultItem
from app.schemas.stock import FinancialSummary, TrendPoint
from app.services import finance as fin
from app.services.stock_data import StockDataService

logger = logging.getLogger(__name__)

MAX_UNIVERSE = 200  # 单次筛选最多拉取指标候选数（防止全市场批量请求）


class ScreenerService:
    def __init__(self, data_service: StockDataService) -> None:
        self.data = data_service

    # ---------- 筛选 ----------
    def screen(self, request: ScreenRequest) -> ScreenResponse:
        # 1) 圈定候选集：行业过滤优先，否则全量已同步股票
        if request.industry:
            stocks = self.data.search_stocks(industry=request.industry, market=None)
        else:
            stocks = []
            for m in request.markets:
                stocks.extend(self.data.search_stocks(market=m))
        # 去重 + 限制数量
        seen: set[str] = set()
        candidates = []
        for s in stocks:
            if s.code not in seen:
                seen.add(s.code)
                candidates.append(s)
        candidates = candidates[:MAX_UNIVERSE]

        # 2) 拉取财务数据并构建筛选行
        rows: list[dict] = []
        for stock in candidates:
            try:
                metrics = self.data.get_financial_metrics(stock.code, years=request.period_years)
            except Exception as exc:  # 单只失败不阻断整体
                logger.warning("获取 %s 财务数据失败: %s", stock.code, exc)
                continue
            row = fin.build_screen_row(metrics, request.period_years)
            if not row:
                continue
            row["name"] = stock.name
            row["industry"] = stock.industry
            row["market"] = stock.market
            rows.append(row)

        # 3) 综合评分（基于候选集内标准化）
        zfields = ["roe", "revenue_growth", "net_profit_growth", "gross_margin",
                   "net_margin", "operating_cash_flow", "ocf_to_net_profit", "debt_ratio"]
        for f in zfields:
            vals = [r[f] for r in rows if r.get(f) is not None]
            if vals:
                import numpy as np

                arr = np.array(vals, dtype=float)
                mean, std = float(arr.mean()), float(arr.std())
            else:
                mean, std = 0.0, 0.0
            for r in rows:
                r["_z_" + f] = (mean, std)
        for r in rows:
            zstats = {f: r.pop("_z_" + f) for f in zfields}
            r["fundamental_score"] = fin.fundamental_score(r, zstats)

        # 4) 应用过滤条件
        filtered = rows
        for cond in request.filters:
            filtered = [r for r in filtered if fin.apply_condition(r, cond.field, cond.operator, cond.value)]
            # 「持续增长」语义：对增长类指标要求每一年 YoY 均满足
            if cond.field in ("revenue_growth", "net_profit_growth") and request.period_years >= 2:
                filtered = [
                    r for r in filtered if fin.sustained_growth_ok(r, cond.field, cond.operator, cond.value)
                ]

        # 5) 排序 + 截断
        sort_field = request.sort_by
        try:
            filtered.sort(
                key=lambda r: (r.get(sort_field) is None, r.get(sort_field) if r.get(sort_field) is not None else -1e18),
                reverse=request.descending,
            )
        except TypeError:
            pass
        filtered = filtered[: request.limit]

        items = [
            ScreenResultItem(
                code=r["code"], name=r["name"], industry=r["industry"], market=r["market"],
                latest_period=r.get("latest_period") or "", pe=r.get("pe"), pb=r.get("pb"),
                total_market_cap=r.get("total_market_cap"), revenue=r.get("revenue"),
                revenue_growth=r.get("revenue_growth"), net_profit=r.get("net_profit"),
                net_profit_growth=r.get("net_profit_growth"), roe=r.get("roe"),
                gross_margin=r.get("gross_margin"), net_margin=r.get("net_margin"),
                debt_ratio=r.get("debt_ratio"), operating_cash_flow=r.get("operating_cash_flow"),
                free_cash_flow=r.get("free_cash_flow"), fundamental_score=r.get("fundamental_score"),
                source=r.get("source") or "mock", data_date=r.get("data_date") or "",
            )
            for r in filtered
        ]

        notes = [
            f"指标口径：金额单位亿元，比率单位为百分数；成长性使用近 {request.period_years} 年复合增速，并校验逐年同比。",
            "缺失指标数据的股票不参与对应条件筛选。",
            f"共检查 {len(rows)} 只候选股票，命中 {len(items)} 只。",
        ]
        if self.data.data_mode == "mock":
            notes.append("当前为演示数据模式（Mock），数据仅供功能演示，不构成投资依据。")
        return ScreenResponse(
            query=request,
            total=len(items),
            items=items,
            data_mode=self.data.data_mode,
            computed_at=datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
            notes=notes,
        )

    # ---------- 个股财务摘要 ----------
    def stock_financials(self, code: str, name: str = "", years: int = 5) -> FinancialSummary:
        metrics = self.data.get_financial_metrics(code, years=years)
        annuals = fin.annual_rows(metrics)
        trends: list[TrendPoint] = []
        for m in annuals[: years]:
            trends.append(
                TrendPoint(
                    period=m.report_period, label=m.period_label,
                    revenue=m.revenue, revenue_yoy=m.revenue_yoy,
                    net_profit=m.net_profit, net_profit_yoy=m.net_profit_yoy,
                    roe=m.roe, gross_margin=m.gross_margin, net_margin=m.net_margin,
                    debt_ratio=m.debt_ratio, operating_cash_flow=m.operating_cash_flow,
                    free_cash_flow=m.free_cash_flow, eps=m.eps, source=m.source,
                )
            )
        latest = fin.latest_row(metrics)
        valuation: dict = {}
        if latest:
            valuation = {
                "pe_ttm": latest.pe_ttm, "pb": latest.pb,
                "total_market_cap": latest.total_market_cap, "eps": latest.eps,
            }
        q = fin.latest_quarter(metrics)
        latest_quarter_trend = None
        if q:
            latest_quarter_trend = TrendPoint(
                period=q.report_period, label=q.period_label, revenue=q.revenue,
                net_profit=q.net_profit, roe=q.roe, gross_margin=q.gross_margin,
                net_margin=q.net_margin, debt_ratio=q.debt_ratio,
                operating_cash_flow=q.operating_cash_flow, free_cash_flow=q.free_cash_flow,
                eps=q.eps, source=q.source,
            )
        warning = None
        if not annuals:
            warning = "未获取到该股票的年度财务数据，请确认代码或数据源可用性。"
        return FinancialSummary(
            code=code, name=name, trends=trends, latest_quarter=latest_quarter_trend,
            latest_valuation=valuation, data_mode=self.data.data_mode,
            data_date=self.data.data_date, warning=warning,
        )

    # ---------- 多股对比 ----------
    def compare(self, request: CompareRequest) -> CompareResponse:
        rows: list[CompareRow] = []
        trends_map: dict[str, list] = {}
        for code in request.codes:
            stock = self.data.get_stock_profile(code)
            metrics = self.data.get_financial_metrics(code, years=request.period_years)
            row = fin.build_screen_row(metrics, request.period_years)
            trends_map[code] = [
                {
                    "period": m.report_period, "label": m.period_label,
                    "revenue": m.revenue, "net_profit": m.net_profit, "roe": m.roe,
                    "gross_margin": m.gross_margin, "net_margin": m.net_margin,
                    "debt_ratio": m.debt_ratio, "operating_cash_flow": m.operating_cash_flow,
                    "source": m.source,
                }
                for m in fin.annual_rows(metrics)[: request.period_years]
            ]
            rows.append(
                CompareRow(
                    code=code,
                    name=stock.name if stock else code,
                    industry=stock.industry if stock else "",
                    market=stock.market if stock else "SH",  # type: ignore[arg-type]
                    pe=row.get("pe"), pb=row.get("pb"),
                    total_market_cap=row.get("total_market_cap"),
                    revenue_growth=row.get("revenue_growth"),
                    net_profit_growth=row.get("net_profit_growth"),
                    roe=row.get("roe"), gross_margin=row.get("gross_margin"),
                    net_margin=row.get("net_margin"), debt_ratio=row.get("debt_ratio"),
                    operating_cash_flow=row.get("operating_cash_flow"),
                    ocf_to_net_profit=row.get("ocf_to_net_profit"),
                    source=row.get("source") or "mock",
                    data_date=row.get("data_date") or "",
                )
            )
        dimensions = self._build_dimensions(rows)
        notes = [
            f"对比口径：统一采用近 {request.period_years} 年年报数据；金额亿元、比率百分数。",
            "估值使用最新一期数据；成长性为复合年均增速。",
        ]
        if self.data.data_mode == "mock":
            notes.append("当前为演示数据模式（Mock）。")
        return CompareResponse(
            request=request, rows=rows, dimensions=dimensions, trends=trends_map,
            data_mode=self.data.data_mode, notes=notes,
        )

    @staticmethod
    def _build_dimensions(rows: list[CompareRow]) -> list[CompareDimension]:
        def metrics_of(attrs: list[str]) -> dict:
            out: dict = {}
            for attr in attrs:
                for r in rows:
                    out[f"{r.code}.{attr}"] = getattr(r, attr)
            return out

        return [
            CompareDimension(
                dimension="valuation", label="估值能力", unit="倍 / 亿元",
                metrics=metrics_of(["pe", "pb", "total_market_cap"]),
            ),
            CompareDimension(
                dimension="growth", label="成长能力", unit="%",
                metrics=metrics_of(["revenue_growth", "net_profit_growth"]),
            ),
            CompareDimension(
                dimension="profitability", label="盈利能力", unit="%",
                metrics=metrics_of(["roe", "gross_margin", "net_margin"]),
            ),
            CompareDimension(
                dimension="solvency", label="偿债能力", unit="%",
                metrics=metrics_of(["debt_ratio"]),
            ),
            CompareDimension(
                dimension="cash_flow", label="现金流质量", unit="亿元 / 倍数",
                metrics=metrics_of(["operating_cash_flow", "ocf_to_net_profit"]),
            ),
        ]


_screener: ScreenerService | None = None


def get_screener_service() -> ScreenerService:
    global _screener
    if _screener is None:
        from app.services.stock_data import get_stock_service

        _screener = ScreenerService(get_stock_service())
    return _screener
