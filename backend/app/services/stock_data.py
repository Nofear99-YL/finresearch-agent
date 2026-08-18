"""StockDataService：统一数据服务层。

职责：
1. 优先读取 SQLite 缓存（LocalCache），命中且未过期则不访问外部数据源；
2. 缓存未命中/过期时按优先级调用主数据源（Tushare -> AKShare -> Mock）；
3. 主数据源失败自动切换备用源，全部失败抛出 DataSourceError，绝不编造数据；
4. 每条数据保存 source / data_date / report_period / fetched_at；
5. 统一股票代码（600519.SH）与统一字段口径（亿元 / 百分数）。
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.models import Announcement, DailyPrice, FinancialMetric, Stock
from app.providers.akshare import AkShareProvider
from app.providers.base import BaseProvider, DataSourceError, ProviderUnavailableError
from app.providers.mock import DATA_AS_OF, MockProvider
from app.providers.tushare import TushareProvider
from app.schemas.stock import AnnouncementItem, FinancialMetricView, PricePoint, StockInfo

logger = logging.getLogger(__name__)


def build_provider_chain(settings: Settings) -> list[BaseProvider]:
    """按配置优先级组装可用数据源链，Mock 恒可用兜底。"""
    providers: list[BaseProvider] = []
    if settings.data_mode.strip().lower() == "mock":
        return [MockProvider()]
    candidates: list[tuple[int, BaseProvider]] = [
        (settings.tushare_priority, TushareProvider()),
        (settings.akshare_priority, AkShareProvider()),
        (settings.mock_priority, MockProvider()),
    ]
    for _, p in sorted(candidates, key=lambda x: x[0]):
        if p.available():
            providers.append(p)
        else:
            logger.info("数据源 %s 不可用，已跳过", p.name)
    return providers


class StockDataService:
    def __init__(
        self,
        settings: Settings | None = None,
        session_factory=SessionLocal,
        providers: list[BaseProvider] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.session_factory = session_factory
        self.providers = providers if providers is not None else build_provider_chain(self.settings)

    # ---------- 工具 ----------
    def _session(self) -> Session:
        return self.session_factory()

    @property
    def data_mode(self) -> str:
        names = {p.name for p in self.providers}
        if names == {"mock"}:
            return "mock"
        return "mixed"

    @property
    def data_date(self) -> str:
        return DATA_AS_OF if self.data_mode == "mock" else datetime.utcnow().strftime("%Y-%m-%d")

    def _try_providers(self, method: str, *args, **kwargs):
        """按顺序尝试数据源，失败记录日志并切换；全部失败抛 DataSourceError。

        - 数据源返回 None/空 表示「无数据/未找到」，不视为失败；
        - 数据源抛异常视为失败，全部失败时抛 DataSourceError，绝不编造数据。
        """
        errors: list[str] = []
        for attempt in range(2):  # 有限重试
            for provider in self.providers:
                try:
                    fn = getattr(provider, method)
                    result = fn(*args, **kwargs)
                    if result is not None:
                        return result
                except (DataSourceError, NotImplementedError) as exc:
                    errors.append(f"{provider.name}:{exc}")
                    logger.warning("数据源 %s.%s 失败: %s", provider.name, method, exc)
                except Exception as exc:  # 网络/解析等未知错误
                    errors.append(f"{provider.name}:{exc}")
                    logger.error("数据源 %s.%s 未知错误: %s", provider.name, method, exc)
            if attempt == 0:
                logger.info("全部数据源未返回数据，重试一次: %s", args)
        if errors:
            raise DataSourceError(f"所有数据源均获取失败（{method}），不返回编造数据。详情: {'; '.join(errors[:4])}")
        # 全部返回 None：视为「未找到」，返回 None 由上层处理（如 404）
        return None

    # ---------- 股票搜索 ----------
    def search_stocks(
        self,
        keyword: str | None = None,
        industry: str | None = None,
        market: str | None = None,
    ) -> list[StockInfo]:
        db = self._session()
        try:
            cached = self._query_cached_stocks(db, keyword, industry, market)
            if cached is not None:
                return cached
            # 缓存为空：同步基础股票列表（一次性批量，不在每次搜索时拉全市场）
            self.sync_stock_list(db)
            return self._query_cached_stocks(db, keyword, industry, market) or []
        finally:
            db.close()

    def _query_cached_stocks(
        self, db: Session, keyword: str | None, industry: str | None, market: str | None
    ) -> list[StockInfo] | None:
        if db.query(Stock).count() == 0:
            return None
        q = select(Stock)
        if keyword:
            kw = keyword.strip()
            q = q.where((Stock.name.like(f"%{kw}%")) | (Stock.code.like(f"%{kw.upper()}%")))
        if industry:
            q = q.where((Stock.industry.like(f"%{industry}%")) | (Stock.industry.like(f"%{industry}%")))
        if market:
            q = q.where(Stock.market == market)
        rows = db.execute(q.order_by(Stock.code).limit(200)).scalars().all()
        return [self._stock_to_schema(s) for s in rows]

    def get_stock_profile(self, code: str) -> StockInfo | None:
        db = self._session()
        try:
            stock = db.execute(select(Stock).where(Stock.code == code)).scalar_one_or_none()
            if stock is None:
                # 尝试从数据源获取并落库
                info = self._try_providers("get_stock_profile", code)
                if info is None:
                    return None
                stock = self._upsert_stock(db, info)
            return self._stock_to_schema(stock)
        finally:
            db.close()

    # ---------- 行情 ----------
    def get_daily_prices(
        self, code: str, start_date: str | None = None, end_date: str | None = None,
        max_points: int = 250,
    ) -> list[PricePoint]:
        db = self._session()
        try:
            cached = self._query_cached_prices(db, code, start_date, end_date)
            if cached is not None:
                return cached
            points = self._try_providers("get_daily_prices", code, start_date, end_date)
            self._upsert_prices(db, points)
            return points[-max_points:]
        finally:
            db.close()

    def _query_cached_prices(
        self, db: Session, code: str, start_date: str | None, end_date: str | None
    ) -> list[PricePoint] | None:
        cutoff = datetime.utcnow() - timedelta(days=self.settings.cache_price_ttl_days)
        latest = db.execute(
            select(DailyPrice.fetched_at).where(DailyPrice.code == code).order_by(DailyPrice.trade_date.desc()).limit(1)
        ).scalar_one_or_none()
        if latest is None or latest < cutoff:
            return None
        q = select(DailyPrice).where(DailyPrice.code == code)
        if start_date:
            q = q.where(DailyPrice.trade_date >= start_date)
        if end_date:
            q = q.where(DailyPrice.trade_date <= end_date)
        rows = db.execute(q.order_by(DailyPrice.trade_date)).scalars().all()
        if not rows:
            return None
        return [self._price_to_schema(r) for r in rows]

    def get_latest_price(self, code: str) -> PricePoint | None:
        db = self._session()
        try:
            row = db.execute(
                select(DailyPrice).where(DailyPrice.code == code).order_by(DailyPrice.trade_date.desc()).limit(1)
            ).scalar_one_or_none()
            if row:
                return self._price_to_schema(row)
        finally:
            db.close()
        prices = self.get_daily_prices(code)
        return prices[-1] if prices else None

    # ---------- 财务指标 ----------
    def get_financial_metrics(self, code: str, years: int = 3) -> list[FinancialMetricView]:
        db = self._session()
        try:
            cached = self._query_cached_financials(db, code, years)
            if cached is not None:
                return cached
            metrics = self._try_providers("get_financial_metrics", code, years)
            self._upsert_financials(db, metrics)
            return self._query_cached_financials(db, code, years) or metrics
        finally:
            db.close()

    def _query_cached_financials(self, db: Session, code: str, years: int) -> list[FinancialMetricView] | None:
        cutoff = datetime.utcnow() - timedelta(days=self.settings.cache_financial_ttl_days)
        latest = db.execute(
            select(FinancialMetric.fetched_at)
            .where(FinancialMetric.code == code)
            .order_by(FinancialMetric.report_period.desc())
            .limit(1)
        ).scalar_one_or_none()
        if latest is None or latest < cutoff:
            return None
        rows = db.execute(
            select(FinancialMetric)
            .where(FinancialMetric.code == code)
            .order_by(FinancialMetric.report_period.desc())
            .limit(years + 4)  # 年度 + 季度余量
        ).scalars().all()
        if not rows:
            return None
        return [self._financial_to_schema(r) for r in rows]

    def get_financial_statements(self, code: str) -> dict:
        return self._try_providers("get_financial_statements", code)

    # ---------- 公告 ----------
    def get_company_announcements(
        self,
        code: str,
        limit: int = 20,
        keyword: str | None = None,
        event_type: str | None = None,
    ) -> list[AnnouncementItem]:
        db = self._session()
        try:
            cached = self._query_cached_announcements(db, code, limit, keyword, event_type)
            if cached is not None:
                return cached
            items = self._try_providers("get_company_announcements", code, limit, keyword, event_type)
            self._upsert_announcements(db, items)
            return self._query_cached_announcements(db, code, limit, keyword, event_type) or items
        finally:
            db.close()

    def _query_cached_announcements(
        self, db: Session, code: str, limit: int, keyword: str | None, event_type: str | None
    ) -> list[AnnouncementItem] | None:
        cutoff = datetime.utcnow() - timedelta(days=self.settings.cache_announcement_ttl_days)
        latest = db.execute(
            select(Announcement.fetched_at)
            .where(Announcement.code == code)
            .order_by(Announcement.announce_date.desc())
            .limit(1)
        ).scalar_one_or_none()
        if latest is None or latest < cutoff:
            return None
        q = select(Announcement).where(Announcement.code == code)
        if keyword:
            q = q.where(Announcement.title.like(f"%{keyword}%"))
        if event_type:
            q = q.where(Announcement.event_type == event_type)
        rows = db.execute(q.order_by(Announcement.announce_date.desc()).limit(limit)).scalars().all()
        if not rows:
            return None
        return [self._announcement_to_schema(r) for r in rows]

    # ---------- 数据同步 ----------
    def sync_stock_list(self, db: Session | None = None) -> int:
        """将主数据源的股票列表写入 SQLite（幂等 upsert）。"""
        own = db is None
        db = db or self._session()
        try:
            stocks = self._try_providers("search_stocks")
            n = 0
            for s in stocks:
                self._upsert_stock(db, s)
                n += 1
            db.commit()
            logger.info("同步股票列表 %d 条", n)
            return n
        finally:
            if own:
                db.close()

    def seed_demo_data(self, db: Session | None = None) -> None:
        """Mock 模式下预置演示数据（股票 + 财务 + 行情 + 公告）。"""
        own = db is None
        db = db or self._session()
        try:
            if db.query(Stock).count() == 0:
                mock = MockProvider()
                for s in mock.search_stocks():
                    self._upsert_stock(db, s)
                db.commit()
            codes = [c for (c,) in db.execute(select(Stock.code).limit(60)).all()]
            for code in codes:
                metrics = MockProvider().get_financial_metrics(code, years=5)
                self._upsert_financials(db, metrics)
                prices = MockProvider().get_daily_prices(code)
                self._upsert_prices(db, prices)
                anns = MockProvider().get_company_announcements(code, limit=10)
                self._upsert_announcements(db, anns)
            db.commit()
            logger.info("Mock 演示数据预置完成，股票数=%d", len(codes))
        finally:
            if own:
                db.close()

    # ---------- 持久化 helpers ----------
    @staticmethod
    def _stock_to_schema(s: Stock) -> StockInfo:
        return StockInfo(
            code=s.code, name=s.name, industry=s.industry, market=s.market,  # type: ignore[arg-type]
            list_date=s.list_date, status=s.status, is_st=s.is_st,
        )

    @staticmethod
    def _price_to_schema(r: DailyPrice) -> PricePoint:
        return PricePoint(
            trade_date=r.trade_date, open=r.open, high=r.high, low=r.low, close=r.close,
            pre_close=r.pre_close, change_pct=r.change_pct, volume=r.volume, amount=r.amount,
            source=r.source, fetched_at=r.fetched_at.strftime("%Y-%m-%d %H:%M:%S") if r.fetched_at else None,
        )

    @staticmethod
    def _financial_to_schema(r: FinancialMetric) -> FinancialMetricView:
        return FinancialMetricView(
            code=r.code, report_period=r.report_period, report_type=r.report_type,
            period_label=r.period_label, revenue=r.revenue, revenue_yoy=r.revenue_yoy,
            net_profit=r.net_profit, net_profit_yoy=r.net_profit_yoy, roe=r.roe,
            gross_margin=r.gross_margin, net_margin=r.net_margin, debt_ratio=r.debt_ratio,
            operating_cash_flow=r.operating_cash_flow, free_cash_flow=r.free_cash_flow,
            pe_ttm=r.pe_ttm, pb=r.pb, total_market_cap=r.total_market_cap, eps=r.eps, source=r.source,
        )

    @staticmethod
    def _announcement_to_schema(r: Announcement) -> AnnouncementItem:
        return AnnouncementItem(
            id=r.id, code=r.code, title=r.title, announce_date=r.announce_date,
            event_type=r.event_type, source=r.source, url=r.url, content_summary=r.content_summary,
        )

    def _upsert_stock(self, db: Session, info: StockInfo) -> Stock:
        stock = db.execute(select(Stock).where(Stock.code == info.code)).scalar_one_or_none()
        if stock is None:
            stock = Stock(code=info.code)
            db.add(stock)
        stock.name = info.name
        stock.industry = info.industry
        stock.market = info.market
        stock.list_date = info.list_date
        stock.status = info.status
        stock.is_st = info.is_st
        db.flush()
        return stock

    def _upsert_prices(self, db: Session, points: list[PricePoint]) -> None:
        if not points:
            return
        codes = {p.code for p in points}
        existing = {
            (r.code, r.trade_date): r
            for r in db.execute(
                select(DailyPrice).where(DailyPrice.code.in_(codes))
            ).scalars()
        }
        for p in points:
            row = existing.get((p.code, p.trade_date))
            if row is None:
                row = DailyPrice(code=p.code, trade_date=p.trade_date)
                db.add(row)
            row.open, row.high, row.low = p.open, p.high, p.low
            row.close, row.pre_close, row.change_pct = p.close, p.pre_close, p.change_pct
            row.volume, row.amount = p.volume, p.amount
            row.source = p.source
            row.fetched_at = datetime.utcnow()
        db.commit()

    def _upsert_financials(self, db: Session, metrics: list[FinancialMetricView]) -> None:
        codes = {m.code for m in metrics}
        existing = {
            (r.code, r.report_period, r.report_type): r
            for r in db.execute(
                select(FinancialMetric).where(FinancialMetric.code.in_(codes))
            ).scalars()
        }
        for m in metrics:
            key = (m.code, m.report_period, m.report_type)
            row = existing.get(key)
            if row is None:
                row = FinancialMetric(code=m.code, report_period=m.report_period, report_type=m.report_type)
                db.add(row)
            row.period_label = m.period_label
            row.revenue, row.revenue_yoy = m.revenue, m.revenue_yoy
            row.net_profit, row.net_profit_yoy = m.net_profit, m.net_profit_yoy
            row.roe, row.gross_margin, row.net_margin = m.roe, m.gross_margin, m.net_margin
            row.debt_ratio = m.debt_ratio
            row.operating_cash_flow, row.free_cash_flow = m.operating_cash_flow, m.free_cash_flow
            row.pe_ttm, row.pb, row.total_market_cap, row.eps = m.pe_ttm, m.pb, m.total_market_cap, m.eps
            row.source = m.source
            row.fetched_at = datetime.utcnow()
        db.commit()

    def _upsert_announcements(self, db: Session, items: list[AnnouncementItem]) -> None:
        codes = {i.code for i in items}
        existing = {
            (r.code, r.announce_date, r.title): r
            for r in db.execute(
                select(Announcement).where(Announcement.code.in_(codes))
            ).scalars()
        }
        for i in items:
            key = (i.code, i.announce_date, i.title)
            row = existing.get(key)
            if row is None:
                row = Announcement(code=i.code, announce_date=i.announce_date, title=i.title)
                db.add(row)
            row.event_type, row.source = i.event_type, i.source
            row.url, row.content_summary = i.url, i.content_summary
            row.fetched_at = datetime.utcnow()
        db.commit()


_service: StockDataService | None = None


def get_stock_service() -> StockDataService:
    """全局单例（FastAPI 依赖注入用）。"""
    global _service
    if _service is None:
        _service = StockDataService()
    return _service
