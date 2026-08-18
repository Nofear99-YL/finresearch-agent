"""MockProvider：确定性演示数据源。

- 无任何 Token / 网络也能运行，用于演示、测试与评测基准。
- 所有数据由固定种子生成，同一只股票每次生成结果一致，保证测试可复现。
- 每条数据 source='mock'，前端必须展示「演示数据」标签，禁止伪装实时数据。
"""
from __future__ import annotations

import datetime as dt
import hashlib
import random

from app.providers.base import BaseProvider
from app.schemas.stock import AnnouncementItem, FinancialMetricView, PricePoint, StockInfo

DATA_AS_OF = "2025-06-30"  # Mock 数据的统一"最新数据日期"
MOCK_AS_OF_DATE = dt.date(2025, 6, 30)

# (code, name, industry, market, 2020营收亿元, 净利率%, ROE%, 资产负债率%, PE基准, 年均营收增速, 股本亿股, 基准股价元)
MOCK_STOCKS: list[tuple] = [
    ("600519.SH", "贵州茅台", "白酒", "SH", 950.0, 48.0, 31.0, 21.0, 26.0, 0.13, 12.6, 1500.0),
    ("000858.SZ", "五粮液", "白酒", "SZ", 570.0, 36.0, 24.0, 25.0, 20.0, 0.11, 38.8, 130.0),
    ("000568.SZ", "泸州老窖", "白酒", "SZ", 160.0, 40.0, 30.0, 33.0, 22.0, 0.17, 14.7, 180.0),
    ("600809.SH", "山西汾酒", "白酒", "SH", 140.0, 27.0, 27.0, 40.0, 24.0, 0.24, 12.2, 190.0),
    ("002304.SZ", "洋河股份", "白酒", "SZ", 210.0, 29.0, 18.0, 28.0, 14.0, 0.04, 15.1, 85.0),
    ("300750.SZ", "宁德时代", "电池", "SZ", 500.0, 13.0, 24.0, 60.0, 22.0, 0.35, 44.0, 210.0),
    ("002594.SZ", "比亚迪", "汽车", "SZ", 1500.0, 5.5, 20.0, 74.0, 22.0, 0.30, 29.1, 250.0),
    ("601012.SH", "隆基绿能", "光伏设备", "SH", 540.0, 14.0, 22.0, 55.0, 18.0, 0.12, 75.8, 18.0),
    ("688981.SH", "中芯国际", "半导体", "SH", 280.0, 15.0, 12.0, 33.0, 45.0, 0.28, 79.7, 52.0),
    ("603501.SH", "韦尔股份", "半导体", "SH", 200.0, 12.0, 16.0, 42.0, 38.0, 0.16, 12.2, 100.0),
    ("002371.SZ", "北方华创", "半导体设备", "SZ", 140.0, 15.0, 17.0, 50.0, 35.0, 0.38, 5.3, 330.0),
    ("688012.SH", "中微公司", "半导体设备", "SH", 32.0, 20.0, 15.0, 28.0, 42.0, 0.32, 6.2, 160.0),
    ("600036.SH", "招商银行", "银行", "SH", 2900.0, 32.0, 16.5, 91.0, 7.0, 0.08, 252.2, 36.0),
    ("601318.SH", "中国平安", "保险", "SH", 12000.0, 12.0, 13.0, 89.0, 8.0, 0.03, 182.1, 46.0),
    ("600030.SH", "中信证券", "证券", "SH", 640.0, 30.0, 9.0, 79.0, 15.0, 0.05, 148.2, 26.0),
    ("300059.SZ", "东方财富", "证券", "SZ", 110.0, 55.0, 13.0, 63.0, 28.0, 0.09, 158.0, 22.0),
    ("000651.SZ", "格力电器", "家电", "SZ", 1700.0, 12.0, 24.0, 64.0, 8.0, 0.01, 56.3, 42.0),
    ("000333.SZ", "美的集团", "家电", "SZ", 2800.0, 9.0, 22.0, 62.0, 12.0, 0.06, 69.6, 66.0),
    ("002415.SZ", "海康威视", "安防设备", "SZ", 640.0, 22.0, 19.0, 40.0, 20.0, 0.08, 93.3, 31.0),
    ("600276.SH", "恒瑞医药", "医药", "SH", 280.0, 18.0, 13.0, 12.0, 45.0, 0.06, 63.8, 45.0),
    ("603259.SH", "药明康德", "医药", "SH", 165.0, 22.0, 17.0, 32.0, 25.0, 0.20, 29.3, 52.0),
    ("300760.SZ", "迈瑞医疗", "医疗器械", "SZ", 210.0, 31.0, 28.0, 30.0, 25.0, 0.18, 12.1, 260.0),
    ("600436.SH", "片仔癀", "中药", "SH", 65.0, 31.0, 22.0, 20.0, 40.0, 0.12, 6.0, 220.0),
    ("600887.SH", "伊利股份", "食品饮料", "SH", 960.0, 8.0, 21.0, 58.0, 14.0, 0.07, 63.6, 28.0),
    ("601888.SH", "中国中免", "旅游零售", "SH", 530.0, 12.0, 22.0, 34.0, 24.0, 0.05, 20.7, 78.0),
    ("600900.SH", "长江电力", "电力", "SH", 580.0, 43.0, 16.0, 62.0, 20.0, 0.05, 244.7, 27.0),
    ("601398.SH", "工商银行", "银行", "SH", 8800.0, 35.0, 11.0, 92.0, 5.5, 0.02, 3564.0, 5.6),
    ("601857.SH", "中国石油", "石油石化", "SH", 19000.0, 6.0, 11.0, 45.0, 9.0, 0.03, 1830.0, 8.0),
    ("600028.SH", "中国石化", "石油石化", "SH", 27000.0, 3.0, 8.0, 55.0, 10.0, 0.01, 1211.0, 6.3),
    ("300124.SZ", "汇川技术", "自动化设备", "SZ", 115.0, 18.0, 22.0, 45.0, 30.0, 0.27, 26.8, 58.0),
    ("300274.SZ", "阳光电源", "光伏设备", "SZ", 190.0, 12.0, 21.0, 60.0, 16.0, 0.38, 20.7, 68.0),
    ("600031.SH", "三一重工", "工程机械", "SH", 990.0, 9.0, 14.0, 55.0, 18.0, 0.03, 84.8, 16.5),
    ("601899.SH", "紫金矿业", "有色金属", "SH", 1700.0, 12.0, 22.0, 58.0, 14.0, 0.16, 263.3, 17.0),
    ("600309.SH", "万华化学", "化工", "SH", 730.0, 12.0, 20.0, 60.0, 14.0, 0.07, 31.4, 78.0),
    ("000002.SZ", "万科A", "房地产", "SZ", 4100.0, 4.0, 6.0, 79.0, 10.0, -0.08, 119.3, 7.2),
    ("600048.SH", "保利发展", "房地产", "SH", 2400.0, 6.0, 8.0, 77.0, 9.0, -0.05, 119.7, 8.5),
    ("002475.SZ", "立讯精密", "消费电子", "SZ", 920.0, 5.0, 20.0, 55.0, 18.0, 0.20, 71.3, 32.0),
    ("300014.SZ", "亿纬锂能", "电池", "SZ", 110.0, 12.0, 18.0, 58.0, 20.0, 0.32, 20.5, 42.0),
    ("002460.SZ", "赣锋锂业", "有色金属", "SZ", 120.0, 15.0, 14.0, 48.0, 30.0, 0.14, 20.2, 36.0),
    ("600690.SH", "海尔智家", "家电", "SH", 2000.0, 6.5, 18.0, 62.0, 13.0, 0.05, 94.4, 26.0),
    ("600600.SH", "青岛啤酒", "食品饮料", "SH", 280.0, 10.0, 16.0, 42.0, 22.0, 0.05, 13.6, 72.0),
    ("000895.SZ", "双汇发展", "食品饮料", "SZ", 740.0, 8.0, 27.0, 30.0, 13.0, 0.01, 34.7, 24.0),
    ("688111.SH", "金山办公", "软件", "SH", 22.0, 33.0, 14.0, 25.0, 60.0, 0.20, 4.6, 270.0),
    ("600588.SH", "用友网络", "软件", "SH", 98.0, 3.0, 3.0, 50.0, 80.0, 0.04, 34.3, 11.0),
    ("603986.SH", "兆易创新", "半导体", "SH", 85.0, 18.0, 13.0, 20.0, 45.0, 0.12, 6.7, 96.0),
    ("688036.SH", "传音控股", "消费电子", "SH", 400.0, 9.0, 22.0, 60.0, 15.0, 0.15, 11.3, 88.0),
    ("300782.SZ", "卓胜微", "半导体", "SZ", 45.0, 25.0, 12.0, 8.0, 55.0, 0.08, 5.3, 90.0),
    ("688008.SH", "澜起科技", "半导体", "SH", 36.0, 35.0, 14.0, 12.0, 50.0, 0.15, 11.4, 66.0),
    ("000725.SZ", "京东方A", "面板", "SZ", 1350.0, 3.5, 5.0, 56.0, 30.0, 0.03, 376.5, 4.1),
]

