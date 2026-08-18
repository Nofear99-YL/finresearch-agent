"""TushareProvider：真实数据源（股票列表/日线行情/财务指标）。

- 依赖环境变量 TUSHARE_TOKEN，未配置时 available()=False，自动回退备用源。
- 所有字段统一为 app.schemas 口径（金额亿元、比率百分数）。
- TODO(需要 Token 验证)：字段映射与东财/巨潮口径存在差异时需逐项校准；
  财务指标以定期报告披露日（publish_date）为准，避免未来函数。
"""
from __future__ import annotations

import logging

from app.core.config import settings
from app.providers.base import BaseProvider, ProviderUnavailableError
from app.schemas.stock import AnnouncementItem, FinancialMetricView, PricePoint, StockInfo

logger = logging.getLogger(__name__)

try:
    import tushare as ts  # type: ignore
except ImportError:  # pragma: no cover
    ts = None


class TushareProvider(BaseProvider):
    name = "tushare"

    def __init__(self) -> None:
        self._pro = None

    def available(self) -> bool:
        if ts is None or not (settings.tushare_token or "").strip():
            return False
        try:
            if self._pro is None:
                ts.set_token(settings.tushare_token)
                self._pro = ts.pro_api()
            return True
        except Exception as exc:  # pragma: no cover
            logger.warning("Tushare init failed: %s", exc)
            return False

    def _require(self):
        if not self.available():
            raise ProviderUnavailableError("Tushare 不可用：缺少 TUSHARE_TOKEN 或依赖未安装")

    def search_stocks(
        self,
        keyword: str | None = None,
        industry: str | None = None,
        market: str | None = None,
    ) -> list[StockInfo]:
        self._require()
        exchange_map = {"SH": "SSE", "SZ": "SZSE", "BJ": "BSE"}
        results: list[StockInfo] = []
        exchanges = [exchange_map[m] for m in (["SH", "SZ", "BJ"] if not market else [market])]
        for exch in exchanges:
            df = self._pro.stock_basic(exchange=exch, list_status="L")
            for _, r in df.iterrows():
                code_6 = str(r["ts_code"]).split(".")[0]
                ind = str(r.get("industry") or "")
                name = str(r.get("name") or "")
                if industry and industry not in ind and ind not in industry:
                    continue
                if keyword:
                    kw = keyword.strip().lower()
                    if kw and kw not in name.lower() and kw not in code_6:
                        continue
                results.append(
                    StockInfo(
                        code=str(r["ts_code"]),
                        name=name,
                        industry=ind,
                        market=str(r["ts_code"]).split(".")[1],
                        list_date=str(r.get("list_date") or "") or None,
                        status="listed",
                        is_st=str(r.get("name") or "").startswith(("ST", "*ST")),
                    )
                )
        # 限制数量，避免超大响应
        return results[:500]

    def get_stock_profile(self, code: str) -> StockInfo | None:
        self._require()
        code_6 = code.split(".")[0]
        hits = self.search_stocks(keyword=code_6)
        return hits[0] if hits else None

    def get_daily_prices(
        self, code: str, start_date: str | None = None, end_date: str | None = None
    ) -> list[PricePoint]:
        self._require()
        start = (start_date or "20240101").replace("-", "")
        end = (end_date or "20251231").replace("-", "")
        df = self._pro.daily(ts_code=code, start_date=start, end_date=end)
        if df is None or df.empty:
            return []
        points: list[PricePoint] = []
        for _, r in df.sort_values("trade_date").iterrows():
            points.append(
                PricePoint(
                    code=code,
                    trade_date=f"{r['trade_date'][:4]}-{r['trade_date'][4:6]}-{r['trade_date'][6:]}",
                    open=round(float(r.get("open") or 0), 2),
                    high=round(float(r.get("high") or 0), 2),
                    low=round(float(r.get("low") or 0), 2),
                    close=round(float(r.get("close") or 0), 2),
                    pre_close=round(float(r.get("pre_close") or 0), 2),
                    change_pct=round(float(r.get("pct_chg") or 0), 2),
                    volume=float(r.get("vol") or 0),
                    amount=float(r.get("amount") or 0),
                    source="tushare",
                )
            )
        return points

    def get_financial_metrics(self, code: str, years: int = 3) -> list[FinancialMetricView]:
        """从 fina_indicator + income 获取年度指标。

        TODO(需要 Token 验证)：fina_indicator 的字段名随接口版本可能变化；
        roe/毛利/净利/负债率/现金流字段映射需在真实数据上校准。
        """
        self._require()
        code_6 = code.split(".")[0]
        years_list = []
        for y in range(2025 - years, 2025):
            years_list.append(f"{y}1231")
        # 财务指标（含估值快照）
        try:
            df = self._pro.fina_indicator(ts_code=code, start_date=years_list[0], end_date=years_list[-1])
        except Exception as exc:  # pragma: no cover
            logger.error("tushare fina_indicator failed for %s: %s", code, exc)
            df = None
        by_period: dict[str, dict] = {}
        if df is not None and not df.empty:
            for _, r in df.iterrows():
                period = f"{r['end_date'][:4]}-{r['end_date'][4:6]}-{r['end_date'][6:]}"
                by_period[period] = dict(r)
        income_df = None
        try:
            income_df = self._pro.income(ts_code=code, start_date=years_list[0], end_date=years_list[-1])
        except Exception as exc:  # pragma: no cover
            logger.error("tushare income failed for %s: %s", code, exc)
        metrics: list[FinancialMetricView] = []
        for period, data in sorted(by_period.items()):
            rev = income_df.loc[income_df["end_date"].astype(str) == period.replace("-", ""), "revenue"]
            np_ = income_df.loc[income_df["end_date"].astype(str) == period.replace("-", ""), "n_income"]
            metrics.append(
                FinancialMetricView(
                    code=code,
                    report_period=period,
                    report_type="annual",
                    period_label=f"{period[:4]}年报",
                    revenue=round(float(rev.iloc[0]) / 1e8, 2) if len(rev) else None,
                    net_profit=round(float(np_.iloc[0]) / 1e8, 2) if len(np_) else None,
                    roe=_safe_float(data.get("roe")),
                    gross_margin=_safe_float(data.get("grossprofit_margin")),
                    net_margin=_safe_float(data.get("netprofit_margin")),
                    debt_ratio=_safe_float(data.get("debt_to_assets")),
                    operating_cash_flow=_safe_float(data.get("ocfps")),
                    pe_ttm=_safe_float(data.get("pe_ttm")),
                    pb=_safe_float(data.get("pb")),
                    total_market_cap=_to_yi(data.get("total_mv")),  # tushare total_mv 单位为万元
                    source="tushare",
                )
            )
        return metrics

    def get_financial_statements(self, code: str) -> dict:
        self._require()
        return {"income": [], "balance": [], "cashflow": []}  # TODO: 明细报表实现

    def get_company_announcements(
        self,
        code: str,
        limit: int = 20,
        keyword: str | None = None,
        event_type: str | None = None,
    ) -> list[AnnouncementItem]:
        """Tushare 无免费公告接口，统一抛不可用，由备用源（AKShare/Mock）接管。"""
        raise ProviderUnavailableError("Tushare 不提供免费公告数据，请使用 AKShare 或 Mock")


def _safe_float(v):
    try:
        if v is None or v != v:  # NaN
            return None
        f = float(v)
        return round(f, 2)
    except (TypeError, ValueError):
        return None


def _to_yi(v):
    """万元 -> 亿元。"""
    f = _safe_float(v)
    return round(f / 1e4, 2) if f is not None else None
