"""Agent 工作流测试：完整执行、轨迹、不支持请求、无数据场景。"""
from __future__ import annotations

import pytest

from app.agents.graph import build_graph, get_task_info, get_task_trace, run_agent


def test_graph_builds():
    graph = build_graph()
    assert graph is not None


def _run(query: str, service):
    import uuid

    task_id = str(uuid.uuid4())
    info = run_agent(task_id, query, service)
    return task_id, info


def test_agent_screen_flow(service):
    task_id, info = _run("筛选近三年营收持续增长、ROE高于15%、资产负债率低于50%的公司", service)
    assert info["status"] == "succeeded"
    task = get_task_info(task_id)
    assert task is not None
    assert task["intent"] == "screen"
    parsed = task["parsed_query"]
    assert {f["field"] for f in parsed["filters"]} == {"revenue_growth", "roe", "debt_ratio"}
    by_field = {f["field"]: f for f in parsed["filters"]}
    assert by_field["roe"]["operator"] == "gt" and by_field["roe"]["value"] == 15
    assert by_field["debt_ratio"]["operator"] == "lt" and by_field["debt_ratio"]["value"] == 50
    assert by_field["revenue_growth"]["operator"] == "gt" and by_field["revenue_growth"]["value"] == 0
    result = task["result"]
    assert len(result["screen_results"]) >= 1
    assert task["report"] and "ROE" in task["report"]
    steps = get_task_trace(task_id)
    names = [s["node_name"] for s in steps]
    assert names == [
        "intent_parser", "planner", "tool_router", "stock_search", "fundamental_fetcher",
        "screener", "data_validator", "report_generator",
    ]
    for s in steps:
        assert s["status"] == "succeeded"
        assert s["duration_ms"] is not None
        assert s["input_summary"] and s["output_summary"]


def test_agent_unsupported(service):
    task_id, info = _run("预测贵州茅台明天的股价", service)
    assert info["status"] == "succeeded"
    task = get_task_info(task_id)
    assert task["intent"] == "unsupported"
    assert "不构成" in (task["report"] or "")


def test_agent_no_data_graceful(service):
    task_id, info = _run("查询999999这只股票的基本面", service)
    assert info["status"] == "succeeded"
    task = get_task_info(task_id)
    result = task["result"] or {}
    # 数据不足时应明确提示，而不是编造
    assert result.get("warnings") or "未获取" in (task["report"] or "")


def test_agent_stock_detail(service):
    task_id, info = _run("分析贵州茅台最近三年的基本面变化", service)
    assert info["status"] == "succeeded"
    task = get_task_info(task_id)
    assert task["intent"] == "stock_detail"
    financials = task["result"]["financials"]
    assert "600519.SH" in financials
    assert len(financials["600519.SH"]["trends"]) >= 3


def test_agent_compare(service):
    task_id, info = _run("对比贵州茅台、五粮液和泸州老窖的盈利能力", service)
    assert info["status"] == "succeeded"
    task = get_task_info(task_id)
    assert task["intent"] == "compare"
    assert len(task["result"]["compare_rows"]) == 3


def test_agent_announcement(service):
    task_id, info = _run("宁德时代近期有哪些重要公告", service)
    assert info["status"] == "succeeded"
    task = get_task_info(task_id)
    assert task["intent"] == "announcement"
    anns = task["result"]["announcements"]
    assert "300750.SZ" in anns and len(anns["300750.SZ"]) > 0
