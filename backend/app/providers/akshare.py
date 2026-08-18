"""AkShareProvider：备用真实数据源（公告、新闻、指数与部分行情）。

- akshare 接口频繁变更，这里全部以 try/except 包裹；
  任何接口失败都抛异常交回服务层切换下一个源，绝不静默编造。
- TODO(需要网络验证)：akshare 公告接口（stock_notice_report）字段随版本变化，
  部署时请按当前版本校准列名。
"""
from __future__ import annotations

import logging

from app.providers.base import BaseProvider, ProviderUnavailableError
from app.schemas.stock import AnnouncementItem, FinancialMetricView, PricePoint, StockInfo

logger = logging.getLogger(__name__)

try:
    import akshare as ak  # type: ignore
except ImportError:  # pragma: no cover
    ak = None


class AkShareProvider(BaseProvider):
    name = "akshare"

    def available(self) -> bool:
        return ak is not None

    def _require(self):
        if not self.available():
            raise ProviderUnavailableError("AKShare 不可用：依赖未安装")

    # 行情/财务等主数据由 Tushare 承担，AKShare 主要承担公告与新闻；
    # 以下方法保留统一接口，失败时明确报错。

    def search_stocks(self, keyword=None, industry=None, market=None) -> list[StockInfo]:
        raise ProviderUnavailableError("AKShare 不承担股票列表主数据，请使用 Tushare 或 Mock")

    def get_stock_profile(self, code: str) -> StockInfo | None:
        raise ProviderUnavailableError("AKShare 不承担个股档案主数据，请使用 Tushare 或 Mock")

    def get_daily_prices(
        self, code: str, start_date: str | None = None, end_date: str | None = None
    ) -> list[PricePoint]:
        self._require()
        code_6 = code.split(".")[0]
        adjust = "qfq"  # 前复权
        try:
            df = ak.stock_zh_a_hist(symbol=code_6, period="daily", adjust=adjust)
        except Exception as exc:  # pragma: no cover
            logger.warning("akshare daily failed for %s: %s", code, exc)
            raise ProviderUnavailableError(f"AKShare 日线获取失败: {exc}") from exc
        if df is None or df.empty:
            return []
        points: list[PricePoint] = []
        for _, r in df.iterrows():
            date_str = str(r.get("日期"))
            if start_date and date_str < start_date:
                continue
            if end_date and date_str > end_date:
                break
            points.append(
                PricePoint(
                    code=code,
                    trade_date=date_str,
                    open=round(float(r.get("开盘") or 0), 2),
                    high=round(float(r.get("最高") or 0), 2),
                    low=round(float(r.get("最低") or 0), 2),
                    close=round(float(r.get("收盘") or 0), 2),
                    pre_close=round(float(r.get("昨收") or 0), 2),
                    change_pct=round(float(r.get("涨跌幅") or 0), 2),
                    volume=float(r.get("成交量") or 0),
                    amount=float(r.get("成交额") or 0),
                    source="akshare",
                )
            )
        return points

    def get_financial_metrics(self, code: str, years: int = 3) -> list[FinancialMetricView]:
        # TODO: 使用 ak.stock_financial_analysis_indicator 等接口补齐
        raise ProviderUnavailableError("AKShare 财务指标为 TODO，请使用 Tushare 或 Mock")

    def get_financial_statements(self, code: str) -> dict:
        return {"income": [], "balance": [], "cashflow": []}  # TODO

    def get_company_announcements(
        self,
        code: str,
        limit: int = 20,
        keyword: str | None = None,
        event_type: str | None = None,
    ) -> list[AnnouncementItem]:
        """从巨潮资讯（cninfo）获取公告。

        TODO(需要网络验证)：stock_notice_report 接口返回列名随 akshare 版本变化。
        """
        self._require()
        code_6 = code.split(".")[0]
        try:
            df = ak.stock_notice_report(symbol=code_6)
        except Exception as exc:  # pragma: no cover
            logger.warning("akshare announcements failed for %s: %s", code, exc)
            raise ProviderUnavailableError(f"AKShare 公告获取失败: {exc}") from exc
        if df is None or df.empty:
            return []
        items: list[AnnouncementItem] = []
        for _, r in df.head(limit).iterrows():
            title = str(r.get("公告标题") or r.get("title") or "")
            date_raw = str(r.get("公告日期") or r.get("announcement_time") or "")[:10]
            if keyword and keyword not in title:
                continue
            items.append(
                AnnouncementItem(
                    code=code,
                    title=title,
                    announce_date=date_raw,
                    event_type=_infer_event_type(title),
                    source="akshare",
                    url=str(r.get("网址") or r.get("url") or "") or None,
                    content_summary=str(r.get("公告内容") or "")[:200] or None,
                )
            )
        return items


def _infer_event_type(title: str) -> str:
    for kw, etype in [
        ("报告", "财报"), ("分红", "分红"), ("回购", "回购"), ("减持", "减持"),
        ("增持", "增持"), ("合同", "重大合同"), ("高管", "高管变动"), ("人事", "高管变动"),
    ]:
        if kw in title:
            return etype
    return "其他"
