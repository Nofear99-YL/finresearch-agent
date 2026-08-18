"""共享测试夹具：隔离的 SQLite 内存库 + 预置 Mock 数据。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

import tempfile  # noqa: E402

# 全局库使用临时文件（而非 :memory:），保证 FastAPI 同步路由线程池中的连接也能读到同一库
_fd, _db_path = tempfile.mkstemp(prefix="finresearch_test_", suffix=".db")
os.close(_fd)
os.environ["DATABASE_URL"] = f"sqlite:///{_db_path.replace(chr(92), '/')}"
os.environ["DATA_MODE"] = "mock"
os.environ["OPENAI_API_KEY"] = ""

# 初始化全局引擎（task/step/evaluation 持久化用），并写入评测用例
from app.core.database import init_db  # noqa: E402

init_db()
from app.services.evaluation import seed_evaluation_cases  # noqa: E402

seed_evaluation_cases()


@pytest.fixture(scope="session")
def test_settings():
    from app.core.config import Settings

    return Settings(
        database_url="sqlite:///:memory:",
        data_mode="mock",
        llm_api_key="",
    )


@pytest.fixture(scope="session")
def db_engine(test_settings):
    from sqlalchemy import create_engine

    from app.core.database import Base

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return engine


@pytest.fixture()
def db_session(db_engine):
    from sqlalchemy.orm import sessionmaker

    Session = sessionmaker(bind=db_engine, expire_on_commit=False)
    session = Session()
    yield session
    session.close()


@pytest.fixture(scope="session")
def service(test_settings, db_engine):
    """基于内存库 + 全 Mock 链的数据服务。"""
    from sqlalchemy.orm import sessionmaker

    from app.providers.mock import MockProvider
    from app.services.stock_data import StockDataService

    Session = sessionmaker(bind=db_engine, expire_on_commit=False)
    svc = StockDataService(settings=test_settings, providers=[MockProvider()], session_factory=Session)
    svc.seed_demo_data()
    return svc
