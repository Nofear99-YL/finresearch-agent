"""FinResearch Agent 后端入口。

启动：uvicorn app.main:app --reload（在 backend 目录下，使用 .venv）
文档：http://127.0.0.1:8000/docs
"""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import agent_router, evaluations_router, stocks_router
from app.core.config import get_settings
from app.core.database import init_db
from app.providers.base import DataSourceError
from app.services.evaluation import seed_evaluation_cases
from app.services.stock_data import StockDataService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

settings = get_settings()
_start_time = time.time()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed_evaluation_cases()
    service = StockDataService()
    if service.data_mode == "mock":
        # 无 Token 演示模式：预置确定性演示数据（幂等，仅首次）
        logger.info("Mock 模式启动，预置演示数据...")
        service.seed_demo_data()
    else:
        logger.info("检测到真实数据源配置，跳过演示数据预置；如需基础数据请运行 python scripts/sync_data.py")
    yield


app = FastAPI(
    title="FinResearch Agent API",
    description=(
        "面向 A 股的基本面研究与智能检索系统。\n\n"
        "**安全声明**：本系统不提供股价预测、不给出买卖建议、不执行自动交易；"
        "所有财务计算由确定性程序完成，大模型不参与指标计算。"
    ),
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(stocks_router, prefix=settings.api_prefix)
app.include_router(agent_router, prefix=settings.api_prefix)
app.include_router(evaluations_router, prefix=settings.api_prefix)


@app.exception_handler(DataSourceError)
async def datasource_error_handler(request, exc: DataSourceError):
    from fastapi.responses import JSONResponse

    return JSONResponse(status_code=502, content={"code": 502, "message": str(exc), "data": None})


@app.get("/health", tags=["system"], summary="健康检查")
def health():
    service = StockDataService()
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "data_mode": service.data_mode,
        "llm_available": settings.llm_available,
        "llm_model": settings.llm_model if settings.llm_available else None,
        "providers": [p.name for p in service.providers],
        "uptime_seconds": round(time.time() - _start_time, 1),
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


@app.get("/", tags=["system"], summary="服务信息")
def root():
    return {
        "name": settings.app_name,
        "docs": "/docs",
        "health": "/health",
        "version": settings.app_version,
        "disclaimer": "本系统仅用于研究与演示，不构成任何投资建议。",
    }
