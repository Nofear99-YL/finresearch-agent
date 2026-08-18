"""股票检索 / 筛选 / 个股研究 / 对比 路由。"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.config import get_settings
from app.providers.base import DataSourceError
from app.schemas.compare import CompareRequest, CompareResponse
from app.schemas.screen import ScreenRequest, ScreenResponse
from app.schemas.stock import (
    AnnouncementItem,
    AnnouncementQuery,
    FinancialSummary,
    PaginatedStockInfo,
    StockProfile,
)
from app.services.screener import ScreenerService, get_screener_service
from app.services.stock_data import StockDataService, get_stock_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/stocks", tags=["stocks"])


def _handle_ds_error(exc: DataSourceError) -> HTTPException:
    return HTTPException(status_code=502, detail=f"数据源不可用：{exc}")


@router.get("/search", response_model=PaginatedStockInfo, summary="股票搜索（名称/代码/行业/市场）")
def search_stocks(
    keyword: str | None = Query(default=None, max_length=64),
    industry: str | None = Query(default=None, max_length=64),
    market: str | None = Query(default=None, pattern="^(SH|SZ|BJ)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    service: StockDataService = Depends(get_stock_service),
):
    try:
        items = service.search_stocks(keyword=keyword, industry=industry, market=market)
    except DataSourceError as exc:
        raise _handle_ds_error(exc) from exc
    total = len(items)
    start = (page - 1) * page_size
    return PaginatedStockInfo(items=items[start: start + page_size], total=total, page=page, page_size=page_size)


@router.post("/screen", response_model=ScreenResponse, summary="确定性基本面筛选")
def screen_stocks(request: ScreenRequest, screener: ScreenerService = Depends(get_screener_service)):
    try:
        return screener.screen(request)
    except DataSourceError as exc:
        raise _handle_ds_error(exc) from exc


@router.get("/{code}", response_model=StockProfile, summary="个股档案（基础信息+最新价格）")
def stock_profile(code: str, service: StockDataService = Depends(get_stock_service)):
    from app.schemas.stock import normalize_code

    try:
        code = normalize_code(code)
        stock = service.get_stock_profile(code)
        if stock is None:
            raise HTTPException(status_code=404, detail=f"未找到股票 {code}")
        price = service.get_latest_price(code)
        return StockProfile(stock=stock, latest_price=price, data_mode=service.data_mode)
    except DataSourceError as exc:
        raise _handle_ds_error(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{code}/financials", response_model=FinancialSummary, summary="个股财务摘要（趋势+估值）")
def stock_financials(
    code: str,
    years: int = Query(default=5, ge=1, le=5),
    screener: ScreenerService = Depends(get_screener_service),
):
    from app.schemas.stock import normalize_code

    try:
        code = normalize_code(code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        stock = screener.data.get_stock_profile(code)
        return screener.stock_financials(code, name=stock.name if stock else "", years=years)
    except DataSourceError as exc:
        raise _handle_ds_error(exc) from exc


@router.get("/{code}/announcements", response_model=list[AnnouncementItem], summary="个股公告/新闻")
def stock_announcements(
    code: str,
    keyword: str | None = Query(default=None, max_length=64),
    event_type: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    service: StockDataService = Depends(get_stock_service),
):
    from app.schemas.stock import normalize_code

    try:
        code = normalize_code(code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        return service.get_company_announcements(code, limit=limit, keyword=keyword, event_type=event_type)
    except DataSourceError as exc:
        raise _handle_ds_error(exc) from exc


@router.post("/compare", response_model=CompareResponse, summary="多股对比（2-5 只，统一口径）")
def compare_stocks(request: CompareRequest, screener: ScreenerService = Depends(get_screener_service)):
    try:
        return screener.compare(request)
    except DataSourceError as exc:
        raise _handle_ds_error(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