STOCK_MAP: dict[str, tuple] = {s[0]: s for s in MOCK_STOCKS}

ANNUAL_YEARS = [2020, 2021, 2022, 2023, 2024]
LATEST_QUARTER = ("2025-03-31", "2025Q1", "2025-04-25")

ANNOUNCEMENT_TEMPLATES: list[tuple[str, str, str]] = [
    ("财报", "2025年第一季度报告", "公司披露2025年第一季度报告，报告期内公司经营情况稳定。"),
    ("分红", "2024年年度权益分派实施公告", "公司2024年度利润分配方案已获股东大会审议通过并实施。"),
    ("回购", "关于回购公司股份的进展公告", "公司根据回购方案实施股份回购，最新回购金额及进展详见公告。"),
    ("减持", "关于股东减持股份计划的公告", "持股5%以上股东拟减持不超过公司总股本一定比例。"),
    ("重大合同", "关于签订重大合同的公告", "公司近期签署重大合同，合同金额占最近一期经审计营业收入比例较高。"),
    ("增持", "关于控股股东增持股份的公告", "控股股东基于对公司长期发展信心实施增持。"),
    ("高管变动", "关于董事及高级管理人员变动的公告", "公司董事会审议通过部分高级管理人员调整事项。"),
    ("新闻", "公司月度经营动态", "公司在产能建设、产品创新或渠道拓展方面取得进展（演示新闻条目）。"),
    ("新闻", "行业景气度跟踪", "公司所属行业近期景气度变化及公司应对措施（演示新闻条目）。"),
]


