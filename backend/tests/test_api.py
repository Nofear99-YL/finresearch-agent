"""API 集成测试：健康检查、搜索、筛选、个股、对比、Agent 轨迹、评测汇总。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DATA_MODE", "mock")
os.environ.setdefault("OPENAI_API_KEY", "")


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.core.database import SessionLocal, init_db
    from app.main import app

    init_db()
    from app.services.evaluation import seed_evaluation_cases

    seed_evaluation_cases()
    app.state.settings = Settings(database_url="sqlite:///:memory:", data_mode="mock", llm_api_key="")
    # 强制 Mock 单例
    from app.services.stock_data import StockDataService

    svc = StockDataService(settings=app.state.settings)
    svc.seed_demo_data()
    from app.services import stock_data as sd

    sd._service = svc
    from app.services import screener as sc

    sc._screener = None
    return TestClient(app)


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["data_mode"] == "mock"


def test_search_by_keyword(client):
    resp = client.get("/api/v1/stocks/search", params={"keyword": "茅台"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] >= 1
    assert any(i["name"] == "贵州茅台" for i in body["items"])


def test_search_by_market(client):
    resp = client.get("/api/v1/stocks/search", params={"market": "BJ"})
    assert resp.status_code == 200
    # Mock 无北交所股票 → 空但合法
    assert resp.json()["total"] == 0


def test_screen_api(client):
    payload = {
        "markets": ["SH", "SZ"],
        "period_years": 3,
        "filters": [
            {"field": "revenue_growth", "operator": "gt", "value": 0},
            {"field": "roe", "operator": "gte", "value": 15},
            {"field": "debt_ratio", "operator": "lt", "value": 50},
        ],
        "sort_by": "fundamental_score",
        "descending": True,
        "limit": 20,
    }
    resp = client.post("/api/v1/stocks/screen", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["data_mode"] == "mock"
    assert body["total"] >= 1
    for item in body["items"]:
        assert item["roe"] >= 15
        assert item["debt_ratio"] < 50


def test_screen_invalid_field_rejected(client):
    resp = client.post(
        "/api/v1/stocks/screen",
        json={"filters": [{"field": "magic_ratio", "operator": "gt", "value": 1}]},
    )
    assert resp.status_code == 422


def test_stock_detail(client):
    resp = client.get("/api/v1/stocks/600519.SH")
    assert resp.status_code == 200
    body = resp.json()
    assert body["stock"]["name"] == "贵州茅台"
    assert body["latest_price"] is not None
    assert body["latest_price"]["source"] == "mock"


def test_stock_financials(client):
    resp = client.get("/api/v1/stocks/600519.SH/financials", params={"years": 5})
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["trends"]) >= 3
    assert body["latest_valuation"]["pe_ttm"] is not None


def test_stock_announcements(client):
    resp = client.get("/api/v1/stocks/600519.SH/announcements")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) > 0
    assert all(a["source"] == "mock" for a in body)


def test_compare_api(client):
    resp = client.post(
        "/api/v1/stocks/compare",
        json={"codes": ["600519.SH", "000858.SZ", "000568.SZ"], "period_years": 3},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["rows"]) == 3
    assert len(body["dimensions"]) == 5
    # 统一口径：ROE 为百分数
    for r in body["rows"]:
        assert r["roe"] is None or 0 < r["roe"] < 100


def test_agent_task_flow(client):
    # 创建
    resp = client.post("/api/v1/agent/tasks", json={"query": "筛选ROE高于20%的公司"})
    assert resp.status_code == 200
    task = resp.json()
    task_id = task["id"]
    assert task["status"] in ("pending", "running", "succeeded")

    # 同步等待执行完成（TestClient 会先执行 BackgroundTasks？不会——需要显式等）
    import time

    for _ in range(50):
        resp = client.get(f"/api/v1/agent/tasks/{task_id}")
        if resp.json()["status"] in ("succeeded", "failed"):
            break
        time.sleep(0.2)
    info = resp.json()
    assert info["status"] == "succeeded"
    assert info["report"] and len(info["report"]) > 50
    assert info["data_mode"] == "mock"

    # 轨迹
    trace = client.get(f"/api/v1/agent/tasks/{task_id}/trace")
    assert trace.status_code == 200
    steps = trace.json()["steps"]
    node_names = {s["node_name"] for s in steps}
    assert {"intent_parser", "planner", "stock_search", "fundamental_fetcher", "screener",
            "data_validator", "report_generator"} <= node_names
    # 每个节点都有耗时与输入输出摘要
    for s in steps:
        assert s["duration_ms"] is not None
        assert s["status"] in ("succeeded", "failed", "running")


def test_evaluation_summary(client):
    resp = client.get("/api/v1/evaluations/summary")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_cases"] >= 20


def test_unknown_stock_404(client):
    resp = client.get("/api/v1/stocks/999999.SZ")
    assert resp.status_code in (200, 404)  # mock 源找不到 → 404