def _rng(code: str, salt: str, year: int | None = None):
    seed_src = f"{code}:{salt}:{year or 0}"
    return random.Random(int(hashlib.md5(seed_src.encode("utf-8")).hexdigest()[:8], 16))


class MockProvider(BaseProvider):
    name = "mock"

    def available(self) -> bool:
        return True

    # ---------- 基础信息 ----------
    def search_stocks(
        self,
        keyword: str | None = None,
        industry: str | None = None,
        market: str | None = None,
    ) -> list[StockInfo]:
        results: list[StockInfo] = []
        for row in MOCK_STOCKS:
            code, name, ind, mkt = row[0], row[1], row[2], row[3]
            if market and mkt != market:
                continue
            if industry:
                if industry not in ind and ind not in industry:
                    continue
            if keyword:
                kw = keyword.strip().lower()
                if kw and kw not in name.lower() and kw not in code.lower().split(".")[0]:
                    continue
            results.append(self._to_stock_info(row))
        return results

    def get_stock_profile(self, code: str) -> StockInfo | None:
        row = STOCK_MAP.get(code)
        return self._to_stock_info(row) if row else None

    def _to_stock_info(self, row: tuple) -> StockInfo:
        code, name, ind, mkt = row[0], row[1], row[2], row[3]
        return StockInfo(
            code=code,
            name=name,
            industry=ind,
            market=mkt,  # type: ignore[arg-type]
            list_date=f"{2010 + (int(hashlib.md5(code.encode()).hexdigest()[:2], 16) % 15)}-06-01",
            status="listed",
            is_st=False,
        )

    # ---------- 日线行情 ----------
    def get_daily_prices(
        self, code: str, start_date: str | None = None, end_date: str | None = None
    ) -> list[PricePoint]:
        row = STOCK_MAP.get(code)
        if not row:
            return []
        price_base = row[11]
        rng = _rng(code, "price")
        # 生成过去约 250 个交易日
        day = MOCK_AS_OF_DATE
        days: list[dt.date] = []
        while len(days) < 250:
            if day.weekday() < 5:
                days.append(day)
            day -= dt.timedelta(days=1)
        days.reverse()
        prices: list[PricePoint] = []
        prev_close = price_base * (1 - 0.15)
        for d in days:
            drift = 0.0004
            change = rng.gauss(drift, 0.018)
            close = max(0.5, prev_close * (1 + change))
            open_ = prev_close * (1 + rng.gauss(0, 0.006))
            high = max(open_, close) * (1 + abs(rng.gauss(0, 0.008)))
            low = min(open_, close) * (1 - abs(rng.gauss(0, 0.008)))
            volume = rng.uniform(1e5, 8e6)
            amount = volume * close * 100
            date_str = d.isoformat()
            if start_date and date_str < start_date:
                prev_close = close
                continue
            if end_date and date_str > end_date:
                break
            prices.append(
                PricePoint(
                    code=code,
                    trade_date=date_str,
                    open=round(open_, 2),
                    high=round(high, 2),
                    low=round(low, 2),
                    close=round(close, 2),
                    pre_close=round(prev_close, 2),
                    change_pct=round((close / prev_close - 1) * 100, 2),
                    volume=round(volume, 2),
                    amount=round(amount, 2),
                    source="mock",
                    fetched_at=DATA_AS_OF,
                )
            )
            prev_close = close
        return prices

    # ---------- 财务指标 ----------
    def get_financial_metrics(self, code: str, years: int = 3) -> list[FinancialMetricView]:
        row = STOCK_MAP.get(code)
        if not row:
            return []
        _, _, _, _, rev_2020, margin, roe_base, debt_base, pe_base, growth, shares, price_base = row
        metrics: list[FinancialMetricView] = []
        for y in ANNUAL_YEARS:
            rng = _rng(code, "fin", y)
            t = y - 2020
            revenue = rev_2020 * ((1 + growth + rng.gauss(0, 0.02)) ** t)
            rev_noise = 1 + rng.gauss(0, 0.02)
            revenue *= rev_noise
            net_margin = margin + rng.gauss(0, 1.2)
            net_profit = revenue * net_margin / 100
            roe = max(0.5, roe_base + rng.gauss(0, 1.5))
            debt = min(93.0, max(5.0, debt_base + rng.gauss(0, 2.0)))
            gross_margin = max(2.0, net_margin + 8 + rng.gauss(0, 2))
            ocf = net_profit * (0.65 + rng.gauss(0, 0.1))
            fcf = ocf * (0.55 + rng.gauss(0, 0.08))
            mcap = price_base * shares * (1.05 ** t) * (1 + rng.gauss(0, 0.03))
            pe = max(3.0, pe_base + rng.gauss(0, 3))
            pb = pe * roe / 100
            # YoY
            prev_rev = rev_2020 * ((1 + growth) ** (t - 1)) if t > 0 else None
            prev_np = prev_rev * margin / 100 if prev_rev else None
            metrics.append(
                FinancialMetricView(
                    code=code,
                    report_period=f"{y}-12-31",
                    report_type="annual",
                    period_label=f"{y}年报",
                    revenue=round(revenue, 2),
                    revenue_yoy=round((revenue / prev_rev - 1) * 100, 2) if prev_rev else None,
                    net_profit=round(net_profit, 2),
                    net_profit_yoy=round((net_profit / prev_np - 1) * 100, 2) if prev_np else None,
                    roe=round(roe, 2),
                    gross_margin=round(gross_margin, 2),
                    net_margin=round(net_margin, 2),
                    debt_ratio=round(debt, 2),
                    operating_cash_flow=round(ocf, 2),
                    free_cash_flow=round(fcf, 2),
                    pe_ttm=round(pe, 2),
                    pb=round(pb, 2),
                    total_market_cap=round(mcap, 2),
                    eps=round(net_profit / shares, 2),
                    source="mock",
                )
            )
        # 最新季度（按季度占年度比例生成）
        qrng = _rng(code, "q1", 2025)
        q_rev = metrics[-1].revenue * 0.27 * (1 + qrng.gauss(0, 0.03))
        q_np = q_rev * (margin / 100 + qrng.gauss(0, 0.008))
        q_period, q_label, q_pub = LATEST_QUARTER
        metrics.append(
            FinancialMetricView(
                code=code,
                report_period=q_period,
                report_type="quarterly",
                period_label=q_label,
                revenue=round(q_rev, 2),
                net_profit=round(q_np, 2),
                roe=round(q_np / max(0.01, (rev_2020 * margin / 100) / (roe_base / 100)) * 100, 2)
                if False
                else round(roe_base / 4 + qrng.gauss(0, 0.5), 2),
                gross_margin=round(margin + 8 + qrng.gauss(0, 1.5), 2),
                net_margin=round(margin + qrng.gauss(0, 1.0), 2),
                debt_ratio=round(debt_base + qrng.gauss(0, 1.0), 2),
                operating_cash_flow=round(q_np * 0.8, 2),
                free_cash_flow=round(q_np * 0.5, 2),
                pe_ttm=round(pe_base + qrng.gauss(0, 2), 2),
                pb=round((pe_base + qrng.gauss(0, 2)) * roe_base / 100, 2),
                total_market_cap=round(price_base * shares * (1 + qrng.gauss(0, 0.02)), 2),
                eps=round(q_np / shares, 2),
                source="mock",
            )
        )
        return metrics[-1 - min(years, 5) * 2:] if years < 5 else metrics

    def get_financial_statements(self, code: str) -> dict:
        """返回生成的三大报表 dict（演示用）。"""
        row = STOCK_MAP.get(code)
        if not row:
            return {}
        metrics = self.get_financial_metrics(code, years=5)
        return {
            "income": [
                {"report_period": m.report_period, "revenue": m.revenue, "net_profit": m.net_profit}
                for m in metrics
                if m.report_type == "annual"
            ],
            "balance": [
                {
                    "report_period": m.report_period,
                    "total_assets": None,
                    "total_liabilities": None,
                    "equity": None,
                }
                for m in metrics
                if m.report_type == "annual"
            ],
            "cashflow": [
                {"report_period": m.report_period, "operating_cash_flow": m.operating_cash_flow}
                for m in metrics
                if m.report_type == "annual"
            ],
        }

    # ---------- 公告 ----------
    def get_company_announcements(
        self,
        code: str,
        limit: int = 20,
        keyword: str | None = None,
        event_type: str | None = None,
    ) -> list[AnnouncementItem]:
        row = STOCK_MAP.get(code)
        if not row:
            return []
        name = row[1]
        rng = _rng(code, "ann")
        items: list[AnnouncementItem] = []
        base_date = MOCK_AS_OF_DATE
        for i in range(10):
            etype, title, summary = ANNOUNCEMENT_TEMPLATES[i % len(ANNOUNCEMENT_TEMPLATES)]
            if event_type and etype != event_type:
                continue
            offset = rng.randint(3, 90)
            d = (base_date - dt.timedelta(days=offset)).isoformat()
            title = f"{name}：{title}"
            if keyword and keyword not in title and keyword not in summary:
                continue
            items.append(
                AnnouncementItem(
                    code=code,
                    title=title,
                    announce_date=d,
                    event_type=etype,
                    source="mock",
                    url=None,
                    content_summary=summary,
                )
            )
        items.sort(key=lambda a: a.announce_date, reverse=True)
        return items[:limit]
